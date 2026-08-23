from __future__ import annotations

import uuid

from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.models.models import (
    OnboardingStage, User, UserStatus, UserStyleProfile, UserProfile,
)
from app.repositories.base import new_referral_code


class UserRepository:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def get_by_telegram_id(self, telegram_id: int) -> User | None:
        result = await self.session.execute(
            select(User).options(selectinload(User.style_profile)).where(User.telegram_id == telegram_id)
        )
        return result.scalar_one_or_none()

    async def get_by_id(self, user_id: uuid.UUID) -> User | None:
        result = await self.session.execute(select(User).where(User.id == user_id))
        return result.scalar_one_or_none()

    async def get_by_referral_code(self, code: str) -> User | None:
        result = await self.session.execute(select(User).where(User.referral_code == code))
        return result.scalar_one_or_none()

    async def get_or_create(
        self, telegram_id: int, *, username: str | None = None, first_name: str | None = None
    ) -> tuple[User, bool]:
        user = await self.get_by_telegram_id(telegram_id)
        if user:
            return user, False
        for _ in range(5):  # referral code collision retry
            user = User(
                telegram_id=telegram_id,
                username=username,
                first_name=first_name,
                referral_code=new_referral_code(),
            )
            self.session.add(user)
            try:
                await self.session.flush()
                return user, True
            except Exception:
                await self.session.rollback()
        raise RuntimeError("could not allocate referral code")

    async def update_profile_fields(
        self, user_id: uuid.UUID, **fields: object
    ) -> None:
        if fields:
            await self.session.execute(update(User).where(User.id == user_id).values(**fields))

    async def set_language(self, user_id: uuid.UUID, language: str) -> None:
        await self.update_profile_fields(user_id, language=language)

    async def set_status(self, user_id: uuid.UUID, status: UserStatus) -> None:
        await self.update_profile_fields(user_id, status=status.value)

    async def set_onboarding_stage(self, user_id: uuid.UUID, stage: OnboardingStage) -> None:
        from app.models.models import utcnow

        values: dict = {"onboarding_stage": stage.value}
        if stage == OnboardingStage.done:
            values["onboarding_completed_at"] = utcnow()
        await self.update_profile_fields(user_id, **values)

    async def touch_activity(self, user_id: uuid.UUID) -> None:
        from app.models.models import utcnow

        await self.update_profile_fields(user_id, last_activity_at=utcnow())

    async def sync_admin_flags(self, admin_telegram_ids: set[int]) -> int:
        """Set is_admin from config ADMIN_TELEGRAM_IDS (spec §136 — by stable Telegram id)."""
        if admin_telegram_ids:
            await self.session.execute(
                update(User).where(User.telegram_id.in_(admin_telegram_ids)).values(is_admin=True)
            )
        result = await self.session.execute(select(func_count_admins()))
        return int(result.scalar_one())


def func_count_admins():
    from sqlalchemy import func

    from app.models.models import User as U

    return func.count().select_from(U).where(U.is_admin.is_(True))


async def get_style_profile(session: AsyncSession, user_id: uuid.UUID) -> UserStyleProfile | None:
    result = await session.execute(
        select(UserStyleProfile).where(UserStyleProfile.user_id == user_id)
    )
    return result.scalar_one_or_none()


async def get_or_create_visual_profile(session: AsyncSession, user_id: uuid.UUID) -> UserProfile:
    result = await session.execute(select(UserProfile).where(UserProfile.user_id == user_id))
    profile = result.scalar_one_or_none()
    if profile is None:
        profile = UserProfile(user_id=user_id)
        session.add(profile)
        await session.flush()
    return profile
