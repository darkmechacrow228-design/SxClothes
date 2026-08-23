"""Entitlement service (spec §74).

Centralised access control: never scatter ``if user.premium`` checks (spec §74).
Checks are: plan, trial, quota, history, personalization.
"""

from __future__ import annotations

import uuid
from datetime import datetime, timezone

from sqlalchemy.ext.asyncio import AsyncSession

from app.config import Settings
from app.models.models import SubscriptionStatus
from app.repositories.billing import QuotaRepository, SubscriptionRepository


class EntitlementService:
    def __init__(self, session: AsyncSession, settings: Settings) -> None:
        self.session = session
        self.settings = settings
        self.sub_repo = SubscriptionRepository(session)
        self.quota_repo = QuotaRepository(session)

    async def is_pro(self, user_id: uuid.UUID) -> bool:
        sub = await self.sub_repo.active_for_user(user_id)
        if sub is None:
            return False
        if sub.status == SubscriptionStatus.expired.value:
            return False
        if sub.period_end < datetime.now(timezone.utc):
            await self.sub_repo.set_status(sub.id, SubscriptionStatus.expired, expired_reason="period_end")
            return False
        return True

    async def plan_label(self, user_id: uuid.UUID) -> str:
        if await self.is_pro(user_id):
            sub = await self.sub_repo.active_for_user(user_id)
            if sub and sub.plan == "trial":
                return "trial"
            return "pro"
        return "free"

    async def trial_days_left(self, user_id: uuid.UUID) -> int | None:
        sub = await self.sub_repo.active_for_user(user_id)
        if sub is None or sub.plan != "trial":
            return None
        remaining = (sub.period_end - datetime.now(timezone.utc)).days
        return max(remaining, 0)

    async def can_add_item(self, user_id: uuid.UUID, current_count: int) -> tuple[bool, bool]:
        """Returns (allowed, is_at_limit)."""
        if await self.is_pro(user_id):
            return True, False
        at_limit = current_count >= self.settings.free_items_limit
        return not at_limit, at_limit

    async def can_recommend(self, user_id: uuid.UUID) -> tuple[bool, int, int]:
        """Returns (allowed, used, limit)."""
        if await self.is_pro(user_id):
            return True, 0, 0
        quota = await self.quota_repo.used(user_id)
        limit = self.settings.free_recommendations_per_month
        return quota.recommendations_used < limit, quota.recommendations_used, limit

    async def can_use_history(self, user_id: uuid.UUID) -> bool:
        return await self.is_pro(user_id)

    async def can_personalize(self, user_id: uuid.UUID) -> bool:
        return await self.is_pro(user_id)

    async def consume_recommendation(self, user_id: uuid.UUID) -> None:
        if not await self.is_pro(user_id):
            await self.quota_repo.increment_recommendation(user_id)

    async def consume_upload(self, user_id: uuid.UUID) -> None:
        await self.quota_repo.increment_upload(user_id)
