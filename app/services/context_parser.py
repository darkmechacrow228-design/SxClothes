"""Deterministic natural-language context parser (spec §27, §8).

RU+EN keyword extraction for occasion/day/time/formality/modifiers.
The AI router can refine on top when configured; this parser is primary and
always runs first (cost control, spec §52).
"""

from __future__ import annotations

import re

from app.ai.schemas import ParsedContext

OCCASIONS = {
    "date": r"\b(date|свидан|романт)\b",
    "restaurant": r"\b(restaurant|ресторан|dinner|ужин|кафе)\b",
    "office": r"\b(office|работ|офис|job|meeting|встреча|переговор)\b",
    "business": r"\b(business|бизнес|делов)\b",
    "party": r"\b(party|вечеринк|клуб|club|birthday|день рожд)\b",
    "walk": r"\b(walk|прогул|парк|park|гулять)\b",
    "sport": r"\b(gym|спорт|трениров|run|пробеж|бег)\b",
    "travel": r"\b(travel|поездк|trip|аэропорт|airport|flight|полёт|перелёт)\b",
    "home": r"\b(home|дом|дома)\b",
    "wedding": r"\b(wedding|свадьб)\b",
    "funeral": r"\b(funeral|похорон)\b",
    "interview": r"\b(interview|собеседован)\b",
    "university": r"\b(university|универ|учеб|school|школ|college|лекци)\b",
}

# occasion → target formality band (min, max)
FORMALITY_BANDS = {
    "wedding": (0.6, 1.0),
    "funeral": (0.5, 1.0),
    "interview": (0.6, 1.0),
    "business": (0.6, 1.0),
    "office": (0.4, 0.9),
    "date": (0.35, 0.8),
    "restaurant": (0.35, 0.8),
    "party": (0.2, 0.7),
    "university": (0.2, 0.6),
    "walk": (0.05, 0.5),
    "travel": (0.05, 0.5),
    "home": (0.0, 0.3),
    "sport": (0.0, 0.25),
}

TIME_RE = re.compile(r"\b(?:в|at|@)?\s?(\d{1,2})(?::(\d{2}))?\b")
DAY_WORDS = {
    "tomorrow": "tomorrow", "завтра": "tomorrow",
    "today": "today", "сегодня": "today",
}
WARMER = r"(потеплее|warm(er)?|не холодно|не мёрзн|не мерзн)"
COOLER = r"(полегче|похолод|cool(er)?|не жарко|не жарк|легче)"
MORE_CASUAL = r"(кэжуал|casual|спорт|неформал|попроще|relax)"
MORE_FORMAL = r"(формал|formal|элегант|elegan|строже|нарядн|делов)"
NO_JACKET = r"(без (куртк|пальто)|no (jacket|coat)|без верхн|no outerwear)"


def parse_context(text: str) -> ParsedContext:
    lowered = text.lower()
    occasion = None
    for occ, pattern in OCCASIONS.items():
        if re.search(pattern, lowered):
            occasion = occ
            break

    day = None
    for word, value in DAY_WORDS.items():
        if re.search(rf"\b{word}\b", lowered):
            day = value
            break

    start_hour = None
    time_match = TIME_RE.search(lowered)
    if time_match:
        hour = int(time_match.group(1))
        if 0 <= hour <= 23:
            start_hour = hour

    duration = None
    dur_match = re.search(r"(\d+(?:[.,]\d+)?)\s*(ч|hour)", lowered)
    if dur_match:
        duration = float(dur_match.group(1).replace(",", "."))

    formality_hint = None
    band = FORMALITY_BANDS.get(occasion or "")
    if band:
        formality_hint = (band[0] + band[1]) / 2

    exclude: list[str] = []
    if re.search(NO_JACKET, lowered):
        exclude.append("outerwear")

    # "I want to wear my blue shirt" → pin query (spec §8)
    pin = None
    pin_match = re.search(
        r"(?:хочу надеть|наден(?:у|у)|wear|одену)\s+(?:мое|my|сво[йё])?\s*(.+?)(?:\.|$|,)", lowered
    )
    if pin_match:
        pin = pin_match.group(1).strip()

    footwear = None
    shoe_match = re.search(r"(кроссовк|sneaker|ботинк|boot|туфл|loafer|лофер|сандали|sandal)", lowered)
    if shoe_match:
        footwear = shoe_match.group(1)

    return ParsedContext(
        occasion=occasion,
        day=day,
        start_hour=start_hour,
        duration_hours=duration,
        formality_hint=formality_hint,
        warmer=bool(re.search(WARMER, lowered)),
        cooler=bool(re.search(COOLER, lowered)),
        more_casual=bool(re.search(MORE_CASUAL, lowered)),
        more_formal=bool(re.search(MORE_FORMAL, lowered)),
        exclude_categories=exclude,
        pin_item_query=pin,
        footwear_query=footwear,
        confidence=0.6 if occasion else 0.3,
    )


def occasion_formality_band(occasion: str | None) -> tuple[float, float] | None:
    return FORMALITY_BANDS.get(occasion or "")
