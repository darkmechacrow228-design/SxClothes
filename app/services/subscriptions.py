"""Subscription state machine (spec §73) and payment-driven activation.

States: trialing -> active -> cancelled (auto-renew off) -> expired.
All mutations go through this service; handlers never flip status directly.
"""

from __future__ import annotations

import uuid
from datetime import timedelta

from sqlalchemy.ext.asyncio import AsyncSession

from app.config import Settings
from app.models.models import (
    Payment, PaymentStatus, Subscription, SubscriptionStatus, utcnow,
)
from app.repositories.billing import PaymentRepository, SubscriptionRepository
from app.repositories.platform import AnalyticsRepository


class SubscriptionService:
    def __init__(self, session: AsyncSession, settings: Settings) -> None:
        self.session = session
        self.settings = settings
        self.sub_repo = SubscriptionRepository(session)
        self.pay_repo = PaymentRepository(session)
        self.analytics = AnalyticsRepository(session)

    async def start_trial(self, user_id: uuid.UUID) -> Subscription:
        existing = await self.sub_repo.active_for_user(user_id)
        if existing:
            return existing
        end = utcnow() + timedelta(days=self.settings.trial_days)
        sub = Subscription(
            user_id=user_id,
            status=SubscriptionStatus.trialing.value,
            plan="trial",
            period_end=end,
        )
        sub = await self.sub_repo.add(sub)
        await self.analytics.track(user_id, "trial_started")
        return sub

    async def activate_from_payment(
        self, user_id: uuid.UUID, provider_charge_id: str, amount_stars: int
    ) -> tuple[Subscription, Payment]:
        """Idempotent activation: the same charge id never double-activates (spec §66)."""
        existing_pay = await self.pay_repo.get_by_charge_id(provider_charge_id)
        if existing_pay is not None and existing_pay.status == PaymentStatus.succeeded.value:
            sub = await self.sub_repo.active_for_user(user_id)
            assert sub is not None
            return sub, existing_pay
        now = utcnow()
        end = now + timedelta(days=30)
        old = await self.sub_repo.active_for_user(user_id)
        if old:
            await self.sub_repo.set_status(old.id, SubscriptionStatus.cancelled, cancelled_at=now)
        sub = Subscription(
            user_id=user_id,
            status=SubscriptionStatus.active.value,
            plan="pro",
            period_start=now,
            period_end=end,
            price_rub=self.settings.pro_price_rub,
            auto_renew=True,
        )
        sub = await self.sub_repo.add(sub)
        payment = Payment(
            user_id=user_id,
            provider="telegram_stars",
            provider_charge_id=provider_charge_id,
            telegram_payment_charge_id=provider_charge_id,
            amount_stars=amount_stars,
            amount_rub=self.settings.pro_price_rub,
            status=PaymentStatus.succeeded.value,
            subscription_id=sub.id,
            processed_at=now,
        )
        payment = await self.pay_repo.add(payment)
        await self.analytics.track(user_id, "subscription_started", {"plan": "pro"})
        return sub, payment

    async def cancel_auto_renew(self, user_id: uuid.UUID) -> bool:
        sub = await self.sub_repo.active_for_user(user_id)
        if sub is None:
            return False
        sub.auto_renew = False
        await self.sub_repo.set_status(sub.id, SubscriptionStatus.cancelled)
        await self.session.flush()
        await self.analytics.track(user_id, "subscription_cancelled")
        return True

    async def grant_pro_days(self, user_id: uuid.UUID, days: int) -> Subscription:
        """Admin grant / promo / referral reward: extends or creates active PRO."""
        now = utcnow()
        sub = await self.sub_repo.active_for_user(user_id)
        if sub is not None:
            base = max(sub.period_end, now)
            sub.period_end = base + timedelta(days=days)
            sub.status = SubscriptionStatus.active.value
            sub.plan = "pro"
            await self.session.flush()
            return sub
        sub = Subscription(
            user_id=user_id,
            status=SubscriptionStatus.active.value,
            plan="pro",
            period_start=now,
            period_end=now + timedelta(days=days),
            auto_renew=False,
        )
        return await self.sub_repo.add(sub)

    async def expire_subscriptions(self) -> list[uuid.UUID]:
        """Lazy + schedulable expiry sweep (spec §73)."""
        now = utcnow()
        expired = await self.sub_repo.expiring_before(now)
        user_ids: list[uuid.UUID] = []
        for sub in expired:
            await self.sub_repo.set_status(
                sub.id, SubscriptionStatus.expired, expired_reason="period_end"
            )
            user_ids.append(sub.user_id)
            await self.analytics.track(sub.user_id, "subscription_expired")
        return user_ids
