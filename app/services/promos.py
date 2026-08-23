"""Promo code service (spec §75). Admin-only creation; atomic redemption."""

from __future__ import annotations

import uuid

from sqlalchemy.ext.asyncio import AsyncSession

from app.config import Settings
from app.models.models import PromoCode
from app.repositories.billing import PromoRepository
from app.repositories.platform import AnalyticsRepository
from app.services.subscriptions import SubscriptionService


class PromoError(RuntimeError):
    pass


class PromoService:
    def __init__(self, session: AsyncSession, settings: Settings) -> None:
        self.session = session
        self.settings = settings
        self.repo = PromoRepository(session)
        self.subs = SubscriptionService(session, settings)
        self.analytics = AnalyticsRepository(session)

    async def create(
        self, code: str, days: int, max_redemptions: int, *, created_by: uuid.UUID | None = None
    ) -> PromoCode:
        code = code.strip().upper()
        if not code.isalnum() or not (3 <= len(code) <= 24):
            raise PromoError("invalid code")
        if await self.repo.get_by_code(code) is not None:
            raise PromoError("code exists")
        if days <= 0 or max_redemptions <= 0:
            raise PromoError("invalid params")
        return await self.repo.create(
            PromoCode(code=code, benefit_days=days, max_redemptions=max_redemptions, created_by=created_by)
        )

    async def redeem(self, user_id: uuid.UUID, code: str) -> int:
        """Returns granted days; raises PromoError on any refusal."""
        promo = await self.repo.get_by_code(code)
        if promo is None or not promo.active:
            raise PromoError("invalid")
        from app.models.models import utcnow

        if promo.expires_at is not None and promo.expires_at < utcnow():
            raise PromoError("expired")
        if await self.repo.already_redeemed(promo.id, user_id):
            raise PromoError("used")
        if not await self.repo.redeem(promo.id, user_id):  # atomic (spec §75)
            raise PromoError("exhausted")
        await self.subs.grant_pro_days(user_id, promo.benefit_days)
        await self.analytics.track(user_id, "promo_redeemed", {"code": promo.code})
        return promo.benefit_days
