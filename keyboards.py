from aiogram.types import InlineKeyboardMarkup, InlineKeyboardButton, ReplyKeyboardMarkup, KeyboardButton


def player_menu() -> ReplyKeyboardMarkup:
    return ReplyKeyboardMarkup(
        keyboard=[
            [KeyboardButton(text="📌 Задание дня"), KeyboardButton(text="✅ Сдать ДЗ")],
            [KeyboardButton(text="🎮 Мой прогресс"), KeyboardButton(text="🏆 Рейтинг")],
            [KeyboardButton(text="🎁 Мои награды")],
        ],
        resize_keyboard=True,
    )


def admin_points_keyboard(user_id: int) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(text="+10", callback_data=f"points:{user_id}:10"),
                InlineKeyboardButton(text="+50", callback_data=f"points:{user_id}:50"),
                InlineKeyboardButton(text="+100", callback_data=f"points:{user_id}:100"),
            ],
            [
                InlineKeyboardButton(text="Профиль", callback_data=f"profile:{user_id}"),
            ],
        ]
    )
