"""Application context / service facade.

One instance per process; handlers receive it via middleware (``ctx``) so
tests can construct it with mock providers without a running bot.
"""

from __future__ import annotations

from dataclasses import dataclass

from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession

from app.ai.router import AIRouter
from app.config import Settings
from app.services.admin import AdminService
from app.services.entitlements import EntitlementService
from app.services.media import MediaStorage
from app.services.personalization import PersonalizationService
from app.services.promos import PromoService
from app.services.recommendation import RecommendationEngine
from app.services.referrals import ReferralService
from app.services.subscriptions import SubscriptionService
from app.services.users import UserService
from app.services.wardrobe import WardrobeService
from app.weather.service import WeatherService


@dataclass
class Services:
    """Per-update service bundle bound to one session (unit of work)."""

    session: AsyncSession
    settings: Settings
    ai: AIRouter
    storage: MediaStorage

    @property
    def users(self) -> UserService:
        return UserService(self.session, self.settings, self.storage)

    @property
    def wardrobe(self) -> WardrobeService:
        return WardrobeService(self.session, self.settings, self.ai, self.storage)

    @property
    def weather(self) -> WeatherService:
        return WeatherService(self.session, self.settings)

    @property
    def engine(self) -> RecommendationEngine:
        return RecommendationEngine(self.session, self.settings, self.ai)

    @property
    def entitlements(self) -> EntitlementService:
        return EntitlementService(self.session, self.settings)

    @property
    def subs(self) -> SubscriptionService:
        return SubscriptionService(self.session, self.settings)

    @property
    def promos(self) -> PromoService:
        return PromoService(self.session, self.settings)

    @property
    def referrals(self) -> ReferralService:
        return ReferralService(self.session, self.settings)

    @property
    def personalization(self) -> PersonalizationService:
        return PersonalizationService(self.session)

    @property
    def admin(self) -> AdminService:
        return AdminService(self.session, self.settings)


class AppContext:
    def __init__(self, engine_db: AsyncEngine, settings: Settings) -> None:
        from app.db import session_factory

        self.db = engine_db
        self.sessions = session_factory(engine_db)
        self.settings = settings
        self.ai = AIRouter(settings)
        self.storage = MediaStorage(settings)

    def services(self, session: AsyncSession) -> Services:
        return Services(session=session, settings=self.settings, ai=self.ai, storage=self.storage)
