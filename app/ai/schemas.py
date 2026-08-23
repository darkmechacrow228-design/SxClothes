"""AI provider interfaces + structured output schemas (spec §53, §57).

No domain service imports a vendor SDK — only these interfaces and the router.
Structured outputs are pydantic models; every AI response is schema-validated
by the router before use, and item ids are re-validated against the candidate
set by the recommendation engine (spec §58).
"""

from __future__ import annotations

from typing import Literal, Protocol

from pydantic import BaseModel, Field, field_validator


class WardrobeAttributes(BaseModel):
    """Vision analysis result for a wardrobe item (spec §12). Unknowns stay None."""

    category: Literal["tops", "bottoms", "outerwear", "shoes", "accessories", "seasonal"] | None = None
    subcategory: str | None = None
    name: str | None = None
    primary_color: str | None = None
    secondary_colors: list[str] = Field(default_factory=list)
    material: str | None = None
    pattern: str | None = None
    texture: str | None = None
    style: str | None = None
    formality_score: float = Field(default=0.3, ge=0.0, le=1.0)
    season: list[str] = Field(default_factory=list)
    min_temperature: float | None = Field(default=None, ge=-60, le=60)
    max_temperature: float | None = Field(default=None, ge=-60, le=60)
    rain_suitability: float = Field(default=0.5, ge=0.0, le=1.0)
    snow_suitability: float = Field(default=0.5, ge=0.0, le=1.0)
    wind_suitability: float = Field(default=0.5, ge=0.0, le=1.0)
    brand: str | None = None
    price: float | None = Field(default=None, ge=0)
    ai_confidence: float = Field(default=0.3, ge=0.0, le=1.0)

    @field_validator("category", mode="before")
    @classmethod
    def _norm_category(cls, value: str | None) -> str | None:
        if isinstance(value, str):
            value = value.strip().lower()
            aliases = {
                "top": "tops", "shirt": "tops", "tshirt": "tops", "t-shirt": "tops",
                "bottom": "bottoms", "pants": "bottoms", "trousers": "bottoms", "jeans": "bottoms",
                "coat": "outerwear", "jacket": "outerwear", "outer": "outerwear",
                "shoe": "shoes", "footwear": "shoes", "sneaker": "shoes",
                "accessory": "accessories", "hat": "accessories", "bag": "accessories",
                "scarf": "seasonal", "glove": "seasonal", "gloves": "seasonal",
            }
            return aliases.get(value, value)
        return value


class ParsedContext(BaseModel):
    """Structured outing context extracted from free text (spec §27)."""

    occasion: str | None = None
    location_text: str | None = None
    day: Literal["today", "tomorrow"] | None = None
    start_hour: int | None = Field(default=None, ge=0, le=23)
    duration_hours: float | None = Field(default=None, gt=0, le=24)
    formality_hint: float | None = Field(default=None, ge=0.0, le=1.0)
    warmer: bool = False
    cooler: bool = False
    more_casual: bool = False
    more_formal: bool = False
    exclude_categories: list[str] = Field(default_factory=list)
    pin_item_query: str | None = None
    footwear_query: str | None = None
    confidence: float = Field(default=0.5, ge=0.0, le=1.0)


class StylistOutfit(BaseModel):
    item_ids: list[str] = Field(min_length=2)
    style_label: str | None = None
    confidence: float = Field(default=0.5, ge=0.0, le=1.0)
    reason: str | None = None


class StylistRanking(BaseModel):
    outfits: list[StylistOutfit] = Field(default_factory=list, max_length=3)


class TextGenerationProvider(Protocol):
    name: str

    async def complete_json(
        self, *, system: str, user: str, model: str, max_tokens: int = 1024
    ) -> dict: ...


class VisionProvider(Protocol):
    name: str

    async def analyze_item(
        self, *, image_bytes: bytes | None, caption: str | None, model: str
    ) -> WardrobeAttributes: ...


class ImageGenerationProvider(Protocol):
    name: str

    async def generate_outfit_visual(
        self, *, prompt: str, model: str
    ) -> bytes | None: ...
