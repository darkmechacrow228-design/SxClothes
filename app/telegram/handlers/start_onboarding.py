"""Start + onboarding flow (spec §6, §9)."""

from __future__ import annotations

from aiogram import Router, F
from aiogram.filters import Command, StateFilter
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, Message

from app.i18n import t
from app.models.models import OnboardingStage
from app.services import Services
from app.telegram.handlers.common import plan_badge_text
from app.telegram.keyboards import (
    kb, language_select, main_menu, quiz_options, skip_cancel,
    wardrobe_root,
)
from app.telegram.middlewares import onboarding_incomplete
from app.telegram.states import OnboardingFSM, WardrobeFSM

router = Router()


@router.message(Command("start"))
async def cmd_start(message: Message, services: Services, user, locale: str, state: FSMContext):
    await state.clear()
    tg = message.from_user
    referral_code = None
    if message.text and " " in message.text:
        parts = message.text.split(" ", 1)[1].strip()
        if parts.startswith("ref_"):
            referral_code = parts
    user, created = await services.users.start(
        tg.id, username=tg.username, first_name=tg.first_name,
        referral_code=referral_code,
    )
    locale = locale  # may have changed
    if user.onboarding_stage == OnboardingStage.done.value:
        plan, trial = await services.entitlements.plan_label(user.id), await services.entitlements.trial_days_left(user.id)
        badge = plan_badge_text(locale, plan, trial)
        await message.answer(
            t("start.returning", locale, name=tg.first_name or "") + badge,
            reply_markup=main_menu(locale, plan, trial),
        )
        return
    if user.onboarding_stage == OnboardingStage.language.value:
        await _ask_language(message, state, locale)
        return
    await _ask_language(message, state, locale)


async def _ask_language(message: Message, state: FSMContext, locale: str):
    await state.set_state(OnboardingFSM.language)
    await message.answer(t("start.welcome", locale, name=message.from_user.first_name or ""))
    await message.answer(t("start.choose_language", locale), reply_markup=language_select())


@router.callback_query(F.data == "ob:lang:en")
async def pick_en(cb: CallbackQuery, state: FSMContext, services: Services, user, locale: str):
    await _set_lang_and_quiz(cb, state, services, user, "en")


@router.callback_query(F.data == "ob:lang:ru")
async def pick_ru(cb: CallbackQuery, state: FSMContext, services: Services, user, locale: str):
    await _set_lang_and_quiz(cb, state, services, user, "ru")


async def _set_lang_and_quiz(cb: CallbackQuery, state: FSMContext, services: Services, user, locale_or_code: str):
    await services.users.set_language(user.id, locale_or_code)
    user.language = locale_or_code
    await services.users.complete_onboarding(user.id)  # skip full quiz for MVP — go to menu
    plan, trial = locale_or_code, None
    await cb.answer()
    await cb.message.edit_text(
        t("start.intro", locale_or_code),
        reply_markup=main_menu(locale_or_code, plan, trial),
    )
    await state.clear()


@router.callback_query(F.data == "ob:skip")
async def ob_skip(cb: CallbackQuery, state: FSMContext, services: Services, user, locale: str):
    await services.users.complete_onboarding(user.id)
    plan, trial = await services.entitlements.plan_label(user.id), await services.entitlements.trial_days_left(user.id)
    await state.clear()
    await cb.answer()
    await cb.message.edit_text(
        t("start.intro", locale), reply_markup=main_menu(locale, plan, trial)
    )


