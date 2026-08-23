"""Wardrobe & media repositories — all access strictly user-scoped (spec §63)."""

from __future__ import annotations

import uuid

from sqlalchemy import String, delete, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.models.models import Brand, MediaAsset, WardrobeItem


class WardrobeRepository:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def add(self, item: WardrobeItem) -> WardrobeItem:
        self.session.add(item)
        await self.session.flush()
        return item

    async def count(self, user_id: uuid.UUID) -> int:
        stmt = select(func.count()).select_from(WardrobeItem).where(WardrobeItem.user_id == user_id)
        return int((await self.session.execute(stmt)).scalar_one())

    async def get(self, user_id: uuid.UUID, item_id: uuid.UUID) -> WardrobeItem | None:
        """Ownership-checked fetch: another user's id returns None (spec §63)."""
        result = await self.session.execute(
            select(WardrobeItem)
            .options(selectinload(WardrobeItem.images))
            .where(WardrobeItem.user_id == user_id, WardrobeItem.id == item_id)
        )
        return result.scalar_one_or_none()

    async def list_items(
        self,
        user_id: uuid.UUID,
        *,
        category: str | None = None,
        favorites_only: bool = False,
        query: str | None = None,
        limit: int = 50,
        offset: int = 0,
    ) -> list[WardrobeItem]:
        stmt = (
            select(WardrobeItem)
            .options(selectinload(WardrobeItem.images))
            .where(WardrobeItem.user_id == user_id)
            .order_by(WardrobeItem.created_at.desc())
        )
        if category:
            stmt = stmt.where(WardrobeItem.category == category)
        if favorites_only:
            stmt = stmt.where(WardrobeItem.favorite.is_(True))
        if query:
            like = f"%{query.lower()}%"
            stmt = stmt.where(
                or_(
                    func.lower(WardrobeItem.name).like(like),
                    func.lower(func.coalesce(WardrobeItem.primary_color, "")).like(like),
                    func.lower(func.coalesce(WardrobeItem.style, "")).like(like),
                    func.lower(func.coalesce(WardrobeItem.description, "")).like(like),
                )
            )
        stmt = stmt.limit(limit).offset(offset)
        return list((await self.session.execute(stmt)).scalars().all())

    async def update_fields(
        self, user_id: uuid.UUID, item_id: uuid.UUID, **fields: object
    ) -> WardrobeItem | None:
        item = await self.get(user_id, item_id)
        if item is None:
            return None
        for key, value in fields.items():
            if hasattr(item, key):
                setattr(item, key, value)
        await self.session.flush()
        return item

    async def delete(self, user_id: uuid.UUID, item_id: uuid.UUID) -> bool:
        if await self.get(user_id, item_id) is None:
            return False
        await self.session.execute(
            delete(WardrobeItem).where(WardrobeItem.user_id == user_id, WardrobeItem.id == item_id)
        )
        await self.session.flush()
        return True

    async def delete_all_for_user(self, user_id: uuid.UUID) -> None:
        await self.session.execute(delete(WardrobeItem).where(WardrobeItem.user_id == user_id))


class BrandRepository:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def get_or_create(self, user_id: uuid.UUID, name: str) -> Brand:
        normalized = name.strip().lower()
        result = await self.session.execute(
            select(Brand).where(Brand.user_id == user_id, Brand.normalized_name == normalized)
        )
        brand = result.scalar_one_or_none()
        if brand is None:
            brand = Brand(user_id=user_id, name=name.strip(), normalized_name=normalized)
            self.session.add(brand)
            await self.session.flush()
        return brand


class MediaRepository:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def add(self, asset: MediaAsset) -> MediaAsset:
        self.session.add(asset)
        await self.session.flush()
        return asset

    async def get(self, user_id: uuid.UUID, media_id: uuid.UUID) -> MediaAsset | None:
        result = await self.session.execute(
            select(MediaAsset).where(MediaAsset.user_id == user_id, MediaAsset.id == media_id)
        )
        return result.scalar_one_or_none()

    async def get_by_key(self, user_id: uuid.UUID, storage_key: str) -> MediaAsset | None:
        result = await self.session.execute(
            select(MediaAsset).where(
                MediaAsset.user_id == user_id, MediaAsset.storage_key == storage_key
            )
        )
        return result.scalar_one_or_none()

    async def for_item(self, user_id: uuid.UUID, item_id: uuid.UUID) -> list[MediaAsset]:
        result = await self.session.execute(
            select(MediaAsset).where(
                MediaAsset.user_id == user_id, MediaAsset.item_id == item_id
            )
        )
        return list(result.scalars().all())

    async def delete(self, user_id: uuid.UUID, media_id: uuid.UUID) -> bool:
        asset = await self.get(user_id, media_id)
        if asset is None:
            return False
        await self.session.execute(
            delete(MediaAsset).where(MediaAsset.user_id == user_id, MediaAsset.id == media_id)
        )
        await self.session.flush()
        return True

    async def all_keys_for_user(self, user_id: uuid.UUID) -> list[str]:
        result = await self.session.execute(
            select(MediaAsset.storage_key).where(MediaAsset.user_id == user_id)
        )
        return [row[0] for row in result.all()]


def cast_str(value: str) -> str:
    return value
