"""Platform repositories: analytics, audit log, AI usage, notifications, support."""

from __future__ import annotations

import uuid
from datetime import datetime

from sqlalchemy import delete, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.models import (
    AIUsage, AnalyticsEvent, AuditLog, Notification, SupportTicket, User,
)


class AnalyticsRepository:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def track(
        self, user_id: uuid.UUID | None, event: str, props: dict | None = None
    ) -> None:
        self.session.add(
            AnalyticsEvent(user_id=user_id, event=event, props=props or {})
        )

    async def count_event(self, event: str) -> int:
        result = await self.session.execute(
            select(func.count()).select_from(AnalyticsEvent).where(AnalyticsEvent.event == event)
        )
        return int(result.scalar_one())

    async def count_event_since(self, event: str, since: datetime) -> int:
        result = await self.session.execute(
            select(func.count())
            .select_from(AnalyticsEvent)
            .where(AnalyticsEvent.event == event, AnalyticsEvent.created_at >= since)
        )
        return int(result.scalar_one())

    async def active_users(self, since: datetime) -> int:
        """Users with an analytics event since ``since`` (DAU/WAU/MAU input)."""
        result = await self.session.execute(
            select(func.count(func.distinct(AnalyticsEvent.user_id))).where(
                AnalyticsEvent.created_at >= since
            )
        )
        return int(result.scalar_one())


class AuditRepository:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def log(
        self,
        admin_user_id: uuid.UUID | None,
        admin_telegram_id: int | None,
        action: str,
        target: str | None = None,
        metadata: dict | None = None,
    ) -> None:
        self.session.add(
            AuditLog(
                admin_user_id=admin_user_id,
                admin_telegram_id=admin_telegram_id,
                action=action,
                target=target,
                metadata_json=metadata or {},
            )
        )

    async def recent(self, limit: int = 10) -> list[AuditLog]:
        result = await self.session.execute(
            select(AuditLog).order_by(AuditLog.created_at.desc()).limit(limit)
        )
        return list(result.scalars().all())


class AIUsageRepository:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def record(
        self,
        *,
        user_id: uuid.UUID | None,
        provider: str,
        model: str,
        task: str,
        input_tokens: int = 0,
        output_tokens: int = 0,
        latency_ms: int = 0,
        estimated_cost_usd: float = 0.0,
        success: bool = True,
        error: str | None = None,
    ) -> None:
        self.session.add(
            AIUsage(
                user_id=user_id,
                provider=provider,
                model=model,
                task=task,
                input_tokens=input_tokens,
                output_tokens=output_tokens,
                latency_ms=latency_ms,
                estimated_cost_usd=estimated_cost_usd,
                success=success,
                error=error,
            )
        )

    async def total_cost_since(self, since: datetime) -> float:
        result = await self.session.execute(
            select(func.coalesce(func.sum(AIUsage.estimated_cost_usd), 0.0)).where(
                AIUsage.created_at >= since
            )
        )
        return float(result.scalar_one())

    async def cost_for_user(self, user_id: uuid.UUID) -> float:
        result = await self.session.execute(
            select(func.coalesce(func.sum(AIUsage.estimated_cost_usd), 0.0)).where(
                AIUsage.user_id == user_id
            )
        )
        return float(result.scalar_one())

    async def total_cost(self) -> float:
        result = await self.session.execute(
            select(func.coalesce(func.sum(AIUsage.estimated_cost_usd), 0.0))
        )
        return float(result.scalar_one())


class NotificationRepository:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def schedule(self, user_id: uuid.UUID, type_: str, payload: dict | None = None) -> Notification:
        notification = Notification(user_id=user_id, type=type_, payload=payload or {})
        self.session.add(notification)
        await self.session.flush()
        return notification

    async def pending(self, limit: int = 100) -> list[Notification]:
        result = await self.session.execute(
            select(Notification)
            .where(Notification.status == "pending")
            .order_by(Notification.created_at)
            .limit(limit)
        )
        return list(result.scalars().all())

    async def mark_sent(self, notification_id: uuid.UUID, ok: bool = True) -> None:
        from app.models.models import utcnow

        await self.session.execute(
            select(Notification).where(Notification.id == notification_id)  # touch
        )
        notification = (
            await self.session.execute(select(Notification).where(Notification.id == notification_id))
        ).scalar_one()
        notification.status = "sent" if ok else "failed"
        notification.sent_at = utcnow() if ok else None

    async def delete_all_for_user(self, user_id: uuid.UUID) -> None:
        await self.session.execute(delete(Notification).where(Notification.user_id == user_id))


class SupportRepository:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def create(self, user_id: uuid.UUID, message: str, kind: str = "payment") -> int:
        ticket = SupportTicket(user_id=user_id, kind=kind, message=message)
        self.session.add(ticket)
        await self.session.flush()
        return int(ticket.id)


class UserStatsRepository:
    """Aggregations for the admin dashboard (spec §77)."""

    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def total_users(self) -> int:
        return int(
            (
                await self.session.execute(
                    select(func.count()).select_from(User).where(User.status == "active")
                )
            ).scalar_one()
        )

    async def new_users_since(self, since: datetime) -> int:
        return int(
            (
                await self.session.execute(
                    select(func.count())
                    .select_from(User)
                    .where(User.created_at >= since, User.status == "active")
                )
            ).scalar_one()
        )

    async def active_since(self, since: datetime) -> int:
        return int(
            (
                await self.session.execute(
                    select(func.count()).select_from(User).where(
                        User.last_activity_at >= since, User.status == "active"
                    )
                )
            ).scalar_one()
        )
