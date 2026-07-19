import os
from dataclasses import dataclass
from dotenv import load_dotenv

load_dotenv()


@dataclass(frozen=True)
class Config:
    bot_token: str
    admin_chat_id: int
    db_path: str


def load_config() -> Config:
    token = os.getenv("BOT_TOKEN", "").strip()
    admin_chat_id = os.getenv("ADMIN_CHAT_ID", "").strip()
    # Railway Volume should be mounted to /data.
    db_path = os.getenv("DB_PATH", "/data/activation_bot.db").strip()

    if not token:
        raise RuntimeError("BOT_TOKEN is empty. Add it to Railway Variables or .env")
    if not admin_chat_id:
        raise RuntimeError("ADMIN_CHAT_ID is empty. Add it to Railway Variables or .env")

    return Config(bot_token=token, admin_chat_id=int(admin_chat_id), db_path=db_path)
