"""Repository helpers.

Every repository method that touches user-owned data takes ``user_id`` and
filters on it — ownership is enforced at data-access level (spec §62, §134),
never trusting client-supplied ids (spec §137).
"""

from __future__ import annotations

import secrets
import string
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.models import Base


def new_referral_code(length: int = 8) -> str:
    alphabet = string.ascii_lowercase + string.digits
    return "".join(secrets.choice(alphabet) for _ in range(length))


async def count_rows(session: AsyncSession, stmt: Any) -> int:
    result = await session.execute(stmt)
    return int(result.scalar_one())


async def exists_row(session: AsyncSession, model: type[Base], *conditions: Any) -> bool:
    stmt = select(func.count()).select_from(model).where(*conditions)
    return (await session.execute(stmt)).scalar_one() > 0
