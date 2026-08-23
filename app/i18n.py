"""Lightweight i18n helper (spec §4).

Locales are plain Python modules (``app/locales/en.py``, ``app/locales/ru.py``)
with nested dicts; keys are flattened to dotted paths. ``t()`` resolves a key
in the user's language with English fallback and formats with **kwargs.
"""

from __future__ import annotations

from app.locales import en, ru

SUPPORTED_LANGUAGES = ("en", "ru")
DEFAULT_LANGUAGE = "en"

_CATALOGS: dict[str, dict] = {"en": en.MESSAGES, "ru": ru.MESSAGES}


def _flatten(prefix: str, data: dict) -> dict[str, str]:
    out: dict[str, str] = {}
    for key, value in data.items():
        full = f"{prefix}.{key}" if prefix else key
        if isinstance(value, dict):
            out.update(_flatten(full, value))
        else:
            out[full] = value
    return out


_FLAT: dict[str, dict[str, str]] = {
    code: _flatten("", catalog) for code, catalog in _CATALOGS.items()
}


def normalize_language(code: str | None) -> str:
    if not code:
        return DEFAULT_LANGUAGE
    base = code.lower().split("-")[0]
    return base if base in SUPPORTED_LANGUAGES else DEFAULT_LANGUAGE


def t(key: str, locale: str = DEFAULT_LANGUAGE, **kwargs) -> str:
    lang = normalize_language(locale)
    text = _FLAT.get(lang, {}).get(key) or _FLAT[DEFAULT_LANGUAGE].get(key)
    if text is None:
        # Missing key is a programming error; surface it visibly, never crash the bot.
        return f"⚠️ [missing:{key}]"
    if kwargs:
        try:
            return text.format(**kwargs)
        except (KeyError, IndexError, ValueError):
            return text
    return text


def all_keys(locale: str) -> set[str]:
    return set(_FLAT[normalize_language(locale)])
