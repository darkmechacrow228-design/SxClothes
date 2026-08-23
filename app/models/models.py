"""Database models (spec §61–§64).

SQLAlchemy 2.x declarative models. Portable column types (String/Uuid/JSON)
so the same models run on PostgreSQL (production) and SQLite (local dev/tests,
see ADR-002). Ownership: every user-owned table has user_id with FK + index;
repositories enforce ownership on top of that (spec §62, §134).
"""

from __future__ import annotations

import enum
import uuid
from datetime import UTC, datetime, timedelta

from sqlalchemy import (
    Boolean, DateTime, Float, ForeignKey, Index, Integer, JSON, String, Text,
    UniqueConstraint, Uuid,
)
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship


def utcnow() -> datetime:
    return datetime.now(UTC)


def uuid_pk() -> uuid.UUID:
    return uuid.uuid4()


class Base(DeclarativeBase):
    pass


class TimestampMixin:
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False
    )


# --- enums stored as strings (portable) -------------------------------------


class UserStatus(str, enum.Enum):
    active = "active"
    blocked = "blocked"
    deleted = "deleted"  # spec §163


class OnboardingStage(str, enum.Enum):
    new = "new"
    language = "language"
    quiz = "quiz"
    profile = "profile"
    done = "done"


class SubscriptionStatus(str, enum.Enum):
    trialing = "trialing"
    active = "active"
    past_due = "past_due"
    payment_failed = "payment_failed"
    cancelled = "cancelled"
    expired = "expired"


class PaymentStatus(str, enum.Enum):
    pending = "pending"
    succeeded = "succeeded"
    failed = "failed"
    refunded = "refunded"


class ReferralStatus(str, enum.Enum):
    pending = "pending"
    qualified = "qualified"
    rewarded = "rewarded"


# --- users -------------------------------------------------------------------


class User(Base, TimestampMixin):
    __tablename__ = "users"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid_pk)
    telegram_id: Mapped[int] = mapped_column(Integer, unique=True, index=True, nullable=False)
    username: Mapped[str | None] = mapped_column(String(64))
    first_name: Mapped[str | None] = mapped_column(String(128))
    language: Mapped[str] = mapped_column(String(8), default="en", nullable=False)
    status: Mapped[str] = mapped_column(String(16), default=UserStatus.active.value, nullable=False)
    onboarding_stage: Mapped[str] = mapped_column(
        String(16), default=OnboardingStage.new.value, nullable=False
    )
    onboarding_completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    referral_code: Mapped[str] = mapped_column(String(16), unique=True, index=True, nullable=False)
    settings: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)
    # home location preference: {"name": ..., "lat": ..., "lon": ...}
    location: Mapped[dict | None] = mapped_column(JSON)
    last_activity_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    is_admin: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)

    style_profile: Mapped["UserStyleProfile | None"] = relationship(
        back_populates="user", uselist=False, cascade="all, delete-orphan"
    )
    visual_profile: Mapped["UserProfile | None"] = relationship(
        back_populates="user", uselist=False, cascade="all, delete-orphan"
    )


class UserStyleProfile(Base, TimestampMixin):
    """Onboarding questionnaire answers + derived signals (spec §9)."""

    __tablename__ = "user_style_profiles"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid_pk)
    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), unique=True, index=True, nullable=False
    )
    # [{question, answer, source, confidence, answered_at}]
    answers: Mapped[list] = mapped_column(JSON, default=list, nullable=False)
    presentation: Mapped[str | None] = mapped_column(String(16))  # neutral/male/female/custom

    user: Mapped[User] = relationship(back_populates="style_profile")


class UserProfile(Base, TimestampMixin):
    """Optional visual profile (spec §10). Photo is a MediaAsset reference."""

    __tablename__ = "user_profiles"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid_pk)
    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), unique=True, index=True, nullable=False
    )
    height_cm: Mapped[int | None] = mapped_column(Integer)
    build: Mapped[str | None] = mapped_column(String(16))  # slim/regular/athletic/plus
    presentation: Mapped[str | None] = mapped_column(String(16))
    photo_media_id: Mapped[uuid.UUID | None] = mapped_column(Uuid)
    # explicit consent trail for the optional photo (spec §10)
    photo_consent_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    user: Mapped[User] = relationship(back_populates="visual_profile")


# --- wardrobe ----------------------------------------------------------------

CATEGORIES = ("tops", "bottoms", "outerwear", "shoes", "accessories", "seasonal")


class Category(Base, TimestampMixin):
    """Configurable category taxonomy (spec §19)."""

    __tablename__ = "categories"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid_pk)
    key: Mapped[str] = mapped_column(String(32), unique=True, index=True, nullable=False)
    name_en: Mapped[str] = mapped_column(String(64), nullable=False)
    name_ru: Mapped[str] = mapped_column(String(64), nullable=False)
    sort: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    emoji: Mapped[str | None] = mapped_column(String(8))


class Brand(Base, TimestampMixin):
    """User-scoped brands; unbranded items simply have brand_id NULL (spec §14)."""

    __tablename__ = "brands"
    __table_args__ = (UniqueConstraint("user_id", "normalized_name", name="uq_brand_user_name"),)

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid_pk)
    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False
    )
    name: Mapped[str] = mapped_column(String(64), nullable=False)
    normalized_name: Mapped[str] = mapped_column(String(64), nullable=False)
    liked: Mapped[bool | None] = mapped_column(Boolean)


class WardrobeItem(Base, TimestampMixin):
    """Wardrobe item domain model (spec §13)."""

    __tablename__ = "wardrobe_items"
    __table_args__ = (Index("ix_wardrobe_user_cat", "user_id", "category"),)

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid_pk)
    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False
    )
    category: Mapped[str] = mapped_column(String(32), nullable=False)  # tops/bottoms/...
    subcategory: Mapped[str | None] = mapped_column(String(32))
    brand_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("brands.id", ondelete="SET NULL"))
    name: Mapped[str] = mapped_column(String(128), nullable=False)
    description: Mapped[str | None] = mapped_column(Text)
    primary_color: Mapped[str | None] = mapped_column(String(32))
    secondary_colors: Mapped[list] = mapped_column(JSON, default=list, nullable=False)
    material: Mapped[str | None] = mapped_column(String(32))
    pattern: Mapped[str | None] = mapped_column(String(32))
    texture: Mapped[str | None] = mapped_column(String(32))
    style: Mapped[str | None] = mapped_column(String(32))  # casual/smart casual/street/classic
    formality_score: Mapped[float] = mapped_column(Float, default=0.3, nullable=False)  # 0..1
    season: Mapped[list] = mapped_column(JSON, default=list, nullable=False)  # ["winter", ...]
    min_temperature: Mapped[float | None] = mapped_column(Float)  # °C comfort range
    max_temperature: Mapped[float | None] = mapped_column(Float)
    rain_suitability: Mapped[float] = mapped_column(Float, default=0.5, nullable=False)  # 0..1
    snow_suitability: Mapped[float] = mapped_column(Float, default=0.5, nullable=False)
    wind_suitability: Mapped[float] = mapped_column(Float, default=0.5, nullable=False)
    price: Mapped[float | None] = mapped_column(Float)
    currency: Mapped[str | None] = mapped_column(String(8))
    favorite: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    disliked: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    temporarily_unavailable: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    ai_confidence: Mapped[float] = mapped_column(Float, default=0.5, nullable=False)
    source: Mapped[str] = mapped_column(String(16), default="manual", nullable=False)  # ai/manual
    # manual user corrections are authoritative (spec §18)
    user_confirmed: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)

    images: Mapped[list["MediaAsset"]] = relationship(
        back_populates="item", cascade="all, delete-orphan", foreign_keys="MediaAsset.item_id"
    )


class MediaAsset(Base, TimestampMixin):
    """Image metadata; binaries live in object storage under namespaced keys (spec §20, §133)."""

    __tablename__ = "media_assets"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid_pk)
    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False
    )
    item_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("wardrobe_items.id", ondelete="CASCADE"), index=True
    )
    storage_key: Mapped[str] = mapped_column(String(256), unique=True, nullable=False)
    thumb_key: Mapped[str | None] = mapped_column(String(256))
    content_type: Mapped[str] = mapped_column(String(64), nullable=False)
    size_bytes: Mapped[int] = mapped_column(Integer, nullable=False)
    width: Mapped[int | None] = mapped_column(Integer)
    height: Mapped[int | None] = mapped_column(Integer)
    is_profile_photo: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    deleted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    item: Mapped[WardrobeItem | None] = relationship(
        back_populates="images", foreign_keys=[item_id]
    )


# --- weather & locations ------------------------------------------------------


class LocationCache(Base):
    """Cached geocoding results (spec §84)."""

    __tablename__ = "location_cache"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid_pk)
    query_normalized: Mapped[str] = mapped_column(String(160), unique=True, index=True, nullable=False)
    name: Mapped[str] = mapped_column(String(160), nullable=False)
    country: Mapped[str | None] = mapped_column(String(64))
    latitude: Mapped[float] = mapped_column(Float, nullable=False)
    longitude: Mapped[float] = mapped_column(Float, nullable=False)
    cached_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)


class WeatherSnapshot(Base):
    """Cached forecast slice per rounded geo point + hour bucket (spec §85)."""

    __tablename__ = "weather_snapshots"
    __table_args__ = (Index("ix_weather_key_time", "geo_key", "fetched_at"),)

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid_pk)
    geo_key: Mapped[str] = mapped_column(String(32), index=True, nullable=False)  # "lat:lon" rounded
    provider: Mapped[str] = mapped_column(String(32), nullable=False)
    # {"hourly": [{time, temp, feels, precip_prob, precip, wind, gust, humidity, code}]}
    payload: Mapped[dict] = mapped_column(JSON, nullable=False)
    fetched_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)


# --- recommendations ----------------------------------------------------------


class RecommendationRequest(Base, TimestampMixin):
    __tablename__ = "recommendation_requests"
    __table_args__ = (Index("ix_rec_req_user_date", "user_id", "created_at"),)

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid_pk)
    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False
    )
    raw_text: Mapped[str | None] = mapped_column(Text)
    parsed_context: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)
    status: Mapped[str] = mapped_column(String(16), default="completed", nullable=False)
    weather_snapshot_id: Mapped[uuid.UUID | None] = mapped_column(Uuid)
    outcome: Mapped[str | None] = mapped_column(String(32))  # outfits/no_outfit/error


class Outfit(Base, TimestampMixin):
    """A generated (and possibly saved) outfit (spec §38–§39)."""

    __tablename__ = "outfits"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid_pk)
    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False
    )
    request_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("recommendation_requests.id", ondelete="SET NULL"), index=True
    )
    label: Mapped[str | None] = mapped_column(String(64))
    item_ids: Mapped[list] = mapped_column(JSON, nullable=False)
    score_breakdown: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)
    style_label: Mapped[str | None] = mapped_column(String(32))
    reason: Mapped[str | None] = mapped_column(Text)
    weather_notes: Mapped[str | None] = mapped_column(Text)
    context_snapshot: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)
    weather_snapshot: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)
    feedback: Mapped[str] = mapped_column(String(16), default=None)  # like/dislike
    feedback_text: Mapped[str | None] = mapped_column(Text)
    is_favorite: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    visualization_key: Mapped[str | None] = mapped_column(String(256))
    generation_meta: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)


class UserPreference(Base):
    """Structured personalization memory (spec §35).

    Unique per (user, category, key) — repeated signals strengthen, never duplicate.
    """

    __tablename__ = "user_preferences"
    __table_args__ = (UniqueConstraint("user_id", "category", "key", name="uq_pref"),)

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid_pk)
    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False
    )
    category: Mapped[str] = mapped_column(String(24), nullable=False)  # COLOR/BRAND/STYLE/...
    key: Mapped[str] = mapped_column(String(64), nullable=False)
    value: Mapped[str | None] = mapped_column(String(128))
    sentiment: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)  # -1..+1
    strength: Mapped[float] = mapped_column(Float, default=1.0, nullable=False)
    confidence: Mapped[float] = mapped_column(Float, default=0.5, nullable=False)
    source: Mapped[str] = mapped_column(String(24), default="behavior", nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    last_confirmed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)


# --- monetization --------------------------------------------------------------


class Subscription(Base, TimestampMixin):
    __tablename__ = "subscriptions"
    __table_args__ = (Index("ix_sub_user_status", "user_id", "status"),)

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid_pk)
    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False
    )
    status: Mapped[str] = mapped_column(String(24), default=SubscriptionStatus.trialing.value, nullable=False)
    plan: Mapped[str] = mapped_column(String(16), default="trial", nullable=False)  # trial/pro
    period_start: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    period_end: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    auto_renew: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    price_rub: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    cancelled_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    expired_reason: Mapped[str | None] = mapped_column(String(32))


class Payment(Base, TimestampMixin):
    __tablename__ = "payments"
    __table_args__ = (
        UniqueConstraint("provider_charge_id", name="uq_provider_charge"),
        Index("ix_payment_user_status", "user_id", "status"),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid_pk)
    user_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), index=True)
    provider: Mapped[str] = mapped_column(String(24), nullable=False)  # telegram_stars/mock
    provider_charge_id: Mapped[str | None] = mapped_column(String(128), unique=True)
    telegram_payment_charge_id: Mapped[str | None] = mapped_column(String(128))
    amount_stars: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    amount_rub: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    status: Mapped[str] = mapped_column(String(16), default=PaymentStatus.pending.value, nullable=False)
    payload: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)
    subscription_id: Mapped[uuid.UUID | None] = mapped_column(Uuid)
    processed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    refunded_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class PromoCode(Base, TimestampMixin):
    __tablename__ = "promo_codes"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid_pk)
    code: Mapped[str] = mapped_column(String(32), unique=True, index=True, nullable=False)
    benefit_days: Mapped[int] = mapped_column(Integer, nullable=False)
    max_redemptions: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    current_redemptions: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    created_by: Mapped[uuid.UUID | None] = mapped_column(Uuid)


class PromoRedemption(Base):
    __tablename__ = "promo_redemptions"
    __table_args__ = (UniqueConstraint("promo_id", "user_id", name="uq_promo_user"),)

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid_pk)
    promo_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("promo_codes.id", ondelete="CASCADE"), index=True)
    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), index=True
    )
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)


class Referral(Base, TimestampMixin):
    __tablename__ = "referrals"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid_pk)
    referrer_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False
    )
    referred_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), unique=True, index=True, nullable=False
    )
    status: Mapped[str] = mapped_column(String(16), default=ReferralStatus.pending.value, nullable=False)
    reward_issued_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    qualified_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class UsageQuota(Base, TimestampMixin):
    """Monthly product quotas for Free users (spec §67)."""

    __tablename__ = "usage_quotas"
    __table_args__ = (UniqueConstraint("user_id", "period", name="uq_quota_period"),)

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid_pk)
    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False
    )
    period: Mapped[str] = mapped_column(String(7), nullable=False)  # "YYYY-MM"
    recommendations_used: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    uploads_used: Mapped[int] = mapped_column(Integer, default=0, nullable=False)


# --- platform: audit, AI usage, analytics, notifications -----------------------


class AuditLog(Base):
    """High-privilege action trail (spec §79)."""

    __tablename__ = "audit_log"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid_pk)
    admin_user_id: Mapped[uuid.UUID | None] = mapped_column(Uuid, index=True)
    admin_telegram_id: Mapped[int | None] = mapped_column(Integer)
    action: Mapped[str] = mapped_column(String(48), nullable=False)
    target: Mapped[str | None] = mapped_column(String(128))
    metadata_json: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False, index=True)


class AIUsage(Base):
    """Per-call AI usage & cost tracking (spec §55)."""

    __tablename__ = "ai_usage"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid_pk)
    user_id: Mapped[uuid.UUID | None] = mapped_column(Uuid, index=True)
    provider: Mapped[str] = mapped_column(String(32), nullable=False)
    model: Mapped[str] = mapped_column(String(64), nullable=False)
    task: Mapped[str] = mapped_column(String(48), nullable=False)
    input_tokens: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    output_tokens: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    latency_ms: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    estimated_cost_usd: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    success: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    error: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False, index=True)


class AnalyticsEvent(Base):
    __tablename__ = "analytics_events"
    __table_args__ = (Index("ix_event_user_date", "user_id", "created_at"),)

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid_pk)
    user_id: Mapped[uuid.UUID | None] = mapped_column(Uuid, index=True)
    event: Mapped[str] = mapped_column(String(48), index=True, nullable=False)
    props: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)


class Notification(Base):
    __tablename__ = "notifications"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid_pk)
    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False
    )
    type: Mapped[str] = mapped_column(String(32), nullable=False)  # TRIAL_EXPIRING/...
    payload: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)
    status: Mapped[str] = mapped_column(String(16), default="pending", nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    sent_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class UserConsent(Base):
    __tablename__ = "user_consents"
    __table_args__ = (UniqueConstraint("user_id", "kind", name="uq_consent"),)

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid_pk)
    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False
    )
    kind: Mapped[str] = mapped_column(String(24), nullable=False)  # terms/privacy/photo
    granted: Mapped[bool] = mapped_column(Boolean, nullable=False)
    granted_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)


class SupportTicket(Base):
    __tablename__ = "support_tickets"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), index=True)
    kind: Mapped[str] = mapped_column(String(24), default="payment", nullable=False)
    message: Mapped[str] = mapped_column(Text, nullable=False)
    status: Mapped[str] = mapped_column(String(16), default="open", nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)


def trial_expiry(days: int) -> datetime:
    return utcnow() + timedelta(days=days)
