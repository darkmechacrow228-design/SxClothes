"""Billing repositories: subscriptions, payments, promos, quotas, referrals.

Idempotency notes (spec §66):
- payments are unique per provider_charge_id (DB constraint);
- promo redemption uses a conditional atomic UPDATE to survive concurrent claims;
- referrals have one attribution per referred user (unique constraint).
"""

from __future__ import annotations

import uuid
from datetime import datetime, timedelta

from sqlalchemy import func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.models import (
    Payment, PaymentStatus, PromoCode, PromoRedemption, Referral, ReferralStatus,
    Subscription, SubscriptionStatus, UsageQuota,
)


class SubscriptionRepository:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def active_for_user(self, user_id: uuid.UUID) -> Subscription | None:
        result = await self.session.execute(
            select(Subscription)
            .where(
                Subscription.user_id == user_id,
                Subscription.status.in_(
                    [SubscriptionStatus.trialing.value, SubscriptionStatus.active.value]
                ),
            )
            .order_by(Subscription.period_end.desc())
            .limit(1)
        )
        return result.scalar_one_or_none()

    async def latest_for_user(self, user_id: uuid.UUID) -> Subscription | None:
        result = await self.session.execute(
            select(Subscription)
            .where(Subscription.user_id == user_id)
            .order_by(Subscription.created_at.desc())
            .limit(1)
        )
        return result.scalar_one_or_none()

    async def add(self, sub: Subscription) -> Subscription:
        self.session.add(sub)
        await self.session.flush()
        return sub

    async def set_status(self, sub_id: uuid.UUID, status: SubscriptionStatus, **extra: object) -> None:
        await self.session.execute(
            update(Subscription).where(Subscription.id == sub_id).values(status=status.value, **extra)
        )

    async def expiring_before(self, moment: datetime) -> list[Subscription]:
        result = await self.session.execute(
            select(Subscription).where(
                Subscription.status.in_(
                    [SubscriptionStatus.trialing.value, SubscriptionStatus.active.value]
                ),
                Subscription.period_end <= moment,
            )
        )
        return list(result.scalars().all())

    async def count_by_status(self) -> dict[str, int]:
        result = await self.session.execute(
            select(Subscription.status, func.count()).group_by(Subscription.status)
        )
        return {status: int(count) for status, count in result.all()}


class PaymentRepository:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def add(self, payment: Payment) -> Payment:
        self.session.add(payment)
        await self.session.flush()
        return payment

    async def get_by_charge_id(self, provider_charge_id: str) -> Payment | None:
        result = await self.session.execute(
            select(Payment).where(Payment.provider_charge_id == provider_charge_id)
        )
        return result.scalar_one_or_none()

    async def mark(
        self, payment_id: uuid.UUID, status: PaymentStatus, **extra: object
    ) -> None:
        from app.models.models import utcnow

        await self.session.execute(
            update(Payment)
            .where(Payment.id == payment_id)
            .values(status=status.value, processed_at=utcnow(), **extra)
        )


class QuotaRepository:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    @staticmethod
    def period(now: datetime | None = None) -> str:
        return (now or datetime.now()).strftime("%Y-%m")

    async def _get_or_create(self, user_id: uuid.UUID) -> UsageQuota:
        period = self.period()
        result = await self.session.execute(
            select(UsageQuota).where(
                UsageQuota.user_id == user_id, UsageQuota.period == period
            )
        )
        quota = result.scalar_one_or_none()
        if quota is None:
            quota = UsageQuota(user_id=user_id, period=period)
            self.session.add(quota)
            await self.session.flush()
        return quota

    async def used(self, user_id: uuid.UUID) -> UsageQuota:
        return await self._get_or_create(user_id)

    async def increment_recommendation(self, user_id: uuid.UUID) -> int:
        quota = await self._get_or_create(user_id)
        quota.recommendations_used += 1
        await self.session.flush()
        return quota.recommendations_used

    async def increment_upload(self, user_id: uuid.UUID) -> int:
        quota = await self._get_or_create(user_id)
        quota.uploads_used += 1
        await self.session.flush()
        return quota.uploads_used


class PromoRepository:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def create(self, promo: PromoCode) -> PromoCode:
        self.session.add(promo)
        await self.session.flush()
        return promo

    async def get_by_code(self, code: str) -> PromoCode | None:
        result = await self.session.execute(
            select(PromoCode).where(PromoCode.code == code.strip().upper())
        )
        return result.scalar_one_or_none()

    async def already_redeemed(self, promo_id: uuid.UUID, user_id: uuid.UUID) -> bool:
        result = await self.session.execute(
            select(func.count())
            .select_from(PromoRedemption)
            .where(PromoRedemption.promo_id == promo_id, PromoRedemption.user_id == user_id)
        )
        return (await result).scalar_one() > 0

    async def redeem(self, promo_id: uuid.UUID, user_id: uuid.UUID) -> bool:
        """Atomic redemption — guards against race-condition abuse (spec §75)."""
        result = await self.session.execute(
            update(PromoCode)
            .where(
                PromoCode.id == promo_id,
                PromoCode.active.is_(True),
                PromoCode.current_redemptions < PromoCode.max_redemptions,
            )
            .values(current_redemptions=PromoCode.current_redemptions + 1)
        )
        if result.rowcount != 1:
            await self.session.rollback()
            return False
        self.session.add(PromoRedemption(promo_id=promo_id, user_id=user_id))
        await self.session.flush()
        return True


class ReferralRepository:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def add(self, referral: Referral) -> Referral:
        self.session.add(referral)
        await self.session.flush()
        return referral

    async def find_for_referred(self, referred_user_id: uuid.UUID) -> Referral | None:
        result = await self.session.execute(
            select(Referral).where(Referral.referred_id == referred_user_id)
        )
        return result.scalar_one_or_none()

    async def stats_for_user(self, user_id: uuid.UUID) -> tuple[int, int]:
        result = await self.session.execute(
            select(Referral.status, func.count())
            .where(Referral.referrer_id == user_id)
            .group_by(Referral.status)
        )
        counts = {status: int(n) for status, n in result.all()}
        invited = sum(counts.values())
        rewarded = counts.get(ReferralStatus.rewarded.value, 0)
        return invited, rewarded

    async def mark_rewarded(self, referral_id: uuid.UUID) -> None:
        from app.models.models import utcnow

        await self.session.execute(
            update(Referral)
            .where(Referral.id == referral_id)
            .values(
                status=ReferralStatus.rewarded.value,
                reward_issued_at=utcnow(),
            )
        )


def plus_days(days: int) -> datetime:
    return datetime.now().astimezone() + timedelta(days=days)
