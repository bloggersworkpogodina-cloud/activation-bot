import asyncio
import os
import textwrap
from pathlib import Path

from aiogram import Bot, Dispatcher, F, Router
from aiogram.enums import ParseMode
from aiogram.filters import CommandStart, Command
from aiogram.types import Message, CallbackQuery, FSInputFile
from PIL import Image, ImageDraw, ImageFont

from config import load_config
from database import Database
from keyboards import player_menu, admin_points_keyboard

config = load_config()
db = Database(config.db_path)
bot = Bot(token=config.bot_token, parse_mode=ParseMode.HTML)
dp = Dispatcher()
router = Router()
dp.include_router(router)

CARDS_DIR = Path("cards")
CARDS_DIR.mkdir(exist_ok=True)


def safe_name(message: Message) -> str:
    full = message.from_user.full_name if message.from_user else "Игрок"
    username = message.from_user.username if message.from_user else None
    return f"{full} (@{username})" if username else full


def get_font(size: int, bold: bool = False):
    candidates = [
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf" if bold else "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
        "/System/Library/Fonts/Supplemental/Arial.ttf",
    ]
    for path in candidates:
        if os.path.exists(path):
            return ImageFont.truetype(path, size)
    return ImageFont.load_default()


def make_points_card(player: dict, delta: int, reason: str = "") -> Path:
    width, height = 1080, 1080
    img = Image.new("RGB", (width, height), "#F5EEE4")
    draw = ImageDraw.Draw(img)

    # Decorative soft shapes
    draw.ellipse((-180, -130, 420, 420), fill="#E7C49B")
    draw.ellipse((720, 690, 1230, 1200), fill="#D8A66F")
    draw.rounded_rectangle((90, 120, 990, 960), radius=56, fill="#FFF9F1", outline="#2D241D", width=4)

    title_font = get_font(72, True)
    big_font = get_font(160, True)
    text_font = get_font(42, False)
    small_font = get_font(34, False)

    draw.text((140, 190), "ACTIVATION", fill="#2D241D", font=title_font)
    draw.text((140, 340), f"+{delta}", fill="#2D241D", font=big_font)
    draw.text((140, 520), "баллов", fill="#2D241D", font=title_font)

    name = player.get("full_name") or "Игрок"
    reason_text = reason or "Задание засчитано"
    wrapped_reason = textwrap.fill(reason_text, 28)

    draw.text((140, 665), name[:32], fill="#2D241D", font=text_font)
    draw.text((140, 730), wrapped_reason[:90], fill="#5B4A3C", font=small_font)

    total = player.get("points", 0)
    level = player.get("level", "Start")
    draw.rounded_rectangle((140, 835, 940, 905), radius=28, fill="#2D241D")
    draw.text((180, 850), f"Всего: {total}  •  Уровень: {level}", fill="#FFF9F1", font=small_font)

    path = CARDS_DIR / f"points_{player['user_id']}_{delta}.png"
    img.save(path)
    return path


async def ensure_player_thread(message: Message) -> dict:
    user = message.from_user
    player = db.get_player(user.id)
    full_name = safe_name(message)
    db.upsert_player(user.id, user.username, user.first_name, full_name)
    player = db.get_player(user.id)

    if not player.get("thread_id"):
        topic_title = f"{user.first_name or 'Игрок'} | {user.id}"
        topic = await bot.create_forum_topic(chat_id=config.admin_chat_id, name=topic_title[:128])
        db.set_thread(user.id, topic.message_thread_id)
        player = db.get_player(user.id)
        await bot.send_message(
            config.admin_chat_id,
            f"🆕 Новый игрок\n<b>{full_name}</b>\nID: <code>{user.id}</code>",
            message_thread_id=topic.message_thread_id,
        )
    return player


@router.message(CommandStart())
async def start(message: Message):
    player = await ensure_player_thread(message)
    await message.answer(
        "Добро пожаловать в ACTIVATION 🎮\n\n"
        "Здесь будут задания, баллы, рейтинг, секретные миссии и твой прогресс.",
        reply_markup=player_menu(),
    )
    await bot.send_message(
        config.admin_chat_id,
        "✅ Игрок запустил бота / обновил регистрацию",
        message_thread_id=player["thread_id"],
    )


@router.message(F.chat.type == "private", F.text == "🎮 Мой прогресс")
async def progress(message: Message):
    player = await ensure_player_thread(message)
    await message.answer(
        f"🎮 <b>Твой прогресс</b>\n\n"
        f"Баллы: <b>{player['points']}</b>\n"
        f"Уровень: <b>{player['level']}</b>"
    )


@router.message(F.chat.type == "private", F.text == "🏆 Рейтинг")
async def rating(message: Message):
    top = db.top_players(10)
    if not top:
        await message.answer("Рейтинг пока пустой.")
        return
    lines = ["🏆 <b>Рейтинг ACTIVATION</b>\n"]
    for i, p in enumerate(top, start=1):
        lines.append(f"{i}. {p['full_name']} — {p['points']} баллов")
    await message.answer("\n".join(lines))


@router.message(F.chat.type == "private", F.text == "📌 Задание дня")
async def daily_task(message: Message):
    await ensure_player_thread(message)
    await message.answer(
        "📌 <b>Задание дня</b>\n\n"
        "Пока задания добавляются вручную. Напиши сюда выполненное ДЗ или нажми «✅ Сдать ДЗ»."
    )


@router.message(F.chat.type == "private", F.text == "✅ Сдать ДЗ")
async def submit_homework_hint(message: Message):
    await ensure_player_thread(message)
    await message.answer("Пришли сюда текст, ссылку, скрин или файл с выполненным заданием. Я передам его на проверку.")


@router.message(F.chat.type == "private", F.text == "🎁 Мои награды")
async def awards(message: Message):
    player = await ensure_player_thread(message)
    await message.answer(f"🎁 Награды скоро появятся. Сейчас твой уровень: <b>{player['level']}</b>.")


@router.message(F.chat.type == "private")
async def private_to_admin_thread(message: Message):
    player = await ensure_player_thread(message)
    header = (
        f"📩 Сообщение от игрока\n"
        f"<b>{player['full_name']}</b>\n"
        f"Баллы: <b>{player['points']}</b> | Уровень: <b>{player['level']}</b>"
    )
    await bot.send_message(config.admin_chat_id, header, message_thread_id=player["thread_id"])
    await bot.copy_message(
        chat_id=config.admin_chat_id,
        from_chat_id=message.chat.id,
        message_id=message.message_id,
        message_thread_id=player["thread_id"],
        reply_markup=admin_points_keyboard(player["user_id"]),
    )
    await message.answer("Приняла ✅ Передала на проверку.")


@router.callback_query(F.data.startswith("points:"))
async def add_points_callback(callback: CallbackQuery):
    _, user_id_str, delta_str = callback.data.split(":")
    user_id = int(user_id_str)
    delta = int(delta_str)
    player = db.add_points(user_id, delta, "Начислено админом")

    card_path = make_points_card(player, delta, "Задание засчитано")
    await bot.send_photo(user_id, FSInputFile(card_path), caption=f"🔥 +{delta} баллов! Всего: {player['points']}.")
    await callback.message.answer(f"✅ Начислено +{delta}. Теперь у игрока {player['points']} баллов.")
    await callback.answer("Баллы начислены")


@router.callback_query(F.data.startswith("profile:"))
async def profile_callback(callback: CallbackQuery):
    _, user_id_str = callback.data.split(":")
    player = db.get_player(int(user_id_str))
    if not player:
        await callback.answer("Игрок не найден", show_alert=True)
        return
    await callback.message.answer(
        f"👤 <b>{player['full_name']}</b>\n"
        f"Username: @{player['username'] or 'нет'}\n"
        f"Баллы: <b>{player['points']}</b>\n"
        f"Уровень: <b>{player['level']}</b>\n"
        f"ID: <code>{player['user_id']}</code>"
    )
    await callback.answer()


@router.message(F.chat.id == config.admin_chat_id, Command("points"))
async def admin_points_command(message: Message):
    player = db.get_player_by_thread(message.message_thread_id)
    if not player:
        await message.reply("Не нашла игрока для этой ветки.")
        return
    parts = (message.text or "").split(maxsplit=2)
    if len(parts) < 2 or not parts[1].lstrip("+-").isdigit():
        await message.reply("Формат: /points 100 комментарий")
        return
    delta = int(parts[1])
    reason = parts[2] if len(parts) > 2 else "Бонус"
    updated = db.add_points(player["user_id"], delta, reason)
    if delta > 0:
        card_path = make_points_card(updated, delta, reason)
        await bot.send_photo(player["user_id"], FSInputFile(card_path), caption=f"🔥 +{delta} баллов! Всего: {updated['points']}.")
    else:
        await bot.send_message(player["user_id"], f"Баллы обновлены: {delta}. Всего: {updated['points']}.")
    await message.reply(f"✅ Готово. Всего у игрока: {updated['points']}.")


@router.message(F.chat.id == config.admin_chat_id, Command("secret"))
async def admin_secret_command(message: Message):
    player = db.get_player_by_thread(message.message_thread_id)
    if not player:
        await message.reply("Не нашла игрока для этой ветки.")
        return
    parts = (message.text or "").split(maxsplit=2)
    if len(parts) < 3 or not parts[1].isdigit():
        await message.reply("Формат: /secret 100 текст секретного задания")
        return
    points = int(parts[1])
    text = parts[2]
    db.add_secret_task(player["user_id"], points, text)
    await bot.send_message(
        player["user_id"],
        f"🎁 <b>Секретное задание</b>\n\n{text}\n\nНаграда: <b>+{points} баллов</b>"
    )
    await message.reply("🎁 Секретное задание отправлено игроку.")


@router.message(F.chat.id == config.admin_chat_id)
async def admin_thread_to_player(message: Message):
    # Любой обычный ответ в личной ветке улетает игроку.
    if not message.message_thread_id:
        return
    player = db.get_player_by_thread(message.message_thread_id)
    if not player:
        return
    if message.text and message.text.startswith("/"):
        return
    await bot.copy_message(
        chat_id=player["user_id"],
        from_chat_id=message.chat.id,
        message_id=message.message_id,
    )


async def main():
    await dp.start_polling(bot)


if __name__ == "__main__":
    asyncio.run(main())
