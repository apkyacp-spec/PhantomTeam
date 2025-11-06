import asyncio
import logging

from aiogram import Bot, Dispatcher
from aiogram.client.default import DefaultBotProperties
from aiogram.fsm.storage.redis import RedisStorage
from aiogram.types import BotCommand
from redis.asyncio import Redis

from app.config import settings
from app.utils.logging import setup_logging
from app.db.base import engine, Base


async def on_startup(bot: Bot) -> None:
    commands = [
        BotCommand(command="apply", description="Подать заявку"),
        BotCommand(command="status", description="Проверить статус заявки"),
        BotCommand(command="help", description="Помощь"),
    ]
    await bot.set_my_commands(commands)


async def init_models() -> None:
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    # seed onboarding steps
    from app.db.base import SessionLocal
    from app.services.onboarding_service import ensure_default_steps
    async with SessionLocal() as session:
        await ensure_default_steps(session)


async def main() -> None:
    setup_logging()
    if not settings.bot_token:
        logging.error("BOT_TOKEN is not set")
        return

    redis = Redis.from_url(settings.redis_url)
    storage = RedisStorage(redis=redis)
    dp = Dispatcher(storage=storage)
    # rate limit middleware
    from app.middlewares.rate_limit import RateLimitMiddleware
    dp.message.middleware(RateLimitMiddleware(redis))
    dp.callback_query.middleware(RateLimitMiddleware(redis))

    # Routers will be imported and included here
    from app.routers.user import router as user_router
    from app.routers.admin import router as admin_router
    from app.routers.onboarding import router as onboarding_router
    from app.routers.admin_inline import router as admin_inline_router
    from app.utils.errors import router as errors_router
    dp.include_router(errors_router)
    dp.include_router(user_router)
    dp.include_router(admin_router)
    dp.include_router(admin_inline_router)
    dp.include_router(onboarding_router)

    bot = Bot(token=settings.bot_token, default=DefaultBotProperties(parse_mode="HTML"))
    await init_models()
    await on_startup(bot)
    await dp.start_polling(bot)


if __name__ == "__main__":
    asyncio.run(main())

