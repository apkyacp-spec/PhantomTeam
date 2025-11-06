import logging
from aiogram import Router
from aiogram.exceptions import TelegramBadRequest
from app.config import settings


logger = logging.getLogger("errors")
router = Router(name="errors")


@router.errors()
async def global_errors_handler(event, exception):
    if isinstance(exception, TelegramBadRequest):
        logger.warning(f"TelegramBadRequest: {exception}")
        return True
    logger.exception("Unhandled error", exc_info=exception)
    # notify admin chat if configured
    try:
        if settings.admins_chat_id and getattr(event, "bot", None):
            text = f"Crash: {type(exception).__name__}: {exception}"
            await event.bot.send_message(settings.admins_chat_id, text)
    except Exception:
        pass
    return True

