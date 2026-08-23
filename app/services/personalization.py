"""Personalization memory + feedback translation (spec §34–§36, §40)."""

from __future__ import annotations

import re
import uuid

from sqlalchemy.ext.asyncio import AsyncSession

from app.repositories.platform import AnalyticsRepository
from app.repositories.recommendations import OutfitRepository, PreferenceRepository
from app.models.models import Outfit


class PersonalizationService:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session
        self.prefs = PreferenceRepository(session)
        self.outfits = OutfitRepository(session)
        self.analytics = AnalyticsRepository(session)

    async def record_onboarding(self, user_id: uuid.UUID, answers: dict) -> None:
        """Seed preferences from the style quiz (source=onboarding, spec §9)."""
        if "style" in answers:
            await self.prefs.record(
                user_id, "STYLE", answers["style"], sentiment=1.0, confidence=0.7, source="onboarding"
            )
        for color in answers.get("favorite_colors", []):
            await self.prefs.record(
                user_id, "COLOR", color, sentiment=1.0, confidence=0.6, source="onboarding"
            )
        for color in answers.get("disliked_colors", []):
            await self.prefs.record(
                user_id, "COLOR", color, sentiment=-1.0, confidence=0.6, source="onboarding"
            )
        if "bright" in answers:
            sentiment = {"love": 1.0, "ok": 0.0, "neutral": -0.5}.get(answers["bright"], 0.0)
            await self.prefs.record(
                user_id, "COLOR", "bright", sentiment=sentiment, confidence=0.5, source="onboarding"
            )
        if "footwear" in answers:
            await self.prefs.record(
                user_id, "FOOTWEAR", answers["footwear"], sentiment=1.0, confidence=0.6,
                source="onboarding",
            )

    async def record_feedback(
        self, user_id: uuid.UUID, outfit: Outfit, feedback: str, text: str | None = None
    ) -> None:
        """Translate like/dislike/free-text into structured signals (spec §40)."""
        await self.outfits.set_feedback(user_id, outfit.id, feedback, text)
        sign = 1.0 if feedback == "like" else (-1.0 if feedback == "dislike" else 0.0)
        for item_id in outfit.item_ids:
            await self.prefs.record(
                user_id, "ITEM", str(item_id), sentiment=sign,
                confidence=0.8, source="feedback",
                strength_delta=0.5 if sign else 1.0,
            )
        if feedback == "dislike":
            await self.analytics.track(user_id, "outfit_disliked")
        elif feedback == "like":
            await self.analytics.track(user_id, "outfit_liked")
        if text:
            await self._parse_free_text(user_id, text)

    async def _parse_free_text(self, user_id: uuid.UUID, text: str) -> None:
        """Best-effort deterministic signal extraction from free-text feedback."""
        lowered = text.lower()
        color_words = {
            "black": "black", "white": "white", "blue": "blue", "red": "red",
            "green": "green", "gray": "gray", "grey": "gray", "beige": "beige",
            "brown": "brown", "чёрн": "black", "бел": "white", "син": "blue",
            "красн": "red", "зелён": "green", "сер": "gray", "бежев": "beige",
            "коричн": "brown",
        }
        negative = bool(re.search(r"\b(не люблю|hate|don'?t like|не нрав|избав|убер|no more)", lowered))
        for word, color in color_words.items():
            if re.search(rf"\b{word}", lowered):
                await self.prefs.record(
                    user_id, "COLOR", color,
                    sentiment=-1.0 if negative else 1.0,
                    confidence=0.5, source="feedback_text",
                )
                break
        if re.search(r"\b(формал|formal|офисн|делов)", lowered):
            await self.prefs.record(
                user_id, "FORMALITY", "up" if not negative else "down",
                sentiment=0.5 if not negative else -0.5, confidence=0.4, source="feedback_text",
            )
        elif re.search(r"\b(кэжуал|casual|спорт)", lowered):
            await self.prefs.record(
                user_id, "FORMALITY", "down" if not negative else "up",
                sentiment=-0.5 if not negative else 0.5, confidence=0.4, source="feedback_text",
            )

    async def record_selection(self, user_id: uuid.UUID, outfit: Outfit) -> None:
        """User picked/kept an outfit — mild positive signal (spec §34)."""
        for item_id in outfit.item_ids:
            await self.prefs.record(
                user_id, "ITEM", str(item_id), sentiment=0.3,
                confidence=0.5, source="selection", strength_delta=0.3,
            )

    async def memory_view(self, user_id: uuid.UUID) -> list[dict]:
        prefs = await self.prefs.all_for_user(user_id)
        return [
            {
                "id": str(p.id),
                "category": p.category,
                "key": p.key,
                "sentiment": p.sentiment,
                "strength": p.strength,
                "source": p.source,
            }
            for p in prefs
        ]

    async def reset_style(self, user_id: uuid.UUID) -> None:
        """Reset derived preference signals; wardrobe untouched (spec §90)."""
        await self.prefs.delete_for_user(user_id)
