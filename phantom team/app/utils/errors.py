import logging
from aiogram import Router
from aiogram.exceptions import TelegramBadRequest
from app.config import settings


logger = logging.getLogger("errors")
router = Router(name="errors")


@router.errors()
async def global_errors_handler(*args, **kwargs):
    # Aiogram versions differ in error handler signature; be permissive
    exception = kwargs.get("exception")
    event = kwargs.get("event")
    if exception is None and args:
        # try to infer from positional args
        for a in args:
            if isinstance(a, Exception):
                exception = a
            else:
                event = event or a
    if isinstance(exception, TelegramBadRequest):
        logger.warning(f"TelegramBadRequest: {exception}")
        return True
    logger.exception("Unhandled error", exc_info=exception)
    try:
        if settings.admins_chat_id and getattr(event, "bot", None):
            text = f"Crash: {type(exception).__name__}: {exception}"
            await event.bot.send_message(settings.admins_chat_id, text)
    except Exception:
        pass
    return True

