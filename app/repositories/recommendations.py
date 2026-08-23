"""Outfits & preference-memory repositories (user-scoped)."""

from __future__ import annotations

import uuid
from datetime import datetime, timedelta

from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.models import Outfit, RecommendationRequest, UserPreference


class OutfitRepository:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def add(self, outfit: Outfit) -> Outfit:
        self.session.add(outfit)
        await self.session.flush()
        return outfit

    async def get(self, user_id: uuid.UUID, outfit_id: uuid.UUID) -> Outfit | None:
        result = await self.session.execute(
            select(Outfit).where(Outfit.user_id == user_id, Outfit.id == outfit_id)
        )
        return result.scalar_one_or_none()

    async def history(self, user_id: uuid.UUID, limit: int = 20) -> list[Outfit]:
        result = await self.session.execute(
            select(Outfit)
            .where(Outfit.user_id == user_id)
            .order_by(Outfit.created_at.desc())
            .limit(limit)
        )
        return list(result.scalars().all())

    async def favorites(self, user_id: uuid.UUID, limit: int = 50) -> list[Outfit]:
        result = await self.session.execute(
            select(Outfit)
            .where(Outfit.user_id == user_id, Outfit.is_favorite.is_(True))
            .order_by(Outfit.created_at.desc())
            .limit(limit)
        )
        return list(result.scalars().all())

    async def recent_item_ids(self, user_id: uuid.UUID, days: int = 14) -> list[str]:
        """Item ids used in recent outfits — input for novelty scoring (spec §144)."""
        cutoff = datetime.now().astimezone() - timedelta(days=days)
        result = await self.session.execute(
            select(Outfit.item_ids).where(
                Outfit.user_id == user_id, Outfit.created_at >= cutoff
            )
        )
        seen: list[str] = []
        for (item_ids,) in result.all():
            seen.extend(str(x) for x in item_ids)
        return seen

    async def set_feedback(
        self, user_id: uuid.UUID, outfit_id: uuid.UUID, feedback: str | None, text: str | None = None
    ) -> Outfit | None:
        outfit = await self.get(user_id, outfit_id)
        if outfit is None:
            return None
        outfit.feedback = feedback
        if text is not None:
            outfit.feedback_text = text
        await self.session.flush()
        return outfit

    async def set_favorite(self, user_id: uuid.UUID, outfit_id: uuid.UUID, value: bool) -> Outfit | None:
        outfit = await self.get(user_id, outfit_id)
        if outfit is None:
            return None
        outfit.is_favorite = value
        await self.session.flush()
        return outfit

    async def delete_all_for_user(self, user_id: uuid.UUID) -> None:
        await self.session.execute(delete(Outfit).where(Outfit.user_id == user_id))


class RequestRepository:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def add(self, request: RecommendationRequest) -> RecommendationRequest:
        self.session.add(request)
        await self.session.flush()
        return request

    async def get(self, user_id: uuid.UUID, request_id: uuid.UUID) -> RecommendationRequest | None:
        result = await self.session.execute(
            select(RecommendationRequest).where(
                RecommendationRequest.user_id == user_id,
                RecommendationRequest.id == request_id,
            )
        )
        return result.scalar_one_or_none()


class PreferenceRepository:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def record(
        self,
        user_id: uuid.UUID,
        category: str,
        key: str,
        *,
        value: str | None = None,
        sentiment: float = 0.0,
        confidence: float = 0.5,
        source: str = "behavior",
        strength_delta: float = 1.0,
    ) -> UserPreference:
        """Upsert: repeated signals strengthen instead of duplicating (spec §35)."""
        result = await self.session.execute(
            select(UserPreference).where(
                UserPreference.user_id == user_id,
                UserPreference.category == category,
                UserPreference.key == key,
            )
        )
        pref = result.scalar_one_or_none()
        from app.models.models import utcnow

        if pref is None:
            pref = UserPreference(
                user_id=user_id,
                category=category,
                key=key,
                value=value,
                sentiment=sentiment,
                confidence=confidence,
                source=source,
                strength=strength_delta,
            )
            self.session.add(pref)
        else:
            # sentiment decays toward the new observation instead of blind overwrite
            pref.sentiment = round((pref.sentiment + sentiment) / 2, 3)
            pref.strength = round(min(pref.strength + strength_delta, 20.0), 3)
            pref.confidence = round(min(max(pref.confidence, confidence) + 0.05, 1.0), 3)
            pref.last_confirmed_at = utcnow()
            if value is not None:
                pref.value = value
        await self.session.flush()
        return pref

    async def all_for_user(self, user_id: uuid.UUID) -> list[UserPreference]:
        result = await self.session.execute(
            select(UserPreference)
            .where(UserPreference.user_id == user_id)
            .order_by(UserPreference.category, UserPreference.key)
        )
        return list(result.scalars().all())

    async def delete_for_user(self, user_id: uuid.UUID, pref_id: uuid.UUID | None = None) -> None:
        stmt = delete(UserPreference).where(UserPreference.user_id == user_id)
        if pref_id is not None:
            stmt = stmt.where(UserPreference.id == pref_id)
        await self.session.execute(stmt)

    async def strong_preferences(self, user_id: uuid.UUID, min_strength: float = 2.0) -> list[UserPreference]:
        result = await self.session.execute(
            select(UserPreference).where(
                UserPreference.user_id == user_id,
                UserPreference.strength >= min_strength,
                UserPreference.sentiment != 0.0,
            )
        )
        return list(result.scalars().all())
