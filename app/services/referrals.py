"""Referral service (spec §76).

Rules enforced: no self-referral, one attribution per referred user,
reward issued exactly once, duplicate /start payloads safe (idempotent).
"""

from __future__ import annotations

import uuid

from sqlalchemy.ext.asyncio import AsyncSession

from app.config import Settings
from app.models.models import Referral, ReferralStatus, User
from app.repositories.billing import ReferralRepository
from app.repositories.platform import AnalyticsRepository
from app.repositories.users import UserRepository
from app.services.subscriptions import SubscriptionService


class ReferralService:
    def __init__(self, session: AsyncSession, settings: Settings) -> None:
        self.session = session
        self.settings = settings
        self.repo = ReferralRepository(session)
        self.users = UserRepository(session)
        self.subs = SubscriptionService(session, settings)
        self.analytics = AnalyticsRepository(session)

    async def record_referral(self, referred_user: User, referral_code: str) -> bool:
        """Returns True if attribution was created."""
        referrer = await self.users.get_by_referral_code(referral_code)
        if referrer is None:
            return False
        if referrer.id == referred_user.id:  # self-referral forbidden (spec §76)
            return False
        if await self.repo.find_for_referred(referred_user.id) is not None:
            return False  # one original attribution only
        await self.repo.add(Referral(referrer_id=referrer.id, referred_id=referred_user.id))
        await self.analytics.track(referrer.id, "referral_registered")
        return True

    async def on_first_item_added(self, user_id: uuid.UUID) -> bool:
        """Qualification event: referred user adds first wardrobe item → both rewarded."""
        referral = await self.repo.find_for_referred(user_id)
        if referral is None:
            return False
        if referral.status == ReferralStatus.rewarded.value:
            return False  # reward once, idempotent on duplicate events
        days = self.settings.referral_reward_days
        await self.subs.grant_pro_days(referral.referrer_id, days)
        await self.subs.grant_pro_days(referral.referred_id, days)
        await self.repo.mark_rewarded(referral.id)
        await self.analytics.track(referral.referrer_id, "referral_rewarded")
        return True

    async def stats(self, user_id: uuid.UUID) -> tuple[int, int]:
        return await self.repo.stats_for_user(user_id)
