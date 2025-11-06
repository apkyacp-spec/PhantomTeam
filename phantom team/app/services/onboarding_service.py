from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
from app.db.models import Onboarding, Application, OnboardingStep, OnboardingProgress


async def create_onboarding(session: AsyncSession, application_id: int) -> Onboarding:
    onboarding = Onboarding(application_id=application_id, status="PENDING")
    session.add(onboarding)
    await session.commit()
    await session.refresh(onboarding)
    return onboarding


async def get_onboarding_by_application(session: AsyncSession, application_id: int) -> Onboarding | None:
    res = await session.execute(select(Onboarding).where(Onboarding.application_id == application_id))
    return res.scalars().first()


DEFAULT_STEPS = [
    ("rules", "Прочитать правила", True),
    ("nda", "Ознакомиться с NDA", True),
    ("tools", "Установить инструменты", True),
    ("test", "Мини-тест/задание", True),
    ("intro", "Представиться в канале", True),
    ("mentor", "Связаться с ментором", True),
]


async def ensure_default_steps(session: AsyncSession) -> None:
    existing_codes = {s.code for s in (await session.execute(select(OnboardingStep))).scalars().all()}
    created = False
    for code, title, required in DEFAULT_STEPS:
        if code not in existing_codes:
            session.add(OnboardingStep(code=code, title=title, required=required))
            created = True
    if created:
        await session.commit()


async def seed_progress_for_onboarding(session: AsyncSession, onboarding_id: int) -> None:
    steps = (await session.execute(select(OnboardingStep))).scalars().all()
    for s in steps:
        session.add(OnboardingProgress(onboarding_id=onboarding_id, step_id=s.id, status="TODO"))
    await session.commit()

