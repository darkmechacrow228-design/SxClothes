"""Inline keyboards (spec §7, §159)."""

from __future__ import annotations

from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup
from app.i18n import t


def kb(buttons: list[list[tuple[str, str]]]) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text=text, callback_data=data) for text, data in row]
            for row in buttons
        ]
    )


def main_menu(locale: str, plan: str = "free", trial_days: int | None = None) -> InlineKeyboardMarkup:
    badge = ""
    if plan == "trial" and trial_days is not None:
        badge = "\n" + t("menu.trial_badge", locale, days=trial_days)
    elif plan in ("trial", "pro"):
        badge = "\n" + t("menu.pro_badge", locale)
    _ = badge  # callers compose the text; keyboard stays clean
    return kb([
        [(t("menu.wardrobe", locale), "menu:wardrobe"), (t("menu.outfit", locale), "outf:start")],
        [(t("menu.weather", locale), "menu:weather"), (t("menu.settings", locale), "menu:settings")],
        [(t("menu.premium", locale), "menu:premium"), (t("menu.favorites", locale), "menu:fav_outfits")],
    ])


def language_select() -> InlineKeyboardMarkup:
    return kb([ [("English 🇬🇧", "ob:lang:en"), ("Русский 🇷🇺", "ob:lang:ru")] ])


def skip_cancel(locale: str) -> InlineKeyboardMarkup:
    return kb([[(t("common.skip", locale), "ob:skip"), (t("common.cancel", locale), "cancel")]])


def quiz_options(locale: str, options: list[tuple[str, str]]) -> InlineKeyboardMarkup:
    rows = [[(label, f"ob:quiz:{value}")] for label, value in options[:8]]
    rows.append([(t("common.cancel", locale), "cancel")])
    return kb(rows)


def wardrobe_root(locale: str, has_items: bool = True) -> InlineKeyboardMarkup:
    rows = [
        [(t("wardrobe.add_item", locale), "wd:add")],
    ]
    if has_items:
        rows.append([
            (t("wardrobe.cat_tops", locale), "wd:cat:tops"),
            (t("wardrobe.cat_bottoms", locale), "wd:cat:bottoms"),
        ])
        rows.append([
            (t("wardrobe.cat_outerwear", locale), "wd:cat:outerwear"),
            (t("wardrobe.cat_shoes", locale), "wd:cat:shoes"),
        ])
        rows.append([
            (t("wardrobe.cat_accessories", locale), "wd:cat:accessories"),
            (t("wardrobe.cat_seasonal", locale), "wd:cat:seasonal"),
        ])
        rows.append([(t("wardrobe.favorites_title", locale), "wd:favorites")])
        rows.append([(t("wardrobe.edit", locale) + " 🔍", "wd:search")])
    rows.append([(t("common.menu", locale), "menu:main")])
    return kb(rows)


def wardrobe_add(locale: str) -> InlineKeyboardMarkup:
    return kb([
        [("📝 " + t("wardrobe.add_text_prompt", locale).split(".")[0], "wd:add_text"),
         ("🖼 " + t("wardrobe.add_photo_prompt", locale).split(".")[0], "wd:add_photo")],
        [(t("common.back", locale), "menu:wardrobe"), (t("common.cancel", locale), "cancel")],
    ])


def item_view(locale: str, item_id: str, *, favorite: bool, unavailable: bool) -> InlineKeyboardMarkup:
    rows: list[list[tuple[str, str]]] = []
    fav_label = t("wardrobe.unfavorite", locale) if favorite else t("wardrobe.favorite", locale)
    rows.append([(fav_label, f"wd:fav:{item_id}")])
    if unavailable:
        rows.append([(t("wardrobe.restore", locale), f"wd:unavail:{item_id}")])
    else:
        rows.append([(t("wardrobe.unavailable", locale), f"wd:unavail:{item_id}")])
    rows.append([(t("wardrobe.edit", locale), f"wd:edit:{item_id}")])
    rows.append([(t("wardrobe.delete", locale), f"wd:del:{item_id}")])
    rows.append([(t("common.back", locale), "menu:wardrobe"), (t("common.menu", locale), "menu:main")])
    return kb(rows)


def item_delete_confirm(locale: str, item_id: str) -> InlineKeyboardMarkup:
    return kb([
        [(t("wardrobe.delete", locale), f"wd:delok:{item_id}"), (t("common.cancel", locale), "cancel")],
    ])


def item_list_pager(locale: str, page: int, total_pages: int, cat: str) -> InlineKeyboardMarkup:
    rows: list[list[tuple[str, str]]] = []
    if total_pages > 1:
        nav = []
        if page > 0:
            nav.append(("◀️", f"wd:page:{cat}:{page - 1}"))
        nav.append((f"{page + 1}/{total_pages}", "wd:noop"))
        if page < total_pages - 1:
            nav.append(("▶️", f"wd:page:{cat}:{page + 1}"))
        rows.append(nav)
    rows.append([(t("common.back", locale), "menu:wardrobe")])
    return kb(rows)


def confirm_analysis(locale: str, item_id: str) -> InlineKeyboardMarkup:
    return kb([
        [(t("wardrobe.confirm", locale), "wd:confirm_item"), (t("wardrobe.edit", locale), f"wd:edit:{item_id}")],
        [(t("wardrobe.delete", locale), f"wd:del:{item_id}")],
    ])


def outfit_start(locale: str) -> InlineKeyboardMarkup:
    return kb([
        [(t("outfit.today", locale), "outf:today")],
        [(t("outfit.tomorrow", locale), "outf:tomorrow")],
        [(t("outfit.custom", locale), "outf:custom")],
        [(t("common.menu", locale), "menu:main")],
    ])


def outfit_actions(locale: str, outfit_id: str) -> InlineKeyboardMarkup:
    return kb([
        [(t("outfit.feedback_like", locale), f"of:like:{outfit_id}"),
         (t("outfit.feedback_dislike", locale), f"of:dislike:{outfit_id}"),
         (t("outfit.feedback_save", locale), f"of:save:{outfit_id}")],
        [(t("outfit.feedback_change", locale), f"of:change:{outfit_id}")],
        [(t("outfit.regenerate", locale), "outf:start")],
        [(t("common.menu", locale), "menu:main")],
    ])


def weather(locale: str) -> InlineKeyboardMarkup:
    return kb([
        [(t("weather.set_location", locale), "wthr:setloc")],
        [(t("common.menu", locale), "menu:main")],
    ])


def premium(locale: str, stars: int, show_trial: bool = True) -> InlineKeyboardMarkup:
    rows: list[tuple[str, str]] = []
    if show_trial:
        rows.append((t("premium.start_trial", locale), "prem:trial"))
    rows.append((t("premium.subscribe", locale, stars=stars), "prem:buy"))
    rows.append((t("premium.promo_have", locale), "prem:promo"))
    return kb([list(rows), [(t("common.back", locale), "menu:main")]])


def settings(locale: str) -> InlineKeyboardMarkup:
    return kb([
        [(t("settings.language", locale), "set:lang"), (t("settings.location", locale), "wthr:setloc")],
        [(t("settings.profile", locale), "set:profile"), (t("settings.memory", locale), "set:memory")],
        [(t("settings.subscription", locale), "set:sub")],
        [(t("settings.reset_style", locale), "set:reset_style")],
        [(t("settings.delete_account", locale), "set:delacc")],
        [(t("common.menu", locale), "menu:main")],
    ])


def subscription(locale: str, can_cancel: bool) -> InlineKeyboardMarkup:
    rows: list[list[tuple[str, str]]] = []
    if can_cancel:
        rows.append([(t("settings.cancel_sub", locale), "set:cancel_sub")])
    rows.append([(t("common.back", locale), "menu:settings")])
    return kb(rows)


def delete_account_confirm(locale: str) -> InlineKeyboardMarkup:
    return kb([
        [(t("settings.delete_yes", locale), "set:delacc_yes"), (t("common.cancel", locale), "cancel")],
    ])


def memory_view(locale: str) -> InlineKeyboardMarkup:
    return kb([
        [(t("settings.reset_style", locale), "set:reset_style")],
        [(t("common.back", locale), "menu:settings")],
    ])


def cancel_kb(locale: str) -> InlineKeyboardMarkup:
    return kb([[(t("common.cancel", locale), "cancel")]])


def admin_panel(locale: str) -> InlineKeyboardMarkup:
    return kb([
        [(t("admin.user_lookup", locale), "adm:user"), (t("admin.grant", locale), "adm:grant")],
        [(t("admin.promo_create", locale), "adm:promo"), (t("admin.broadcast", locale), "adm:broadcast")],
        [(t("admin.block", locale), "adm:block"), (t("admin.unblock", locale), "adm:unblock")],
        [(t("admin.audit", locale), "adm:audit")],
    ])


def back_to_admin(locale: str) -> InlineKeyboardMarkup:
    return kb([[(t("common.back", locale), "adm:panel")]])
