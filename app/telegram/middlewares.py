"""Bot middlewares: DB session per update, user resolve, throttling, i18n (spec §86–§87)."""

from __future__ import annotations

import time
import uuid
from collections import defaultdict
from typing import Any, Awaitable, Callable

from aiogram import BaseMiddleware
from aiogram.types import CallbackQuery, Message, TelegramObject

from app.container import AppContext, Services
from app.i18n import normalize_language
from app.logging_setup import correlation_id, get_logger
from app.models.models import OnboardingStage, User, UserStatus

logger = get_logger(__name__)


class DbSessionMiddleware(BaseMiddleware):
    def __init__(self, ctx: AppContext) -> None:
        self.ctx = ctx

    async def __call__(
        self,
        handler: Callable[[TelegramObject, dict[str, Any]], Awaitable[Any]],
        event: TelegramObject,
        data: dict[str, Any],
    ) -> Any:
        async with self.ctx.sessions() as session:
            data["session"] = session
            data["services"] = self.ctx.services(session)
            data["ctx"] = self.ctx
            try:
                result = await handler(event, data)
                await session.commit()
                return result
            except Exception:
                await session.rollback()
                raise


class UserMiddleware(BaseMiddleware):
    """Resolves the user; blocks deleted/banned accounts (spec §163)."""

    async def __call__(
        self,
        handler: Callable[[TelegramObject, dict[str, Any]], Awaitable[Any]],
        event: TelegramObject,
        data: dict[str, Any],
    ) -> Any:
        tg_user = data.get("event_from_user")
        services: Services | None = data.get("services")
        if tg_user is None or services is None:
            return await handler(event, data)
        from app.repositories.users import UserRepository

        user = await UserRepository(services.session).get_by_telegram_id(tg_user.id)
        if user is not None and user.status == UserStatus.deleted.value:
            return None  # ignore deleted accounts entirely
        if user is not None and user.status == UserStatus.blocked.value:
            if isinstance(event, Message):
                await event.answer("⛔️")
            elif isinstance(event, CallbackQuery):
                await event.answer("⛔️", show_alert=True)
            return None
        data["user"] = user
        data["locale"] = normalize_language(user.language if user else tg_user.language_code)
        if user is not None:
            await UserRepository(services.session).touch_activity(user.id)
        return await handler(event, data)


class ThrottlingMiddleware(BaseMiddleware):
    """Simple per-user token bucket (spec §87)."""

    def __init__(self, rate: int, per_seconds: int = 60) -> None:
        self.rate = rate
        self.window = per_seconds
        self.hits: dict[int, list[float]] = defaultdict(list)

    def _allow(self, user_id: int) -> bool:
        now = time.monotonic()
        bucket = self.hits[user_id]
        while bucket and now - bucket[0] > self.window:
            bucket.pop(0)
        if len(bucket) >= self.rate:
            return False
        bucket.append(now)
        return True

    async def __call__(
        self,
        handler: Callable[[TelegramObject, dict[str, Any]], Awaitable[Any]],
        event: TelegramObject,
        data: dict[str, Any],
    ) -> Any:
        tg_user = data.get("event_from_user")
        if tg_user is not None and not self._allow(tg_user.id):
            locale = data.get("locale", "en")
            if isinstance(event, Message):
                await event.answer("🐢")
            elif isinstance(event, CallbackQuery):
                await event.answer("🐢")
            return None
        return await handler(event, data)


def set_correlation(update_id: int | str) -> None:
    correlation_id.set(f"u{update_id}-{uuid.uuid4().hex[:6]}")


def onboarding_incomplete(user: User | None) -> bool:
    return user is None or user.onboarding_stage != OnboardingStage.done.value
