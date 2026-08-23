"""User lifecycle: onboarding state machine, account deletion, referral start (spec §6)."""

from __future__ import annotations

import uuid

from sqlalchemy.ext.asyncio import AsyncSession

from app.config import Settings
from app.models.models import OnboardingStage, User, UserStatus
from app.repositories.platform import AnalyticsRepository, NotificationRepository
from app.repositories.recommendations import OutfitRepository
from app.repositories.users import (
    UserRepository, get_or_create_visual_profile, get_style_profile,
)
from app.services.media import MediaStorage
from app.services.referrals import ReferralService


class UserService:
    def __init__(self, session: AsyncSession, settings: Settings, storage: MediaStorage) -> None:
        self.session = session
        self.settings = settings
        self.storage = storage
        self.users = UserRepository(session)
        self.analytics = AnalyticsRepository(session)
        self.notifications = NotificationRepository(session)

    async def start(
        self, telegram_id: int, *, username: str | None, first_name: str | None, referral_code: str | None
    ) -> tuple[User, bool]:
        user, created = await self.users.get_or_create(
            telegram_id, username=username, first_name=first_name
        )
        if created:
            await self.analytics.track(user.id, "start")
            await self.users.set_onboarding_stage(user.id, OnboardingStage.language)
            if referral_code:
                referral_service = ReferralService(self.session, self.settings)
                await referral_service.record_referral(user, referral_code)
        if self.settings.admin_ids and telegram_id in self.settings.admin_ids:
            user.is_admin = True
            await self.session.flush()
        return user, created

    async def set_language(self, user_id: uuid.UUID, language: str) -> None:
        await self.users.set_language(user_id, language)

    async def complete_onboarding(self, user_id: uuid.UUID) -> None:
        await self.users.set_onboarding_stage(user_id, OnboardingStage.done)
        await self.analytics.track(user_id, "onboarding_completed")

    async def save_quiz_answers(self, user_id: uuid.UUID, answers: dict, presentation: str | None) -> None:
        from app.models.models import UserStyleProfile, utcnow

        profile = await get_style_profile(self.session, user_id)
        if profile is None:
            profile = UserStyleProfile(user_id=user_id)
            self.session.add(profile)
        records = [
            {"question": q, "answer": a, "source": "onboarding", "confidence": 1.0,
             "answered_at": utcnow().isoformat()}
            for q, a in answers.items()
        ]
        profile.answers = records  # replace full set on completion
        profile.presentation = presentation
        await self.session.flush()

    async def save_visual_profile(
        self, user_id: uuid.UUID, *, height_cm: int | None, build: str | None, presentation: str | None
    ) -> None:
        profile = await get_or_create_visual_profile(self.session, user_id)
        profile.height_cm = height_cm
        profile.build = build
        profile.presentation = presentation
        await self.session.flush()

    async def set_location(self, user_id: uuid.UUID, name: str, lat: float, lon: float) -> None:
        user = await self.users.get_by_id(user_id)
        if user:
            user.location = {"name": name, "lat": lat, "lon": lon}
            await self.session.flush()

    async def get_location(self, user_id: uuid.UUID) -> dict | None:
        user = await self.users.get_by_id(user_id)
        return user.location if user else None

    async def delete_account(self, user_id: uuid.UUID) -> None:
        """GDPR-style deletion (spec §89). Wardrobe+media+outfits+preferences gone;
        payments de-linked but retained for accounting; user row anonymized."""
        from app.repositories.recommendations import PreferenceRepository
        from app.repositories.wardrobe import WardrobeRepository

        WardrobeRepository(self.session).delete_all_for_user(user_id)
        OutfitRepository(self.session).delete_all_for_user(user_id)
        PreferenceRepository(self.session).delete_for_user(user_id)
        self.storage.delete_all_for_user(str(user_id))
        await self.users.set_status(user_id, UserStatus.deleted)
        user = await self.users.get_by_id(user_id)
        if user:
            user.username = None
            user.first_name = None
            user.location = None
            user.telegram_id = -abs(int(user.telegram_id))  # anonymize, keep uniqueness
        await self.session.flush()
