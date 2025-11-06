from aiogram import Router
from aiogram.filters import Command
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import Message, BufferedInputFile
from redis.asyncio import Redis
from sqlalchemy import select, update
from sqlalchemy.sql import func

from app.config import settings
from app.security.auth import verify_admin_secret
from app.db.base import get_session
from app.db.models import Application, AuditLog, Admin, Blacklist
from app.security.crypto import decrypt_text
from app.security.admin_access import get_admin_role, has_access


router = Router(name="admin")


REDIS_KEY_FMT = "admin_session:{tg_id}"


class AdminLogin(StatesGroup):
    waiting_password = State()


async def _get_redis() -> Redis:
    return Redis.from_url(settings.redis_url)


async def _is_authenticated(user_id: int) -> bool:
    redis = await _get_redis()
    key = REDIS_KEY_FMT.format(tg_id=user_id)
    return await redis.exists(key) == 1


@router.message(Command("admin"))
async def admin_cmd(message: Message, state: FSMContext):
    if await _is_authenticated(message.from_user.id):
        await message.answer("Вы уже вошли. Доступные команды: /applications, /logout")
        return
    await state.set_state(AdminLogin.waiting_password)
    await message.answer("Введите пароль администратора:")


@router.message(AdminLogin.waiting_password)
async def admin_password(message: Message, state: FSMContext):
    if not (settings.admin_password_hash or settings.admin_password_plain):
        await message.answer("Пароль администратора не настроен.")
        await state.clear()
        return
    if verify_admin_secret(message.text, settings.admin_password_hash, settings.admin_password_plain):
        redis = await _get_redis()
        key = REDIS_KEY_FMT.format(tg_id=message.from_user.id)
        await redis.set(key, "1", ex=settings.admin_session_ttl_seconds)
        # ensure admin record exists
        async for session in get_session():
            res = await session.execute(select(Admin).where(Admin.telegram_id == message.from_user.id))
            adm = res.scalars().first()
            if not adm:
                adm = Admin(telegram_id=message.from_user.id, username=message.from_user.username, role="admin")
                session.add(adm)
                await session.commit()
        await state.clear()
        await message.answer("Успешный вход. Используйте /applications для просмотра заявок или /logout для выхода.")
    else:
        await state.clear()
        await message.answer("Неверный пароль.")


@router.message(Command("logout"))
async def admin_logout(message: Message):
    redis = await _get_redis()
    key = REDIS_KEY_FMT.format(tg_id=message.from_user.id)
    await redis.delete(key)
    await message.answer("Сессия завершена.")


@router.message(Command("applications"))
async def list_applications(message: Message):
    if not await _is_authenticated(message.from_user.id):
        await message.answer("Требуется авторизация: /admin")
        return
    # simple filters: status=, direction=, page=
    args = (message.text or "").split()[1:]
    filters = {k: v for k, v in (arg.split("=", 1) for arg in args if "=" in arg)}
    page = int(filters.get("page", 1))
    status = filters.get("status")
    direction = filters.get("direction")

    stmt = select(Application)
    if status:
        stmt = stmt.where(Application.status == status)
    if direction:
        stmt = stmt.where(Application.direction == direction)
    stmt = stmt.order_by(Application.created_at.desc()).offset((page - 1) * 10).limit(10)

    async for session in get_session():
        result = await session.execute(stmt)
        apps = result.scalars().all()
    if not apps:
        await message.answer("Заявок пока нет.")
        return
    lines = []
    for a in apps:
        lines.append(f"#{a.id} | {a.nickname or a.username} | {a.direction or '-'} | {a.status}")
    await message.answer("\n".join(lines))


@router.message(Command("application"))
async def application_details(message: Message):
    if not await _is_authenticated(message.from_user.id):
        await message.answer("Требуется авторизация: /admin")
        return
    parts = (message.text or "").split()
    if len(parts) < 2 or not parts[1].isdigit():
        await message.answer("Использование: /application <id>")
        return
    app_id = int(parts[1])
    async for session in get_session():
        res = await session.execute(select(Application).where(Application.id == app_id))
        app = res.scalars().first()
    if not app:
        await message.answer("Заявка не найдена")
        return
    contact = ""
    try:
        contact = decrypt_text(app.contact) if app.contact else ""
    except Exception:
        contact = "<не удалось расшифровать>"
    text = (
        f"Заявка #{app.id}\n"
        f"Пользователь: @{app.username} ({app.user_id})\n"
        f"Ник: {app.nickname}\n"
        f"Направление: {app.direction}\n"
        f"Опыт: {app.experience}\n"
        f"Навыки: {app.skills}\n"
        f"Портфолио: {app.portfolio}\n"
        f"Контакт: {contact}\n"
        f"Статус: {app.status}\n"
        f"Комментарий: {app.comment or '-'}\n"
    )
    await message.answer(text)


@router.message(Command("setstatus"))
async def set_status(message: Message):
    if not await _is_authenticated(message.from_user.id):
        await message.answer("Требуется авторизация: /admin")
        return
    parts = (message.text or "").split(maxsplit=2)
    if len(parts) < 3 or not parts[1].isdigit():
        await message.answer("Использование: /setstatus <id> <NEW|REVIEW|ACCEPTED|REJECTED>")
        return
    app_id = int(parts[1])
    new_status = parts[2].upper()
    if new_status not in {"NEW", "REVIEW", "ACCEPTED", "REJECTED"}:
        await message.answer("Неверный статус")
        return
    async for session in get_session():
        await session.execute(
            update(Application).where(Application.id == app_id).values(status=new_status)
        )
        # audit log
        session.add(AuditLog(
            admin_telegram_id=message.from_user.id,
            action="setstatus",
            target_type="application",
            target_id=app_id,
            details=new_status,
        ))
        await session.commit()

    # onboarding trigger if ACCEPTED
    if new_status == "ACCEPTED":
        try:
            # try to create invite link
            if settings.private_channel_id:
                link = await message.bot.create_chat_invite_link(
                    chat_id=settings.private_channel_id,
                    member_limit=settings.invite_max_uses,
                    expire_date=None,
                )
                invite_url = link.invite_link
            else:
                invite_url = None
            await message.answer("Статус обновлен: ACCEPTED. Отправляю welcome кандидату.")
            # notify candidate
            async for session in get_session():
                res = await session.execute(select(Application).where(Application.id == app_id))
                app = res.scalars().first()
            if app:
                text = "Ваша заявка принята! Добро пожаловать."
                if invite_url:
                    text += f"\nСсылка-приглашение: {invite_url}"
                await message.bot.send_message(app.user_id, text)
        except Exception as e:
            await message.answer(f"ACCEPTED, но не удалось создать/отправить инвайт: {e}")
    else:
        await message.answer(f"Статус обновлен: {new_status}")


@router.message(Command("comment"))
async def add_comment(message: Message):
    if not await _is_authenticated(message.from_user.id):
        await message.answer("Требуется авторизация: /admin")
        return
    parts = (message.text or "").split(maxsplit=2)
    if len(parts) < 3 or not parts[1].isdigit():
        await message.answer("Использование: /comment <id> <text>")
        return
    app_id = int(parts[1])
    comment_text = parts[2]
    async for session in get_session():
        await session.execute(update(Application).where(Application.id == app_id).set({Application.comment: comment_text}))
        session.add(AuditLog(
            admin_telegram_id=message.from_user.id,
            action="comment",
            target_type="application",
            target_id=app_id,
            details=comment_text,
        ))
        await session.commit()
    await message.answer("Комментарий добавлен")


@router.message(Command("export"))
async def export_csv(message: Message):
    if not await _is_authenticated(message.from_user.id):
        await message.answer("Требуется авторизация: /admin")
        return
    # role check: SuperAdmin only
    async for session in get_session():
        role = await get_admin_role(session, message.from_user.id)
    if not has_access(role, "superadmin"):
        await message.answer("Недостаточно прав (нужно: SuperAdmin)")
        return
    async for session in get_session():
        res = await session.execute(select(Application).order_by(Application.created_at.desc()))
        apps = res.scalars().all()
    import csv
    from io import StringIO
    buf = StringIO()
    writer = csv.writer(buf)
    writer.writerow(["id","user_id","username","nickname","direction","experience","skills","portfolio","motivation","contact(enc)","status","comment","created_at","updated_at"])
    for a in apps:
        writer.writerow([a.id,a.user_id,a.username,a.nickname,a.direction,a.experience,a.skills,a.portfolio,a.motivation,a.contact,a.status,a.comment,a.created_at,a.updated_at])
    data = buf.getvalue().encode("utf-8")
    await message.answer_document(BufferedInputFile(data, filename="applications.csv"))


@router.message(Command("export_excel"))
async def export_excel(message: Message):
    if not await _is_authenticated(message.from_user.id):
        await message.answer("Требуется авторизация: /admin")
        return
    async for session in get_session():
        role = await get_admin_role(session, message.from_user.id)
    if not has_access(role, "superadmin"):
        await message.answer("Недостаточно прав (нужно: SuperAdmin)")
        return
    async for session in get_session():
        res = await session.execute(select(Application).order_by(Application.created_at.desc()))
        apps = res.scalars().all()
    import pandas as pd
    from io import BytesIO
    df = pd.DataFrame([
        {
            "id": a.id,
            "user_id": a.user_id,
            "username": a.username,
            "nickname": a.nickname,
            "direction": a.direction,
            "experience": a.experience,
            "skills": a.skills,
            "portfolio": a.portfolio,
            "motivation": a.motivation,
            "contact(enc)": a.contact,
            "status": a.status,
            "comment": a.comment,
            "created_at": a.created_at,
            "updated_at": a.updated_at,
        }
        for a in apps
    ])
    bio = BytesIO()
    with pd.ExcelWriter(bio, engine="xlsxwriter") as writer:
        df.to_excel(writer, index=False, sheet_name="applications")
    bio.seek(0)
    await message.answer_document(BufferedInputFile(bio.read(), filename="applications.xlsx"))


@router.message(Command("stats"))
async def stats(message: Message):
    if not await _is_authenticated(message.from_user.id):
        await message.answer("Требуется авторизация: /admin")
        return
    async for session in get_session():
        total = (await session.execute(select(func.count()).select_from(Application))).scalar() or 0
        by_status = (await session.execute(select(Application.status, func.count()).group_by(Application.status))).all()
        text = [f"Всего заявок: {total}"]
        for status, cnt in by_status:
            text.append(f"{status}: {cnt}")
    await message.answer("\n".join(text))


@router.message(Command("broadcast"))
async def broadcast(message: Message):
    if not await _is_authenticated(message.from_user.id):
        await message.answer("Требуется авторизация: /admin")
        return
    async for session in get_session():
        role = await get_admin_role(session, message.from_user.id)
    if not has_access(role, "admin"):
        await message.answer("Недостаточно прав")
        return
    parts = (message.text or "").split(maxsplit=1)
    if len(parts) < 2:
        await message.answer("Использование: /broadcast <text>")
        return
    text = parts[1]
    async for session in get_session():
        res = await session.execute(select(Application.user_id).group_by(Application.user_id))
        user_ids = [row[0] for row in res.all()]
    sent = 0
    for uid in user_ids:
        try:
            await message.bot.send_message(uid, text)
            sent += 1
        except Exception:
            pass
    await message.answer(f"Рассылка завершена. Отправлено: {sent}")


@router.message(Command("blacklist"))
async def blacklist_cmd(message: Message):
    if not await _is_authenticated(message.from_user.id):
        await message.answer("Требуется авторизация: /admin")
        return
    parts = (message.text or "").split(maxsplit=3)
    if len(parts) < 2:
        await message.answer("Использование: /blacklist add <user_id> <reason> | remove <user_id> | check <user_id>")
        return
    action = parts[1]
    async for session in get_session():
        role = await get_admin_role(session, message.from_user.id)
    if not has_access(role, "admin"):
        await message.answer("Недостаточно прав")
        return
    if action == "add" and len(parts) >= 4 and parts[2].isdigit():
        uid = int(parts[2])
        reason = parts[3]
        async for session in get_session():
            session.add(Blacklist(user_id=uid, reason=reason))
            session.add(AuditLog(admin_telegram_id=message.from_user.id, action="blacklist_add", target_type="user", target_id=uid, details=reason))
            await session.commit()
        await message.answer("Добавлен в blacklist")
    elif action == "remove" and len(parts) >= 3 and parts[2].isdigit():
        uid = int(parts[2])
        async for session in get_session():
            await session.execute(select(Blacklist))  # warm-up
            # simple delete by user_id (all entries)
            await session.execute("DELETE FROM blacklist WHERE user_id = :uid", {"uid": uid})
            session.add(AuditLog(admin_telegram_id=message.from_user.id, action="blacklist_remove", target_type="user", target_id=uid))
            await session.commit()
        await message.answer("Удалён из blacklist")
    elif action == "check" and len(parts) >= 3 and parts[2].isdigit():
        uid = int(parts[2])
        async for session in get_session():
            res = await session.execute(select(Blacklist).where(Blacklist.user_id == uid))
            items = res.scalars().all()
        if items:
            await message.answer("В blacklist: " + "; ".join([i.reason or "" for i in items]))
        else:
            await message.answer("Не найден в blacklist")
    else:
        await message.answer("Неверный формат команды blacklist")

