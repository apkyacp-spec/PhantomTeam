from aiogram import Router
from aiogram.filters import Command
from aiogram.types import Message
from sqlalchemy import select, update

from app.db.base import get_session
from app.db.models import Onboarding, Application, Mentor, OnboardingProgress, OnboardingStep
from app.security.crypto import encrypt_text
from app.services.onboarding_service import create_onboarding, get_onboarding_by_application, seed_progress_for_onboarding


router = Router(name="onboarding")


@router.message(Command("onboarding"))
async def onboarding_list(message: Message):
    parts = (message.text or "").split()
    status = parts[2] if len(parts) >= 3 and parts[1] == "list" else None
    async for session in get_session():
        stmt = select(Onboarding)
        if status:
            stmt = stmt.where(Onboarding.status == status)
        res = await session.execute(stmt.order_by(Onboarding.created_at.desc()).limit(20))
        obs = res.scalars().all()
    if not obs:
        await message.answer("Onboarding пуст")
        return
    lines = [f"#{o.id} app={o.application_id} status={o.status}" for o in obs]
    await message.answer("\n".join(lines))


@router.message(Command("onboarding_assign"))
async def onboarding_assign(message: Message):
    parts = (message.text or "").split()
    if len(parts) < 3 or not parts[1].isdigit() or not parts[2].isdigit():
        await message.answer("Использование: /onboarding_assign <application_id> <mentor_tg_id>")
        return
    app_id = int(parts[1])
    mentor_id = int(parts[2])
    async for session in get_session():
        ob = await get_onboarding_by_application(session, app_id)
        if not ob:
            ob = await create_onboarding(session, app_id)
            await seed_progress_for_onboarding(session, ob.id)
        ob.mentor_id = mentor_id
        await session.commit()
    await message.answer("Ментор назначен")


@router.message(Command("onboarding_setstatus"))
async def onboarding_setstatus(message: Message):
    parts = (message.text or "").split()
    if len(parts) < 3 or not parts[1].isdigit():
        await message.answer("Использование: /onboarding_setstatus <onboarding_id> <PENDING|JOINED|COMPLETED|FAILED>")
        return
    ob_id = int(parts[1])
    new_status = parts[2].upper()
    async for session in get_session():
        await session.execute(update(Onboarding).where(Onboarding.id == ob_id).values(status=new_status))
        await session.commit()
    await message.answer("Статус онбординга обновлён")


@router.message(Command("onboarding_nda"))
async def onboarding_nda(message: Message):
    parts = (message.text or "").split(maxsplit=2)
    if len(parts) < 3 or not parts[1].isdigit():
        await message.answer("Использование: /onboarding_nda <onboarding_id> <nda_url>")
        return
    ob_id = int(parts[1])
    nda_url = parts[2]
    async for session in get_session():
        res = await session.execute(select(Onboarding).where(Onboarding.id == ob_id))
        ob = res.scalars().first()
        if not ob:
            await message.answer("Onboarding не найден")
            return
        ob.nda_link = encrypt_text(nda_url)
        ob.nda_consent = False
        await session.commit()
    await message.answer("NDA ссылка сохранена (зашифрована), ожидается согласие кандидата")


@router.message(Command("onboarding_progress"))
async def onboarding_progress_cmd(message: Message):
    parts = (message.text or "").split()
    if len(parts) < 4 or not parts[1].isdigit():
        await message.answer("Использование: /onboarding_progress <onboarding_id> <step_code> <TODO|DONE|SKIPPED>")
        return
    ob_id = int(parts[1])
    step_code = parts[2]
    status = parts[3].upper()
    async for session in get_session():
        step = (await session.execute(select(OnboardingStep).where(OnboardingStep.code == step_code))).scalars().first()
        if not step:
            await message.answer("Неизвестный шаг")
            return
        op = (await session.execute(select(OnboardingProgress).where(OnboardingProgress.onboarding_id == ob_id, OnboardingProgress.step_id == step.id))).scalars().first()
        if not op:
            await message.answer("Прогресс не найден")
            return
        op.status = status
        await session.commit()
    await message.answer("Статус шага обновлён")

