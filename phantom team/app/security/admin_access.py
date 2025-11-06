from typing import Literal
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.db.models import Admin

Role = Literal["superadmin", "admin", "moderator"]


async def get_admin_role(session: AsyncSession, telegram_id: int) -> Role | None:
    if telegram_id in settings.superadmin_ids:
        return "superadmin"
    res = await session.execute(select(Admin).where(Admin.telegram_id == telegram_id))
    adm = res.scalars().first()
    if not adm:
        return None
    role = (adm.role or "admin").lower()
    if role not in {"superadmin", "admin", "moderator"}:
        role = "admin"
    return role  # type: ignore[return-value]


def has_access(role: Role | None, required: Role) -> bool:
    order = {"moderator": 1, "admin": 2, "superadmin": 3}
    return role is not None and order[role] >= order[required]



