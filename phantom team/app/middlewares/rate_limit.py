import time
from redis.asyncio import Redis
from aiogram import BaseMiddleware
from aiogram.types import Message, CallbackQuery
from typing import Callable, Awaitable, Any, Dict

class RateLimitMiddleware(BaseMiddleware):
    def __init__(self, redis: Redis, limit_per_minute: int = 20):
        super().__init__()
        self.redis = redis
        self.limit = limit_per_minute

    async def __call__(self, handler: Callable[[Any, Dict[str, Any]], Awaitable[Any]], event: Message | CallbackQuery, data: Dict[str, Any]) -> Any:
        user_id = (event.from_user.id if event.from_user else 0)
        now_bucket = int(time.time() // 60)
        key = f"ratelimit:{user_id}:{now_bucket}"
        count = await self.redis.incr(key)
        if count == 1:
            await self.redis.expire(key, 60)
        if count > self.limit:
            if isinstance(event, Message):
                await event.answer("Слишком часто. Попробуйте позже.")
            elif isinstance(event, CallbackQuery):
                await event.answer("Too many requests", show_alert=False)
            return
        return await handler(event, data)



