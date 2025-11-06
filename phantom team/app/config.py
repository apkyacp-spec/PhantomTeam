from pydantic import BaseModel
import os


class Settings(BaseModel):
    bot_token: str
    admins_chat_id: int | None = None

    admin_password_hash: str
    admin_password_plain: str | None = None
    admin_session_ttl_seconds: int = 3600
    admin_max_attempts: int = 3
    admin_lock_minutes: int = 10

    database_url: str
    redis_url: str

    aes256_key_base64: str

    private_channel_id: int | None = None
    invite_max_uses: int = 1
    invite_expires_seconds: int = 86400

    log_level: str = "INFO"
    superadmin_ids: list[int] = []

    @staticmethod
    def from_env() -> "Settings":
        return Settings(
            bot_token=os.getenv("BOT_TOKEN", ""),
            admins_chat_id=int(os.getenv("ADMINS_CHAT_ID", "0")) or None,
            admin_password_hash=os.getenv("ADMIN_PASSWORD_HASH", ""),
            admin_password_plain=os.getenv("ADMIN_PASSWORD_PLAIN"),
            admin_session_ttl_seconds=int(os.getenv("ADMIN_SESSION_TTL_SECONDS", "3600")),
            admin_max_attempts=int(os.getenv("ADMIN_MAX_ATTEMPTS", "3")),
            admin_lock_minutes=int(os.getenv("ADMIN_LOCK_MINUTES", "10")),
            database_url=os.getenv("DATABASE_URL", ""),
            redis_url=os.getenv("REDIS_URL", "redis://localhost:6379/0"),
            aes256_key_base64=os.getenv("AES256_KEY_BASE64", ""),
            private_channel_id=int(os.getenv("PRIVATE_CHANNEL_ID", "0")) or None,
            invite_max_uses=int(os.getenv("INVITE_MAX_USES", "1")),
            invite_expires_seconds=int(os.getenv("INVITE_EXPIRES_SECONDS", "86400")),
            log_level=os.getenv("LOG_LEVEL", "INFO"),
            superadmin_ids=[int(x) for x in os.getenv("SUPERADMIN_IDS", "").split(",") if x.strip().isdigit()],
        )


settings = Settings.from_env()

