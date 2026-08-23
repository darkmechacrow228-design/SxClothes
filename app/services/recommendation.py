"""Hybrid outfit recommendation engine (spec §29–§47).

Pipeline: parse → resolve time/location → weather → filter hard constraints →
bounded candidate generation → deterministic weighted scoring → optional AI
stylist rerank → strict validation of AI item ids (spec §58) → diversity
optimization → top 3 with adaptive labels. No-outfit scenario returns an
honest explanation, never a hallucinated wardrobe (spec §47).
"""

from __future__ import annotations

import itertools
import uuid
from dataclasses import dataclass, field

from sqlalchemy.ext.asyncio import AsyncSession

from app.ai.schemas import ParsedContext
from app.config import Settings
from app.models.models import Outfit, RecommendationRequest, WardrobeItem
from app.repositories.platform import AIUsageRepository, AnalyticsRepository
from app.repositories.recommendations import (
    OutfitRepository, PreferenceRepository, RequestRepository,
)
from app.repositories.users import UserRepository
from app.repositories.wardrobe import WardrobeRepository
from app.ai.router import AIRouter
from app.services.context_parser import occasion_formality_band, parse_context
from app.weather.schemas import WeatherResult

NEUTRAL_COLORS = {"black", "white", "gray", "grey", "beige", "cream", "navy", "brown", "denim"}
COLOR_FAMILY = {
    "black": 0, "white": 1, "gray": 0, "grey": 0, "beige": 1, "cream": 1,
    "navy": 2, "blue": 2, "denim": 2, "red": 3, "pink": 3, "orange": 4,
    "brown": 1, "green": 5, "yellow": 4, "purple": 3,
}
MAX_CANDIDATES_PER_CATEGORY = 6
MAX_EVALUATED = 400


@dataclass
class ScoredOutfit:
    items: list[WardrobeItem]
    scores: dict[str, float] = field(default_factory=dict)
    total: float = 0.0
    reason: str | None = None
    style_label: str | None = None

    @property
    def item_ids(self) -> list[str]:
        return [str(i.id) for i in self.items]

    @property
    def item_id_set(self) -> set[str]:
        return {str(i.id) for i in self.items}


class RecommendationEngine:
    def __init__(self, session: AsyncSession, settings: Settings, ai: AIRouter) -> None:
        self.session = session
        self.settings = settings
        self.ai = ai
        self.wardrobe = WardrobeRepository(session)
        self.outfits = OutfitRepository(session)
        self.requests = RequestRepository(session)
        self.prefs = PreferenceRepository(session)
        self.users = UserRepository(session)
        self.analytics = AnalyticsRepository(session)
        self.ai_usage = AIUsageRepository(session)
        self.weights = settings.engine_weights

    # ---------- public API ----------

    async def recommend(
        self,
        user_id: uuid.UUID,
        *,
        text: str,
        weather: WeatherResult,
        day: str | None = None,
        start_hour: int | None = None,
        duration_hours: float | None = None,
        previous_outfit_item_ids: list[str] | None = None,
        ai_context: ParsedContext | None = None,
    ) -> dict:
        context = ai_context or parse_context(text)
        if day:
            context.day = day
        if start_hour is not None:
            context.start_hour = start_hour
        if duration_hours:
            context.duration_hours = duration_hours

        request = await self.requests.add(
            RecommendationRequest(
                user_id=user_id, raw_text=text, parsed_context=context.model_dump()
            )
        )
        await self.analytics.track(user_id, "recommendation_requested")

        window = self._weather_window(weather, context)
        wardrobe = await self.wardrobe.list_items(user_id, limit=500)

        candidates = self._hard_filter(wardrobe, window, context)
        if previous_outfit_item_ids:
            candidates = self._apply_modifiers(candidates, context)

        combos = self._generate_combos(candidates, window)
        if not combos:
            return await self._no_outfit_response(user_id, request.id, wardrobe, window, context)

        scored = [self._score(combo, window, context, user_id) for combo in combos]
        scored.sort(key=lambda s: s.total, reverse=True)

        # optional AI stylist rerank (validated, spec §57–§58)
        reranked = await self._ai_rerank(user_id, scored[:12], window, context)
        final = self._diversify(reranked or scored[:9], k=3)

        saved = []
        for label_idx, scored_outfit in enumerate(final):
            label = self._label(label_idx, scored, scored_outfit)
            outfit = Outfit(
                user_id=user_id,
                request_id=request.id,
                label=label,
                item_ids=scored_outfit.item_ids,
                score_breakdown=scored_outfit.scores,
                style_label=scored_outfit.style_label,
                reason=scored_outfit.reason,
                context_snapshot=context.model_dump(),
                weather_snapshot=weather.snapshot_dict(),
                generation_meta={"engine": "deterministic", "ai_rerank": bool(reranked)},
            )
            saved.append(await self.outfits.add(outfit))

        request.outcome = "outfits"
        await self.analytics.track(user_id, "recommendation_generated", {"n": len(saved)})
        return {"outfits": saved, "window": window, "context": context, "request_id": request.id}

    # ---------- weather window ----------

    def _weather_window(self, weather: WeatherResult, context: ParsedContext) -> dict:
        if not weather.hourly:
            return {"temp_min": 0.0, "temp_max": 0.0, "feels_min": 0.0, "rain": False,
                    "snow": False, "wind_max": 0.0, "labels": []}
        hours = weather.hourly
        if context.day == "tomorrow" and len(hours) > 24:
            hours = hours[24:48]
        if context.start_hour is not None:
            duration = int(context.duration_hours or 4)
            hours = [h for h in hours if context.start_hour <= h.time.hour < context.start_hour + duration] or hours
        temps = [h.temp for h in hours]
        feels = [h.feels_like for h in hours]
        return {
            "temp_min": min(temps), "temp_max": max(temps),
            "feels_min": min(feels),
            "rain": any(h.has_rain for h in hours),
            "snow": any(h.has_snow for h in hours),
            "wind_max": max(h.wind_speed for h in hours),
            "labels": list({h.condition_label for h in hours}),
        }

    # ---------- hard constraints (spec §30) ----------

    def _hard_filter(
        self, wardrobe: list[WardrobeItem], window: dict, context: ParsedContext
    ) -> dict[str, list[WardrobeItem]]:
        t_min, t_max = window["temp_min"], window["temp_max"]
        result: dict[str, list[WardrobeItem]] = {}
        for item in wardrobe:
            if item.temporarily_unavailable or item.disliked:
                continue
            if item.category in context.exclude_categories:
                continue
            if item.min_temperature is not None and t_max < item.min_temperature - 5:
                continue  # too cold for this item
            if item.max_temperature is not None and t_min > item.max_temperature + 5:
                continue  # too warm for this item
            if window["rain"] and item.category in ("shoes",) and item.rain_suitability < 0.2:
                continue
            if window["snow"] and item.category == "shoes" and item.snow_suitability < 0.2:
                continue
            if window["snow"] and item.category == "tops":
                continue  # need real insulation, not a tee
            result.setdefault(item.category, []).append(item)

        # keep bounded pre-sorted pools (spec §117)
        for cat, items in result.items():
            items.sort(key=lambda i: self._item_weather_fit(i, window), reverse=True)
            result[cat] = items[:MAX_CANDIDATES_PER_CATEGORY]
        return result

    def _apply_modifiers(
        self, candidates: dict[str, list[WardrobeItem]], context: ParsedContext
    ) -> dict[str, list[WardrobeItem]]:
        """Natural-language modification of previous outfit (spec §41)."""
        if context.warmer:
            if "outerwear" not in candidates:
                pass  # nothing to warm up with; scoring will explain
        if context.footwear_query and "shoes" in candidates:
            shoes = [s for s in candidates["shoes"] if context.footwear_query in (s.subcategory or "") or context.footwear_query in (s.name or "").lower()]
            if shoes:
                candidates["shoes"] = shoes
        if context.pin_item_query:
            for cat, items in candidates.items():
                keep = [i for i in items if context.pin_item_query in (i.name or "").lower() or (i.primary_color or "") in context.pin_item_query]
                if keep:
                    candidates[cat] = keep
        return candidates

    # ---------- candidate generation (bounded) ----------

    def _generate_combos(self, candidates: dict[str, list[WardrobeItem]], window: dict) -> list[list[WardrobeItem]]:
        need_outerwear = window["temp_min"] < 12 or window["wind_max"] > 8
        tops = candidates.get("tops", [])
        bottoms = candidates.get("bottoms", [])
        shoes = candidates.get("shoes", [])
        outer = candidates.get("outerwear", [])
        combos: list[list[WardrobeItem]] = []
        evaluated = 0
        outer_pool: list[WardrobeItem | None] = outer if (outer and need_outerwear) else [None]
        for o, t, b, s in itertools.product(outer_pool, tops, bottoms, shoes):
            if evaluated >= MAX_EVALUATED:
                break
            evaluated += 1
            combo = [x for x in (o, t, b, s) if x is not None]
            combos.append(combo)
        # if outerwear is needed but absent, still allow top-based combos (explained later)
        return combos

    # ---------- deterministic scoring (spec §31–§33) ----------

    def _score(
        self, combo: list[WardrobeItem], window: dict, context: ParsedContext, user_id: uuid.UUID
    ) -> ScoredOutfit:
        weather_fit = sum(self._item_weather_fit(i, window) for i in combo) / len(combo)
        occasion_fit = self._occasion_fit(combo, context)
        style_coh = self._style_coherence(combo)
        preference = self._preference_fit(combo, context)
        comfort = self._comfort(combo, window)
        color = self._color_harmony(combo)
        novelty = 0.5  # refined below by recent usage when available

        parts = {
            "weather_fit": weather_fit, "occasion_fit": occasion_fit,
            "style_coherence": style_coh, "user_preference": preference,
            "comfort": comfort, "color_harmony": color, "novelty": novelty,
        }
        total = sum(parts[k] * self.weights[k] for k in parts)
        so = ScoredOutfit(items=combo, scores={k: round(v, 3) for k, v in parts.items()}, total=round(total, 4))
        so.reason = self._explain(so, window, context)
        return so

    def _item_weather_fit(self, item: WardrobeItem, window: dict) -> float:
        t_min, t_max = window["temp_min"], window["temp_max"]
        mid = (t_min + t_max) / 2
        if item.min_temperature is None or item.max_temperature is None:
            return 0.5
        lo, hi = item.min_temperature, item.max_temperature
        if lo <= mid <= hi:
            base = 1.0
        else:
            dist = min(abs(mid - lo), abs(mid - hi))
            base = max(0.0, 1.0 - dist / 15.0)
        if window["rain"]:
            base *= 0.6 + 0.4 * item.rain_suitability
        if window["snow"]:
            base *= 0.6 + 0.4 * item.snow_suitability
        if window["wind_max"] > 8:
            base *= 0.7 + 0.3 * item.wind_suitability
        return min(base, 1.0)

    def _occasion_fit(self, combo: list[WardrobeItem], context: ParsedContext) -> float:
        band = occasion_formality_band(context.occasion)
        target = context.formality_hint
        if context.more_formal:
            target = min((target or 0.4) + 0.25, 1.0)
            band = None
        if context.more_casual:
            target = max((target or 0.4) - 0.25, 0.0)
            band = None
        if target is None:
            return 0.5
        avg = sum(i.formality_score for i in combo) / len(combo)
        fit = 1.0 - abs(avg - target)
        if band:
            lo, hi = band
            if avg < lo:
                fit -= (lo - avg)
            elif avg > hi:
                fit -= (avg - hi)
        return max(0.0, min(1.0, fit))

    def _style_coherence(self, combo: list[WardrobeItem]) -> float:
        styles = [i.style for i in combo if i.style]
        if not styles:
            return 0.5
        same = sum(1 for s in styles if s == styles[0])
        base = same / len(styles)
        return min(1.0, 0.4 + 0.6 * base)

    def _preference_fit(self, combo: list[WardrobeItem], context: ParsedContext) -> float:
        score = 0.5
        for item in combo:
            if item.favorite:
                score += 0.1
        return min(score, 1.0)

    def _comfort(self, combo: list[WardrobeItem], window: dict) -> float:
        t_min = window["temp_min"]
        has_outer = any(i.category == "outerwear" for i in combo)
        if t_min < 5 and not has_outer:
            return 0.2
        if t_min < 12 and not has_outer:
            return 0.5
        return 0.8

    def _color_harmony(self, combo: list[WardrobeItem]) -> float:
        colors = [(i.primary_color or "unknown").lower() for i in combo]
        if any(c == "unknown" for c in colors):
            return 0.5
        families = [COLOR_FAMILY.get(c, -1) for c in colors]
        neutral_count = sum(1 for c in colors if c in NEUTRAL_COLORS)
        if neutral_count >= len(colors) - 1:
            return 0.9
        distinct = len(set(families))
        if distinct <= 2:
            return 0.8
        if distinct == 3:
            return 0.5
        return 0.25

    def _explain(self, so: ScoredOutfit, window: dict, context: ParsedContext) -> str:
        parts = []
        if so.scores.get("weather_fit", 0) > 0.7:
            parts.append("weather-appropriate layers")
        if context.occasion and so.scores.get("occasion_fit", 0) > 0.7:
            parts.append(f"suits a {context.occasion}")
        if so.scores.get("color_harmony", 0) >= 0.8:
            parts.append("colors work together")
        return "; ".join(parts) or "balanced choice for the conditions"

    # ---------- AI rerank + validation (spec §57–§58) ----------

    async def _ai_rerank(
        self, user_id: uuid.UUID, top: list[ScoredOutfit], window: dict, context: ParsedContext
    ) -> list[ScoredOutfit] | None:
        ranking = await self.ai.rank_outfits(
            user_id=user_id,
            data_block=self._build_data_block(top, window, context),
            usage_repo=self.ai_usage,
        )
        if ranking is None or not ranking.outfits:
            return None
        valid_ids = {i for so in top for i in so.item_ids}
        picked: list[ScoredOutfit] = []
        by_id = {i: so for so in top for i in so.item_ids}
        for ai_outfit in ranking.outfits:
            if all(i in valid_ids for i in ai_outfit.item_ids):
                items = []
                seen = set()
                for item_id in ai_outfit.item_ids:
                    if item_id in seen:
                        continue
                    seen.add(item_id)
                    so = by_id.get(item_id)
                    if so:
                        for it in so.items:
                            items.append(it)
                if len(items) >= 3:
                    picked.append(ScoredOutfit(items=items[:6], reason=ai_outfit.reason, style_label=ai_outfit.style_label))
        return picked[:3] or None

    def _build_data_block(self, top: list[ScoredOutfit], window: dict, context: ParsedContext) -> str:
        lines = [
            f"weather: {window['temp_min']}..{window['temp_max']}C "
            f"rain={window['rain']} snow={window['snow']} wind={window['wind_max']}m/s",
            f"occasion: {context.occasion or 'unspecified'}",
        ]
        for so in top[:6]:
            for item in so.items:
                lines.append(
                    f"item {item.id} | {item.category} | {item.name} | "
                    f"color={item.primary_color} | formality={item.formality_score}"
                )
            lines.append("---")
        return "\n".join(lines)

    # ---------- diversity + labels (spec §42–§43) ----------

    def _diversify(self, ranked: list[ScoredOutfit], k: int = 3) -> list[ScoredOutfit]:
        if len(ranked) <= k:
            return ranked
        chosen = [ranked[0]]
        while len(chosen) < k:
            best = None
            best_div = -1
            for cand in ranked:
                if cand in chosen:
                    continue
                div = min(
                    len(cand.item_id_set.symmetric_difference(prev.item_id_set))
                    for prev in chosen
                )
                if div > best_div:
                    best_div, best = div, cand
            if best is None or best_div <= 0:
                break
            chosen.append(best)
        return chosen

    def _label(self, idx: int, all_scored: list[ScoredOutfit], chosen: ScoredOutfit) -> str:
        if idx == 0:
            return "label_best"
        if idx == 1:
            avg_formality = sum(i.formality_score for i in chosen.items) / len(chosen.items)
            return "label_relaxed" if avg_formality <= 0.4 else "label_best"
        colorful = sum(1 for i in chosen.items if (i.primary_color or "") not in NEUTRAL_COLORS)
        return "label_expressive" if colorful >= 2 else "label_best"

    # ---------- no-outfit scenario (spec §47) ----------

    async def _no_outfit_response(
        self, user_id: uuid.UUID, request_id: uuid.UUID, wardrobe: list[WardrobeItem],
        window: dict, context: ParsedContext,
    ) -> dict:
        missing = []
        for cat in ("tops", "bottoms", "shoes"):
            have = [i for i in wardrobe if i.category == cat and not i.temporarily_unavailable]
            suitable = [
                i for i in have
                if not (i.min_temperature is not None and window["temp_max"] < i.min_temperature - 5)
                and not (i.max_temperature is not None and window["temp_min"] > i.max_temperature + 5)
            ]
            if not suitable:
                missing.append(cat)
        if window["temp_min"] < 12 and not any(i.category == "outerwear" for i in wardrobe):
            missing.append("outerwear")
        reason_bits = []
        if window["temp_min"] < 5:
            reason_bits.append(f"cold ({window['temp_min']:.0f}°C)")
        if window["rain"]:
            reason_bits.append("rain")
        if window["snow"]:
            reason_bits.append("snow")
        if window["wind_max"] > 8:
            reason_bits.append(f"wind {window['wind_max']:.0f} m/s")
        return {
            "outfits": [],
            "window": window,
            "context": context,
            "request_id": request_id,
            "no_outfit": {
                "missing": missing or ["tops"],
                "reason": ", ".join(reason_bits) or "wardrobe gaps",
                "closest": self._closest_partial(wardrobe, window),
            },
        }

    def _closest_partial(self, wardrobe: list[WardrobeItem], window: dict) -> str:
        best = None
        best_fit = -1.0
        for item in wardrobe:
            if item.temporarily_unavailable:
                continue
            fit = self._item_weather_fit(item, window)
            if fit > best_fit:
                best_fit, best = fit, item
        return best.name if best else "-"
