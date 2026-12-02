"""Кнопки, клавиатуры и общие утилиты."""
from datetime import date, datetime
from io import BytesIO

from aiogram import Bot
from aiogram.types import (InlineKeyboardButton, InlineKeyboardMarkup, KeyboardButton, Message,
                           ReplyKeyboardMarkup)

from .config import config

# --- ученик (узбекский) ---
S_REPORT = "📝 Kunlik hisobot"
S_HOMEWORK = "📚 Uy vazifasi"
S_REVIEW = "🔁 Takrorlash"
S_DONE = "✅ Tayyor"
S_CANCEL = "❌ Bekor qilish"
S_NO_LESSON = "🚫 Dars bo'lmadi"
S_SKIP = "⏭ O'tkazib yuborish"
S_TUTOR = "🙋 Tushunmadim"
S_STOP = "❌ Tugatish"

# --- родитель (русский) ---
P_TODAY = "📊 Отчёт за сегодня"
P_WEEK = "📈 Недельная аналитика"
P_TIMETABLE = "🗓 Расписание"
P_ADD = "➕ Добавить ребёнка"
P_KIDS = "👦 Мои дети"
P_ADD_PARENT = "👥 Добавить родителя"

RU_DAYS = ["Понедельник", "Вторник", "Среда", "Четверг", "Пятница", "Суббота", "Воскресенье"]
RU_DAYS_SHORT = ["Пн", "Вт", "Ср", "Чт", "Пт", "Сб", "Вс"]


def _kb(rows: list[list[str]]) -> ReplyKeyboardMarkup:
    return ReplyKeyboardMarkup(keyboard=[[KeyboardButton(text=t) for t in r] for r in rows], resize_keyboard=True)


student_kb = _kb([[S_REPORT], [S_HOMEWORK, S_REVIEW]] + ([[S_TUTOR]] if config.ai_enabled else []))
parent_kb = _kb([[P_TODAY, P_WEEK], [P_TIMETABLE, P_KIDS], [P_ADD, P_ADD_PARENT]])
cancel_kb = _kb([[S_CANCEL]])
topic_kb = _kb([[S_NO_LESSON], [S_CANCEL]])
collect_kb = _kb([[S_DONE], [S_CANCEL]])
skip_kb = _kb([[S_SKIP]])
stop_kb = _kb([[S_STOP]])


def inline(rows: list[list[tuple[str, str]]]) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[[InlineKeyboardButton(text=t, callback_data=d) for t, d in r] for r in rows]
    )


def rating_kb(prefix: str) -> InlineKeyboardMarkup:
    return inline([[(str(i), f"{prefix}:{i}") for i in range(1, 6)]])


def today() -> date:
    return datetime.now(config.tz).date()


async def download(bot: Bot, file_id: str) -> bytes:
    buf = BytesIO()
    await bot.download(file_id, destination=buf)
    return buf.getvalue()


def parse_subjects(text: str) -> list[str]:
    seen, out = set(), []
    for part in text.replace("\n", ",").replace(";", ",").split(","):
        s = part.strip().strip(".").strip()
        if s and s.lower() not in seen:
            seen.add(s.lower())
            out.append(s[:40])
    return out[:12]


async def send_long(bot: Bot, chat_id: int, text: str, reply_markup=None) -> None:
    """Делит длинный текст на части по 4096 символов; кнопки — у последней части."""
    chunks, cur = [], ""
    for line in text.split("\n"):
        if len(cur) + len(line) + 1 > 3900:
            chunks.append(cur)
            cur = ""
        cur += line + "\n"
    if cur.strip():
        chunks.append(cur)
    for i, ch in enumerate(chunks):
        await bot.send_message(chat_id, ch, reply_markup=reply_markup if i == len(chunks) - 1 else None)


async def answer_long(m: Message, text: str, reply_markup=None) -> None:
    await send_long(m.bot, m.chat.id, text, reply_markup)
