"""Deterministic mock AI providers (spec §107).

Fully offline, no network, stable outputs — used in tests, CI and as the
fallback when a real provider is unconfigured or failing (spec §56).
The vision mock classifies from the caption text; without a caption it returns
a low-confidence neutral guess and is honest about it (spec §12).
"""

from __future__ import annotations

import re

from app.ai.schemas import ParsedContext, StylistOutfit, StylistRanking, WardrobeAttributes

# keyword → (category, subcategory, formality, style, temp range)
_RULES: list[tuple[str, tuple]] = [
    (r"\b(oxford|рубаш|shirt|blouse|футбол|t-?shirt|поло|sweater|свитер|hoodie|худи|джемпер|top|блуз)", ("tops", None)),
    (r"\b(jeans|джинс|pants|брюк|trousers|шорт|shorts|skirt|юбк|chinos)", ("bottoms", None)),
    (r"\b(coat|пальто|jacket|куртк|parka|парк|trench|плщ|windbreaker|outerwear|пуховик|овер|overshirt)", ("outerwear", None)),
    (r"\b(sneaker|кроссовк|shoe|обув|boot|ботинк|loafer|лофер|derby|oxford shoe|сандали|sandals)", ("shoes", None)),
    (r"\b(hat|шапк|cap|кепк|bag|сумк|belt|ремень|watch|часы|scarf-lite|аксессуар|accessor)", ("accessories", None)),
    (r"\b(scarf|шарф|glove|перчатк|umbrella|зонт|mitten|варежк)", ("seasonal", None)),
]

_FORMAL = [
    (r"\b(класс|classic|formal|офис|office|suit|костюм|dress shirt|смокинг)", 0.85, "classic"),
    (r"\b(smart casual|смарт|бизнес|business)", 0.6, "smart casual"),
    (r"\b(street|стрит|oversized|oversize)", 0.2, "street"),
    (r"\b(casual|кэжуал|спорт|sport)", 0.25, "casual"),
]

_COLORS = {
    "white": "белый", "black": "чёрный", "gray": "серый", "grey": "серый",
    "blue": "синий", "navy": "тёмно-синий", "red": "красный", "green": "зелёный",
    "yellow": "жёлтый", "brown": "коричневый", "beige": "бежевый",
    "pink": "розовый", "orange": "оранжевый", "purple": "фиолетовый",
    "denim": "синий деним", "crema": "кремовый", "cream": "кремовый",
}

_TEMPS: dict[str, tuple[float, float]] = {
    "tops": (12.0, 32.0),
    "bottoms": (5.0, 32.0),
    "outerwear": (-25.0, 14.0),
    "shoes": (-10.0, 32.0),
    "accessories": (-5.0, 30.0),
    "seasonal": (-20.0, 8.0),
}


def _detect_color(text: str) -> str | None:
    lowered = text.lower()
    for eng, rus in _COLORS.items():
        if re.search(rf"\b{eng}", lowered) or rus in lowered:
            return eng if eng != "grey" else "gray"
    return None


class MockVisionProvider:
    name = "mock"

    async def analyze_item(
        self, *, image_bytes: bytes | None, caption: str | None, model: str
    ) -> WardrobeAttributes:
        text = (caption or "").lower()
        category: str | None = None
        for pattern, (cat, _sub) in _RULES:
            if re.search(pattern, text):
                category = cat
                break
        if category is None and image_bytes is not None:
            category = "tops"  # neutral honest guess, low confidence
        confidence = 0.75 if (caption and category) else (0.35 if category else 0.2)
        formality, style = 0.3, "casual"
        for pattern, score, style_name in _FORMAL:
            if re.search(pattern, text):
                formality, style = score, style_name
                break
        min_t, max_t = _TEMPS.get(category or "tops", (5.0, 30.0))
        season: list[str] = []
        if max_t < 16:
            season = ["autumn", "winter", "spring"]
        elif min_t > 10:
            season = ["spring", "summer"]
        else:
            season = ["spring", "autumn"]
        name = (caption or "").strip()[:60] or "Wardrobe item"
        return WardrobeAttributes(
            category=category,
            subcategory=None,
            name=name,
            primary_color=_detect_color(text),
            style=style if category else None,
            formality_score=formality,
            season=season,
            min_temperature=min_t,
            max_temperature=max_t,
            rain_suitability=0.4 if category in {"shoes", "seasonal"} else 0.5,
            snow_suitability=0.5 if category == "outerwear" else 0.3,
            wind_suitability=0.6 if category == "outerwear" else 0.4,
            ai_confidence=confidence,
        )


class MockTextProvider:
    name = "mock"

    async def complete_json(
        self, *, system: str, user: str, model: str, max_tokens: int = 1024
    ) -> dict:
        # The deterministic engine handles parsing/ranking on its own; the mock
        # text provider is a passthrough used only when a dict is expected.
        return {}


class MockImageProvider:
    name = "mock"

    async def generate_outfit_visual(self, *, prompt: str, model: str) -> bytes | None:
        # Honest fallback: mock does not produce images (spec §49–§50).
        return None


def mock_rank(candidates: list[dict], k: int = 3) -> StylistRanking:
    """Deterministic mock stylist used by the engine as AI-rerank fallback."""
    outfits: list[StylistOutfit] = []
    by_cat: dict[str, list[dict]] = {}
    for cand in candidates:
        by_cat.setdefault(cand["category"], []).append(cand)
    for i in range(k):
        picked: list[str] = []
        for cat in ("outerwear", "tops", "bottoms", "shoes"):
            bucket = by_cat.get(cat, [])
            if bucket:
                picked.append(bucket[min(i, len(bucket) - 1)]["id"])
        if len(picked) >= 3:
            outfits.append(
                StylistOutfit(item_ids=picked, style_label="casual", confidence=0.6, reason=None)
            )
    return StylistRanking(outfits=outfits)
