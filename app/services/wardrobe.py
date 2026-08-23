"""Wardrobe service: add/edit/delete items, AI classification, limits (spec §11–§19)."""

from __future__ import annotations

import uuid

from sqlalchemy.ext.asyncio import AsyncSession

from app.ai.router import AIRouter
from app.ai.schemas import WardrobeAttributes
from app.config import Settings
from app.models.models import MediaAsset, WardrobeItem
from app.repositories.platform import AnalyticsRepository, AIUsageRepository
from app.repositories.wardrobe import (
    BrandRepository, MediaRepository, WardrobeRepository,
)
from app.services.entitlements import EntitlementService
from app.services.media import MediaStorage


class WardrobeLimitError(RuntimeError):
    pass


class WardrobeService:
    def __init__(self, session: AsyncSession, settings: Settings, ai: AIRouter, storage: MediaStorage) -> None:
        self.session = session
        self.settings = settings
        self.ai = ai
        self.storage = storage
        self.items = WardrobeRepository(session)
        self.brands = BrandRepository(session)
        self.media = MediaRepository(session)
        self.entitlements = EntitlementService(session, settings)
        self.analytics = AnalyticsRepository(session)
        self.ai_usage = AIUsageRepository(session)

    async def analyze(
        self, user_id: uuid.UUID, image_bytes: bytes | None, caption: str | None
    ) -> WardrobeAttributes:
        return await self.ai.analyze_item(
            user_id=user_id, image_bytes=image_bytes, caption=caption, usage_repo=self.ai_usage
        )

    async def add_item(
        self,
        user_id: uuid.UUID,
        attributes: WardrobeAttributes,
        *,
        image_bytes_list: list[bytes] | None = None,
        user_confirmed: bool = False,
    ) -> WardrobeItem:
        count = await self.items.count(user_id)
        allowed, _at_limit = await self.entitlements.can_add_item(user_id, count)
        if not allowed:
            raise WardrobeLimitError("free limit reached")
        brand_id = None
        if attributes.brand:
            brand = await self.brands.get_or_create(user_id, attributes.brand)
            brand_id = brand.id
        item = WardrobeItem(
            user_id=user_id,
            category=attributes.category or "tops",
            subcategory=attributes.subcategory,
            brand_id=brand_id,
            name=(attributes.name or "Wardrobe item")[:120],
            primary_color=attributes.primary_color,
            secondary_colors=attributes.secondary_colors,
            material=attributes.material,
            pattern=attributes.pattern,
            texture=attributes.texture,
            style=attributes.style,
            formality_score=attributes.formality_score,
            season=attributes.season,
            min_temperature=attributes.min_temperature,
            max_temperature=attributes.max_temperature,
            rain_suitability=attributes.rain_suitability,
            snow_suitability=attributes.snow_suitability,
            wind_suitability=attributes.wind_suitability,
            price=attributes.price,
            ai_confidence=attributes.ai_confidence,
            source="ai" if image_bytes_list else "manual",
            user_confirmed=user_confirmed,
        )
        item = await self.items.add(item)
        for data in image_bytes_list or []:
            key, thumb_key, ctype, size, w, h = self.storage.store(str(user_id), str(item.id), data)
            await self.media.add(MediaAsset(
                user_id=user_id, item_id=item.id, storage_key=key, thumb_key=thumb_key,
                content_type=ctype, size_bytes=size, width=w, height=h,
            ))
            await self.entitlements.consume_upload(user_id)
        await self.analytics.track(user_id, "wardrobe_item_added", {"category": item.category})
        return item

    async def edit_item(self, user_id: uuid.UUID, item_id: uuid.UUID, **fields) -> WardrobeItem | None:
        """Manual corrections are authoritative (spec §18)."""
        item = await self.items.update_fields(user_id, item_id, **fields)
        if item is not None:
            item.user_confirmed = True
            await self.analytics.track(user_id, "wardrobe_item_corrected")
        return item

    async def delete_item(self, user_id: uuid.UUID, item_id: uuid.UUID) -> bool:
        assets = await self.media.for_item(user_id, item_id)
        ok = await self.items.delete(user_id, item_id)
        if ok:
            for asset in assets:
                self.storage.delete(asset.storage_key)
            await self.analytics.track(user_id, "wardrobe_item_deleted")
        return ok

    async def set_unavailable(self, user_id: uuid.UUID, item_id: uuid.UUID, value: bool) -> WardrobeItem | None:
        return await self.items.update_fields(
            user_id, item_id, temporarily_unavailable=value
        )

    async def set_favorite(self, user_id: uuid.UUID, item_id: uuid.UUID, value: bool) -> WardrobeItem | None:
        item = await self.items.update_fields(user_id, item_id, favorite=value)
        if item and value:
            await self.analytics.track(user_id, "wardrobe_item_favorited")
        return item

    async def attach_photo(self, user_id: uuid.UUID, item_id: uuid.UUID, data: bytes) -> MediaAsset | None:
        if await self.items.get(user_id, item_id) is None:
            return None
        key, thumb_key, ctype, size, w, h = self.storage.store(str(user_id), str(item_id), data)
        asset = await self.media.add(MediaAsset(
            user_id=user_id, item_id=item_id, storage_key=key, thumb_key=thumb_key,
            content_type=ctype, size_bytes=size, width=w, height=h,
        ))
        await self.entitlements.consume_upload(user_id)
        return asset

    async def delete_account_data(self, user_id: uuid.UUID) -> int:
        """Full wipe of wardrobe + media files (spec §89)."""
        deleted_files = self.storage.delete_all_for_user(str(user_id))
        await self.items.delete_all_for_user(user_id)
        return deleted_files
