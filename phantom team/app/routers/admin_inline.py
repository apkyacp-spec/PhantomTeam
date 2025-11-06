from aiogram import Router, F
from aiogram.filters import Command
from aiogram.types import Message, CallbackQuery
from aiogram.utils.keyboard import InlineKeyboardBuilder
from sqlalchemy import select, update

from app.db.base import get_session
from app.db.models import Application, AuditLog


router = Router(name="admin_inline")


def _apps_list_kb(page: int):
    kb = InlineKeyboardBuilder()
    kb.button(text="⟵", callback_data=f"apps:list:{max(1, page-1)}")
    kb.button(text=f"Стр.{page}", callback_data="noop")
    kb.button(text="⟶", callback_data=f"apps:list:{page+1}")
    kb.adjust(3)
    return kb.as_markup()


def _app_actions_kb(app_id: int):
    kb = InlineKeyboardBuilder()
    kb.button(text="✅ Принять", callback_data=f"apps:status:{app_id}:ACCEPTED")
    kb.button(text="🕓 На рассмотрении", callback_data=f"apps:status:{app_id}:REVIEW")
    kb.button(text="❌ Отклонить", callback_data=f"apps:status:{app_id}:REJECTED")
    kb.button(text="↩️ Назад к списку", callback_data="apps:list:1")
    kb.adjust(1)
    return kb.as_markup()


@router.message(Command("applications_ui"))
async def apps_ui(message: Message):
    page = 1
    async for session in get_session():
        res = await session.execute(select(Application).order_by(Application.created_at.desc()).offset((page-1)*10).limit(10))
        apps = res.scalars().all()
    if not apps:
        await message.answer("Заявок нет.")
        return
    text = "\n".join([f"#{a.id} | {a.nickname or a.username} | {a.status}" for a in apps])
    await message.answer(text, reply_markup=_apps_list_kb(page))


@router.callback_query(F.data.startswith("apps:list:"))
async def apps_list_cb(cb: CallbackQuery):
    page = int(cb.data.rsplit(":", 1)[1])
    async for session in get_session():
        res = await session.execute(select(Application).order_by(Application.created_at.desc()).offset((page-1)*10).limit(10))
        apps = res.scalars().all()
    text = "\n".join([f"#{a.id} | {a.nickname or a.username} | {a.status}" for a in apps]) or "Заявок нет."
    await cb.message.edit_text(text, reply_markup=_apps_list_kb(page))
    await cb.answer()


@router.callback_query(F.data.startswith("apps:status:"))
async def app_status_cb(cb: CallbackQuery):
    _, _, rest = cb.data.split(":", 2)
    app_id_str, new_status = rest.split(":", 1)
    app_id = int(app_id_str)
    async for session in get_session():
        await session.execute(update(Application).where(Application.id == app_id).values(status=new_status))
        session.add(AuditLog(
            admin_telegram_id=cb.from_user.id,
            action="setstatus",
            target_type="application",
            target_id=app_id,
            details=new_status,
        ))
        await session.commit()
    await cb.answer(f"Статус: {new_status}")



