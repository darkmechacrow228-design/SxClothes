"""Admin service: dashboard stats, user lookup, grants, audit (spec §77–§80)."""

from __future__ import annotations

import uuid
from datetime import timedelta

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.ai.router import AIRouter  # noqa: F401 (kept for future cost alerts)
from app.config import Settings
from app.models.models import User, UserStatus
from app.repositories.billing import ReferralRepository, SubscriptionRepository
from app.repositories.platform import (
    AIUsageRepository, AnalyticsRepository, AuditRepository, UserStatsRepository,
)
from app.repositories.users import UserRepository
from app.repositories.wardrobe import WardrobeRepository
from app.services.subscriptions import SubscriptionService


class AdminService:
    def __init__(self, session: AsyncSession, settings: Settings) -> None:
        self.session = session
        self.settings = settings
        self.users = UserRepository(session)
        self.stats = UserStatsRepository(session)
        self.ai_usage = AIUsageRepository(session)
        self.analytics = AnalyticsRepository(session)
        self.audit = AuditRepository(session)
        self.subs = SubscriptionService(session, settings)
        self.sub_repo = SubscriptionRepository(session)
        self.wardrobe = WardrobeRepository(session)
        self.referrals = ReferralRepository(session)

    async def dashboard(self) -> dict:
        now_minus_1 = (await self._now()) - timedelta(days=1)
        now_minus_7 = (await self._now()) - timedelta(days=7)
        now_minus_30 = (await self._now()) - timedelta(days=30)
        total = await self.stats.total_users()
        paid_counts = await self.sub_repo.count_by_status()
        paid = paid_counts.get("active", 0)
        trials = paid_counts.get("trialing", 0)
        recommendations = await self.analytics.count_event_since(
            "recommendation_generated", now_minus_30
        )
        referrals = await self.analytics.count_event("referral_rewarded")
        mau = await self.analytics.active_users(now_minus_30)
        dau = await self.analytics.active_users(now_minus_1)
        return {
            "users": total,
            "new_users": await self.stats.new_users_since(now_minus_7),
            "dau": dau,
            "mau": mau,
            "trials": trials,
            "paid": paid,
            "conversion": round(paid / total * 100, 1) if total else 0.0,
            "recommendations": recommendations,
            "ai_cost": await self.ai_usage.total_cost_since(now_minus_30),
            "referrals": referrals,
        }

    @staticmethod
    async def _now():
        from app.models.models import utcnow

        return utcnow()

    async def user_view(self, telegram_id: int) -> dict | None:
        user = await self.users.get_by_telegram_id(telegram_id)
        if user is None:
            return None
        sub = await self.sub_repo.latest_for_user(user.id)
        return {
            "id": user.telegram_id,
            "username": user.username,
            "lang": user.language,
            "registered": user.created_at.strftime("%Y-%m-%d"),
            "items": await self.wardrobe.count(user.id),
            "plan": sub.plan if sub else "free",
            "status": sub.status if sub else "none",
            "activity": user.last_activity_at.strftime("%Y-%m-%d %H:%M"),
            "ai_cost": await self.ai_usage.cost_for_user(user.id),
        }

    async def grant_days(self, admin: User, telegram_id: int, days: int) -> bool:
        target = await self.users.get_by_telegram_id(telegram_id)
        if target is None:
            return False
        await self.subs.grant_pro_days(target.id, days)
        await self.audit.log(
            admin.id, admin.telegram_id, "SUBSCRIPTION_GRANTED",
            target=str(telegram_id), metadata={"days": days},
        )
        return True

    async def block_user(self, admin: User, telegram_id: int) -> bool:
        target = await self.users.get_by_telegram_id(telegram_id)
        if target is None:
            return False
        await self.users.set_status(target.id, UserStatus.blocked)
        await self.audit.log(
            admin.id, admin.telegram_id, "USER_BLOCKED", target=str(telegram_id)
        )
        return True

    async def unblock_user(self, admin: User, telegram_id: int) -> bool:
        target = await self.users.get_by_telegram_id(telegram_id)
        if target is None:
            return False
        await self.users.set_status(target.id, UserStatus.active)
        await self.audit.log(
            admin.id, admin.telegram_id, "USER_UNBLOCKED", target=str(telegram_id)
        )
        return True

    async def recent_audit(self, limit: int = 10):
        return await self.audit.recent(limit)

    async def all_active_users(self) -> list[User]:
        result = await self.session.execute(
            select(User).where(User.status == UserStatus.active.value)
        )
        return list(result.scalars().all())
