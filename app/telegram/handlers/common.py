"""Shared helpers for all handlers."""

from __future__ import annotations

from aiogram.types import Message

from app.i18n import t
from app.services import Services


def user_display_name(user_id: int, first_name: str | None = None) -> str:
    return first_name or f"User#{user_id}"


def plan_badge_text(locale: str, plan: str, trial_days: int | None = None) -> str:
    if plan == "trial" and trial_days is not None:
        return "\n" + t("menu.trial_badge", locale, days=trial_days)
    if plan in ("trial", "pro"):
        return "\n" + t("menu.pro_badge", locale)
    return ""


def safe_reply(message: Message, text: str, **kwargs) -> None:
    """Reply that never crashes on user-block / deleted-chat errors."""
    try:
        return message.answer(text, **kwargs)
    except Exception:
        pass


async def get_plan_badge(svc: Services, user_id, locale: str) -> tuple[str, int | None]:
    plan = await svc.entitlements.plan_label(user_id)
    trial = await svc.entitlements.trial_days_left(user_id) if plan == "trial" else None
    return plan, trial
