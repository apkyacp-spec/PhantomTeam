from aiogram import Router, F
from aiogram.filters import Command
from aiogram.fsm.state import StatesGroup, State
from aiogram.fsm.context import FSMContext
from aiogram.types import Message
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select

from app.db.base import get_session
from app.db.models import Application, Onboarding
from app.security.crypto import encrypt_text


router = Router(name="user")


class ApplyForm(StatesGroup):
    nickname = State()
    age = State()
    direction = State()
    experience = State()
    skills = State()
    portfolio = State()
    contact = State()
    motivation = State()


@router.message(Command("help"))
async def help_cmd(message: Message) -> None:
    await message.answer(
        "Доступные команды:\n"
        "/apply — подать заявку\n"
        "/status — проверить статус заявки"
    )


@router.message(Command("apply"))
async def cmd_apply(message: Message, state: FSMContext) -> None:
    await state.set_state(ApplyForm.nickname)
    await message.answer("Укажи свой ник/позывной:")


@router.message(ApplyForm.nickname)
async def form_nickname(message: Message, state: FSMContext):
    await state.update_data(nickname=message.text)
    await state.set_state(ApplyForm.age)
    await message.answer("Возраст:")


@router.message(ApplyForm.age)
async def form_age(message: Message, state: FSMContext):
    await state.update_data(age=message.text)
    await state.set_state(ApplyForm.direction)
    await message.answer("Направление (RedTeam / Web Pentest / OSINT / Reverse / SOC / DevSecOps):")


@router.message(ApplyForm.direction)
async def form_direction(message: Message, state: FSMContext):
    await state.update_data(direction=message.text)
    await state.set_state(ApplyForm.experience)
    await message.answer("Опыт (Junior/Middle/Senior, годы стажа):")


@router.message(ApplyForm.experience)
async def form_experience(message: Message, state: FSMContext):
    await state.update_data(experience=message.text)
    await state.set_state(ApplyForm.skills)
    await message.answer("Основные навыки (через запятую):")


@router.message(ApplyForm.skills)
async def form_skills(message: Message, state: FSMContext):
    await state.update_data(skills=message.text)
    await state.set_state(ApplyForm.portfolio)
    await message.answer("GitHub / Портфолио / публикации (ссылки):")


@router.message(ApplyForm.portfolio)
async def form_portfolio(message: Message, state: FSMContext):
    await state.update_data(portfolio=message.text)
    await state.set_state(ApplyForm.contact)
    await message.answer("Контакт для связи (Telegram/Discord/Email):")


@router.message(ApplyForm.contact)
async def form_contact(message: Message, state: FSMContext):
    await state.update_data(contact=message.text)
    await state.set_state(ApplyForm.motivation)
    await message.answer("Коротко опиши мотивацию вступления:")


@router.message(ApplyForm.motivation)
async def form_motivation(message: Message, state: FSMContext):
    await state.update_data(motivation=message.text)
    data = await state.get_data()

    # Save to DB
    async for session in get_session():  # dependency-style generator
        app = Application(
            user_id=message.from_user.id,
            username=message.from_user.username,
            nickname=data.get("nickname"),
            direction=data.get("direction"),
            experience=data.get("experience"),
            skills=data.get("skills"),
            portfolio=data.get("portfolio"),
            motivation=data.get("motivation"),
            contact=encrypt_text(data.get("contact") or ""),
            status="NEW",
        )
        session.add(app)
        await session.commit()

    await state.clear()
    await message.answer("Заявка отправлена. Используй /status чтобы проверить статус.")


@router.message(Command("status"))
async def cmd_status(message: Message):
    async for session in get_session():
        result = await session.execute(
            select(Application).where(Application.user_id == message.from_user.id).order_by(Application.created_at.desc())
        )
        app: Application | None = result.scalars().first()
    if not app:
        await message.answer("Заявок не найдено. Используй /apply для подачи заявки.")
        return
    ob_status = "-"
    async for session in get_session():
        if app:
            ob = (await session.execute(select(Onboarding).where(Onboarding.application_id == app.id))).scalars().first()
            if ob:
                ob_status = ob.status
    await message.answer(f"Статус заявки: <b>{app.status}</b>\nОнбординг: <b>{ob_status}</b>")

