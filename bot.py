"""
Отдельный Telegram-бот на OpenAI API: чат, проекты, голос, создание и редактирование фото.
Запуск: python bot.py  (настройки в файле .env)
"""
import base64
import datetime as dt
import html
import io
import json
import logging
import os
import re
import sqlite3

from dotenv import load_dotenv
from openai import AsyncOpenAI
from telegram import (
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    KeyboardButton,
    KeyboardButtonRequestUsers,
    ReplyKeyboardMarkup,
    Update,
)
from telegram.constants import ChatAction, ParseMode
from telegram.ext import (
    Application,
    CallbackQueryHandler,
    CommandHandler,
    ContextTypes,
    MessageHandler,
    filters,
)

load_dotenv()

TELEGRAM_TOKEN = os.environ["TELEGRAM_TOKEN"]
OPENAI_API_KEY = os.environ["OPENAI_API_KEY"]


def _ids(name: str) -> set[int]:
    return {int(x) for x in re.split(r"[,\s]+", os.getenv(name, "")) if x.strip()}


ALLOWED = _ids("ALLOWED_USER_IDS")
ADMINS = _ids("ADMIN_IDS")  # без лимитов
DAILY_IMAGE_LIMIT = int(os.getenv("DAILY_IMAGE_LIMIT", "15"))
DAILY_MESSAGE_LIMIT = int(os.getenv("DAILY_MESSAGE_LIMIT", "150"))
HISTORY_LIMIT = int(os.getenv("HISTORY_LIMIT", "30"))
DB_PATH = os.getenv("DB_PATH", "bot.db")

MODELS = {
    "gpt-6.2-sol": "GPT-6.2 Sol — умный, оптимальный (по умолчанию)",
    "gpt-6-luna": "GPT-6 Luna — быстрый и самый дешёвый",
    "gpt-6.2-astra": "GPT-6.2 Astra — самый умный, дороже",
}
DEFAULT_MODEL = os.getenv("DEFAULT_MODEL", "gpt-6.2-sol")
IMAGE_MODEL = os.getenv("IMAGE_MODEL", "gpt-image-2.6-flare")
IMAGE_QUALITY = os.getenv("IMAGE_QUALITY", "medium").strip()
IMAGE_SIZE = os.getenv("IMAGE_SIZE", "").strip()
TRANSCRIBE_MODEL = os.getenv("TRANSCRIBE_MODEL", "gpt-transcribe")

BASE_PROMPT = (
    "Ты полезный ассистент в Telegram, пользователь пишет с телефона. "
    "Отвечай на языке пользователя, по делу, короткими абзацами.\n"
    "Ты умеешь создавать и редактировать изображения с помощью функции generate_image. "
    "Вызывай её, когда пользователь просит нарисовать, сгенерировать, создать картинку/фото/"
    "логотип/аватар/постер и т.п., или изменить присланное фото. Пиши подробный промпт "
    "на английском: объект, стиль, свет, композиция, цвета. Если пользователь прислал фото и "
    "просит его изменить — ставь edit_photo=true. Видео ты создавать не умеешь: если просят "
    "видео, честно скажи это и предложи написать сценарий или промпт для видеосервиса."
)

IMAGE_TOOL = {
    "type": "function",
    "name": "generate_image",
    "description": "Создать новое изображение или отредактировать последнее присланное пользователем фото.",
    "parameters": {
        "type": "object",
        "properties": {
            "prompt": {"type": "string", "description": "Подробное описание изображения на английском"},
            "edit_photo": {"type": "boolean", "description": "true — изменить последнее фото пользователя"},
        },
        "required": ["prompt", "edit_photo"],
        "additionalProperties": False,
    },
    "strict": True,
}

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
log = logging.getLogger("bot")
oai = AsyncOpenAI(api_key=OPENAI_API_KEY)

# ---------------------------------------------------------------- база данных
db = sqlite3.connect(DB_PATH, check_same_thread=False)
db.row_factory = sqlite3.Row
db.executescript(
    """
    CREATE TABLE IF NOT EXISTS users (
        user_id INTEGER PRIMARY KEY, active_project INTEGER, model TEXT, awaiting TEXT,
        last_photo BLOB, last_photo_mime TEXT);
    CREATE TABLE IF NOT EXISTS projects (
        id INTEGER PRIMARY KEY AUTOINCREMENT, user_id INTEGER, name TEXT, prompt TEXT DEFAULT '');
    CREATE TABLE IF NOT EXISTS files (
        id INTEGER PRIMARY KEY AUTOINCREMENT, project_id INTEGER, name TEXT, content TEXT);
    CREATE TABLE IF NOT EXISTS messages (
        id INTEGER PRIMARY KEY AUTOINCREMENT, project_id INTEGER, role TEXT, content TEXT);
    CREATE TABLE IF NOT EXISTS usage (
        user_id INTEGER, day TEXT, messages INTEGER DEFAULT 0, images INTEGER DEFAULT 0,
        PRIMARY KEY (user_id, day));
    """
)
db.commit()


def get_user(uid: int) -> sqlite3.Row:
    row = db.execute("SELECT * FROM users WHERE user_id=?", (uid,)).fetchone()
    if row:
        return row
    cur = db.execute("INSERT INTO projects (user_id, name) VALUES (?, ?)", (uid, "Общий"))
    db.execute("INSERT INTO users (user_id, active_project, model) VALUES (?,?,?)",
               (uid, cur.lastrowid, DEFAULT_MODEL))
    db.commit()
    return db.execute("SELECT * FROM users WHERE user_id=?", (uid,)).fetchone()


def set_user(uid: int, **kw):
    get_user(uid)  # создаём запись, если её ещё нет
    for k, v in kw.items():
        db.execute(f"UPDATE users SET {k}=? WHERE user_id=?", (v, uid))
    db.commit()


def active_project(uid: int) -> sqlite3.Row:
    u = get_user(uid)
    p = db.execute("SELECT * FROM projects WHERE id=? AND user_id=?", (u["active_project"], uid)).fetchone()
    if p is None:
        p = db.execute("SELECT * FROM projects WHERE user_id=? ORDER BY id", (uid,)).fetchone()
        if p is None:
            cur = db.execute("INSERT INTO projects (user_id, name) VALUES (?, ?)", (uid, "Общий"))
            db.commit()
            p = db.execute("SELECT * FROM projects WHERE id=?", (cur.lastrowid,)).fetchone()
        set_user(uid, active_project=p["id"])
    return p


# ---------------------------------------------------------------- лимиты
def today() -> str:
    return dt.date.today().isoformat()


def usage(uid: int) -> sqlite3.Row:
    db.execute("INSERT OR IGNORE INTO usage (user_id, day) VALUES (?,?)", (uid, today()))
    return db.execute("SELECT * FROM usage WHERE user_id=? AND day=?", (uid, today())).fetchone()


def bump(uid: int, field: str):
    usage(uid)
    db.execute(f"UPDATE usage SET {field}={field}+1 WHERE user_id=? AND day=?", (uid, today()))
    db.commit()


def over_limit(uid: int, field: str) -> bool:
    if uid in ADMINS:
        return False
    limit = DAILY_IMAGE_LIMIT if field == "images" else DAILY_MESSAGE_LIMIT
    return usage(uid)[field] >= limit


# ---------------------------------------------------------------- доступ
db.execute("CREATE TABLE IF NOT EXISTS allowed_users (user_id INTEGER PRIMARY KEY)")
if "is_owner" not in [r[1] for r in db.execute("PRAGMA table_info(allowed_users)")]:
    db.execute("ALTER TABLE allowed_users ADD COLUMN is_owner INTEGER DEFAULT 0")
    db.execute("UPDATE allowed_users SET is_owner=1 WHERE rowid=(SELECT MIN(rowid) FROM allowed_users)")
if "name" not in [r[1] for r in db.execute("PRAGMA table_info(allowed_users)")]:
    db.execute("ALTER TABLE allowed_users ADD COLUMN name TEXT DEFAULT ''")
db.commit()


def is_owner(uid: int) -> bool:
    if uid in ADMINS:
        return True
    if ADMINS:  # если админ задан в .env — управляет только он
        return False
    return bool(db.execute("SELECT 1 FROM allowed_users WHERE user_id=? AND is_owner=1", (uid,)).fetchone())


async def allowed(update: Update) -> bool:
    uid = update.effective_user.id
    if uid in ALLOWED or uid in ADMINS:
        return True
    if db.execute("SELECT 1 FROM allowed_users WHERE user_id=?", (uid,)).fetchone():
        return True
    # Если админ не задан — первый написавший становится владельцем бота
    if not ALLOWED and not ADMINS and not db.execute("SELECT 1 FROM allowed_users").fetchone():
        db.execute("INSERT INTO allowed_users (user_id, is_owner) VALUES (?, 1)", (uid,))
        db.commit()
        log.info("Владелец бота: %s", uid)
        return True
    msg = update.effective_message
    if msg:
        await msg.reply_text(
            f"⛔ Доступ закрыт.\nВаш Telegram ID: {uid}\n"
            "Отправьте этот ID владельцу бота — он добавит вас командой /add."
        )
    return False


# ---------------------------------------------------------------- форматирование
def md_to_html(text: str) -> str:
    parts = re.split(r"```(?:[\w+-]*)\n?(.*?)```", text, flags=re.S)
    out = []
    for i, part in enumerate(parts):
        if i % 2 == 1:
            out.append(f"<pre>{html.escape(part.rstrip())}</pre>")
            continue
        t = html.escape(part)
        t = re.sub(r"`([^`\n]+)`", r"<code>\1</code>", t)
        t = re.sub(r"\*\*(.+?)\*\*", r"<b>\1</b>", t)
        t = re.sub(r"(?m)^#{1,6}\s+(.+)$", r"<b>\1</b>", t)
        t = re.sub(r"\[([^\]]+)\]\((https?://[^)\s]+)\)", r'<a href="\2">\1</a>', t)
        out.append(t)
    return "".join(out)


def split_text(text: str, limit: int = 3500) -> list[str]:
    chunks, cur = [], ""
    for para in text.split("\n\n"):
        while len(para) > limit:
            chunks.append(para[:limit])
            para = para[limit:]
        if len(cur) + len(para) + 2 > limit and cur:
            chunks.append(cur)
            cur = para
        else:
            cur = f"{cur}\n\n{para}" if cur else para
    if cur:
        chunks.append(cur)
    fixed, carry = [], False
    for c in chunks:
        if carry:
            c = "```\n" + c
        carry = c.count("```") % 2 == 1
        if carry:
            c += "\n```"
        fixed.append(c)
    return fixed


async def send_long(update: Update, text: str):
    msg = update.effective_message
    for chunk in split_text(text):
        try:
            await msg.reply_text(md_to_html(chunk), parse_mode=ParseMode.HTML, disable_web_page_preview=True)
        except Exception:
            await msg.reply_text(chunk, disable_web_page_preview=True)


# ---------------------------------------------------------------- OpenAI
def build_instructions(project: sqlite3.Row) -> str:
    text = BASE_PROMPT
    if project["prompt"]:
        text += f"\n\n<project_instructions>\n{project['prompt']}\n</project_instructions>"
    files = db.execute("SELECT name, content FROM files WHERE project_id=?", (project["id"],)).fetchall()
    if files:
        text += "\n\nФайлы проекта (база знаний):"
        for f in files:
            text += f'\n<document name="{f["name"]}">\n{f["content"]}\n</document>'
    return text


def load_history(project_id: int) -> list[dict]:
    rows = db.execute(
        "SELECT role, content FROM messages WHERE project_id=? ORDER BY id DESC LIMIT ?",
        (project_id, HISTORY_LIMIT),
    ).fetchall()
    hist = [{"role": r["role"], "content": r["content"]} for r in reversed(rows)]
    while hist and hist[0]["role"] != "user":
        hist.pop(0)
    return hist


def save_turn(project_id: int, user_text: str, answer: str):
    db.execute("INSERT INTO messages (project_id, role, content) VALUES (?,?,?)", (project_id, "user", user_text))
    db.execute("INSERT INTO messages (project_id, role, content) VALUES (?,?,?)", (project_id, "assistant", answer))
    db.commit()


async def make_image(update: Update, prompt: str, edit_photo: bool) -> str:
    """Генерирует/редактирует картинку и отправляет её. Возвращает строку для истории."""
    uid = update.effective_user.id
    if over_limit(uid, "images"):
        await update.effective_message.reply_text(
            f"🖼 На сегодня лимит картинок исчерпан ({DAILY_IMAGE_LIMIT}). Завтра можно снова!")
        return "[лимит картинок на сегодня исчерпан]"
    status = await update.effective_message.reply_text("🎨 Рисую, это займёт до минуты…")
    await update.effective_chat.send_action(ChatAction.UPLOAD_PHOTO)
    params = {"model": IMAGE_MODEL, "prompt": prompt}
    if IMAGE_QUALITY:
        params["quality"] = IMAGE_QUALITY
    if IMAGE_SIZE:
        params["size"] = IMAGE_SIZE
    try:
        u = get_user(uid)
        if edit_photo and u["last_photo"]:
            ext = "png" if (u["last_photo_mime"] or "").endswith("png") else "jpeg"
            res = await oai.images.edit(image=(f"photo.{ext}", bytes(u["last_photo"]), f"image/{ext}"), **params)
        else:
            res = await oai.images.generate(**params)
        img = base64.b64decode(res.data[0].b64_json)
    except Exception as e:
        log.exception("Image error")
        await status.edit_text(f"⚠️ Не получилось создать картинку: {e}")
        return "[ошибка при создании картинки]"
    bump(uid, "images")
    left = "∞" if uid in ADMINS else DAILY_IMAGE_LIMIT - usage(uid)["images"]
    await update.effective_message.reply_photo(io.BytesIO(img))
    await update.effective_message.reply_document(
        io.BytesIO(img), filename="image.png", caption=f"Оригинал в полном качестве · осталось сегодня: {left}")
    try:
        await status.delete()
    except Exception:
        pass
    return f"[создано изображение по промпту: {prompt}]"


async def ask_ai(update: Update, user_content: list[dict], history_text: str):
    uid = update.effective_user.id
    if over_limit(uid, "messages"):
        await update.effective_message.reply_text("💬 На сегодня лимит сообщений исчерпан. До завтра!")
        return
    project = active_project(uid)
    model = get_user(uid)["model"] or DEFAULT_MODEL
    inputs = load_history(project["id"]) + [{"role": "user", "content": user_content}]
    await update.effective_chat.send_action(ChatAction.TYPING)
    try:
        resp = await oai.responses.create(
            model=model, instructions=build_instructions(project), input=inputs, tools=[IMAGE_TOOL])
    except Exception as e:
        log.exception("OpenAI error")
        await update.effective_message.reply_text(f"⚠️ Ошибка OpenAI: {e}")
        return
    bump(uid, "messages")

    answer_parts = []
    text = (resp.output_text or "").strip()
    if text:
        await send_long(update, text)
        answer_parts.append(text)
    for item in resp.output:
        if getattr(item, "type", "") == "function_call" and item.name == "generate_image":
            try:
                args = json.loads(item.arguments)
            except Exception:
                args = {"prompt": history_text, "edit_photo": False}
            answer_parts.append(await make_image(update, args.get("prompt", history_text),
                                                 bool(args.get("edit_photo"))))
    if not answer_parts:
        await update.effective_message.reply_text("(пустой ответ, попробуйте переформулировать)")
        return
    save_turn(project["id"], history_text, "\n".join(answer_parts))


async def transcribe(data: bytes, filename: str) -> str:
    res = await oai.audio.transcriptions.create(model=TRANSCRIBE_MODEL, file=(filename, data))
    return (res.text or "").strip()


# ---------------------------------------------------------------- команды
HELP = (
    "👋 Привет! Я твой AI-помощник.\n\n"
    "🎨 <b>Картинки:</b> просто напиши «нарисуй…» или «сделай логотип…».\n"
    "🖼 <b>Изменить фото:</b> пришли фото с подписью, например «сделай в стиле аниме».\n"
    "🎤 <b>Голос:</b> можно говорить голосовыми.\n"
    "📄 <b>Файлы:</b> пришли PDF/TXT — он сохранится в проект.\n\n"
    "<b>Команды</b>\n"
    "/new — новый чат\n"
    "/projects — проекты\n"
    "/newproject Название — создать проект\n"
    "/prompt — инструкции проекта\n"
    "/files — файлы проекта\n"
    "/model — выбрать модель\n"
    "/status — лимиты и настройки\n"
    "/myid — мой Telegram ID\n\n"
    "Кнопки меню внизу экрана 👇"
)


async def cmd_start(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    if not await allowed(update):
        return
    get_user(update.effective_user.id)
    await update.message.reply_text(HELP, parse_mode=ParseMode.HTML,
                                    reply_markup=main_menu(update.effective_user.id))


async def cmd_status(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    if not await allowed(update):
        return
    uid = update.effective_user.id
    p = active_project(uid)
    us = usage(uid)
    lim_i = "∞" if uid in ADMINS else DAILY_IMAGE_LIMIT
    lim_m = "∞" if uid in ADMINS else DAILY_MESSAGE_LIMIT
    nfiles = db.execute("SELECT COUNT(*) FROM files WHERE project_id=?", (p["id"],)).fetchone()[0]
    await update.message.reply_text(
        f"📁 Проект: {p['name']}\n🧠 Модель: {get_user(uid)['model']}\n"
        f"📄 Файлов: {nfiles} · 📝 Инструкции: {'есть' if p['prompt'] else 'нет'}\n\n"
        f"Сегодня:\n🖼 Картинок: {us['images']} из {lim_i}\n💬 Сообщений: {us['messages']} из {lim_m}"
    )


async def cmd_new(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    if not await allowed(update):
        return
    uid = update.effective_user.id
    p = active_project(uid)
    db.execute("DELETE FROM messages WHERE project_id=?", (p["id"],))
    db.commit()
    set_user(uid, last_photo=None, last_photo_mime=None)
    await update.message.reply_text(f"🆕 Новый чат в проекте «{p['name']}».")


def projects_keyboard(uid: int) -> InlineKeyboardMarkup:
    active = active_project(uid)["id"]
    rows = [
        [InlineKeyboardButton(("✅ " if p["id"] == active else "📁 ") + p["name"], callback_data=f"proj:{p['id']}")]
        for p in db.execute("SELECT * FROM projects WHERE user_id=? ORDER BY id", (uid,))
    ]
    rows.append([InlineKeyboardButton("➕ Новый проект", callback_data="newproj")])
    return InlineKeyboardMarkup(rows)


async def cmd_projects(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    if not await allowed(update):
        return
    await update.message.reply_text("Проекты:", reply_markup=projects_keyboard(update.effective_user.id))


async def create_project(update: Update, uid: int, name: str):
    name = name.strip()[:60]
    cur = db.execute("INSERT INTO projects (user_id, name) VALUES (?,?)", (uid, name))
    set_user(uid, active_project=cur.lastrowid, awaiting=None)
    await update.effective_message.reply_text(
        f"✅ Проект «{name}» создан и выбран.\nИнструкции: /prompt · Файлы: просто пришли документ.")


async def cmd_newproject(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    if not await allowed(update):
        return
    uid = update.effective_user.id
    get_user(uid)
    if ctx.args:
        await create_project(update, uid, " ".join(ctx.args))
    else:
        set_user(uid, awaiting="project_name")
        await update.message.reply_text("Как назвать проект? Напиши название (или /cancel).")


async def cmd_rename(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    if not await allowed(update):
        return
    if not ctx.args:
        await update.message.reply_text("Использование: /rename Новое название")
        return
    p = active_project(update.effective_user.id)
    db.execute("UPDATE projects SET name=? WHERE id=?", (" ".join(ctx.args)[:60], p["id"]))
    db.commit()
    await update.message.reply_text("✏️ Переименовано.")


async def cmd_deleteproject(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    if not await allowed(update):
        return
    p = active_project(update.effective_user.id)
    kb = InlineKeyboardMarkup([[
        InlineKeyboardButton("🗑 Да, удалить", callback_data=f"delproj:{p['id']}"),
        InlineKeyboardButton("Отмена", callback_data="noop"),
    ]])
    await update.message.reply_text(f"Удалить проект «{p['name']}» вместе с историей и файлами?", reply_markup=kb)


async def cmd_prompt(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    if not await allowed(update):
        return
    uid = update.effective_user.id
    p = active_project(uid)
    text = update.message.text.partition(" ")[2].strip()
    if text:
        db.execute("UPDATE projects SET prompt=? WHERE id=?", (text, p["id"]))
        db.commit()
        await update.message.reply_text(f"📝 Инструкции проекта «{p['name']}» сохранены.")
        return
    set_user(uid, awaiting="prompt")
    kb = InlineKeyboardMarkup([[InlineKeyboardButton("🧹 Очистить", callback_data="clearprompt")]])
    await update.message.reply_text(
        f"Инструкции проекта «{p['name']}»:\n\n{(p['prompt'] or '(пусто)')[:3000]}\n\n"
        "Пришли новый текст (можно голосом 🎤) или /cancel.", reply_markup=kb)


async def cmd_files(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    if not await allowed(update):
        return
    p = active_project(update.effective_user.id)
    files = db.execute("SELECT id, name FROM files WHERE project_id=?", (p["id"],)).fetchall()
    if not files:
        await update.message.reply_text("В проекте нет файлов. Пришли PDF или текстовый файл.")
        return
    kb = InlineKeyboardMarkup([[InlineKeyboardButton(f"🗑 {f['name']}", callback_data=f"delfile:{f['id']}")]
                               for f in files])
    await update.message.reply_text("Файлы проекта (нажми, чтобы удалить):", reply_markup=kb)


async def cmd_model(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    if not await allowed(update):
        return
    cur = get_user(update.effective_user.id)["model"]
    kb = InlineKeyboardMarkup([[InlineKeyboardButton(("✅ " if m == cur else "") + d, callback_data=f"model:{m}")]
                               for m, d in MODELS.items()])
    await update.message.reply_text("Выбери модель:", reply_markup=kb)


async def cmd_cancel(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    if not await allowed(update):
        return
    set_user(update.effective_user.id, awaiting=None)
    await update.message.reply_text("Отменено.")


# ---------------------------------------------------------------- меню и клиенты
BTN_NEW, BTN_PROJECTS, BTN_MODEL, BTN_STATUS = "🆕 Новый чат", "📁 Проекты", "🧠 Модель", "📊 Лимиты"
BTN_CLIENTS, BTN_ADD = "👥 Клиенты", "➕ Добавить клиента"
BTN_CANCEL = "❌ Отмена"


def main_menu(uid: int) -> ReplyKeyboardMarkup:
    rows = [[BTN_NEW, BTN_PROJECTS], [BTN_MODEL, BTN_STATUS]]
    if is_owner(uid):
        rows.append([BTN_CLIENTS, BTN_ADD])
    return ReplyKeyboardMarkup(rows, resize_keyboard=True, is_persistent=True)


def client_name(user) -> str:
    parts = [getattr(user, "first_name", None), getattr(user, "last_name", None)]
    name = " ".join(p for p in parts if p)
    if getattr(user, "username", None):
        name += f" (@{user.username})"
    return name.strip()


async def add_clients(update: Update, ctx: ContextTypes.DEFAULT_TYPE, people: list[tuple[int, str]]):
    uid = update.effective_user.id
    for cid, name in people:
        db.execute("INSERT OR IGNORE INTO allowed_users (user_id, is_owner, name) VALUES (?, 0, ?)", (cid, name))
        if name:
            db.execute("UPDATE allowed_users SET name=? WHERE user_id=?", (name, cid))
    db.commit()
    set_user(uid, awaiting=None)
    names = ", ".join(f"{n or 'без имени'} ({c})" for c, n in people)
    await update.effective_message.reply_text(f"✅ Доступ открыт: {names}", reply_markup=main_menu(uid))
    for cid, _ in people:
        try:
            await ctx.bot.send_message(cid, "✅ Вам открыли доступ к AI-боту! Напишите /start")
        except Exception:
            pass  # человек ещё не писал боту — увидит доступ, когда напишет /start


async def show_clients(update: Update):
    rows = db.execute("SELECT user_id, name FROM allowed_users WHERE is_owner=0 ORDER BY rowid").fetchall()
    if not rows:
        await update.effective_message.reply_text(
            f"Клиентов пока нет. Нажмите «{BTN_ADD}».", reply_markup=main_menu(update.effective_user.id))
        return
    lines, kb = ["👥 <b>Клиенты</b> (сегодня: сообщений / картинок)\n"], []
    for r in rows:
        us = db.execute("SELECT messages, images FROM usage WHERE user_id=? AND day=?",
                        (r["user_id"], today())).fetchone()
        m, i = (us["messages"], us["images"]) if us else (0, 0)
        name = html.escape(r["name"] or "без имени")
        lines.append(f"👤 {name} · <code>{r['user_id']}</code> · 💬{m} 🖼{i}")
        kb.append([InlineKeyboardButton(f"❌ Убрать {r['name'] or r['user_id']}"[:60],
                                        callback_data=f"rmclient:{r['user_id']}")])
    await update.effective_message.reply_text("\n".join(lines), parse_mode=ParseMode.HTML,
                                              reply_markup=InlineKeyboardMarkup(kb))


async def start_add_client(update: Update):
    uid = update.effective_user.id
    set_user(uid, awaiting="add_client")
    kb = ReplyKeyboardMarkup(
        [[KeyboardButton("📇 Выбрать из контактов", request_users=KeyboardButtonRequestUsers(
            request_id=1, user_is_bot=False, max_quantity=10, request_name=True, request_username=True))],
         [BTN_CANCEL]],
        resize_keyboard=True, one_time_keyboard=True)
    await update.effective_message.reply_text(
        "Как добавить клиента:\n\n"
        "📇 Нажмите «Выбрать из контактов» и выберите человека\n"
        "— или —\n"
        "🔢 Пришлите его ID цифрами (человек узнает ID, написав боту /myid).\n"
        "Можно сразу ID и имя: <code>123456789 Син</code>",
        parse_mode=ParseMode.HTML, reply_markup=kb)


async def on_users_shared(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    if not await allowed(update) or not is_owner(update.effective_user.id):
        return
    people = [(u.user_id, client_name(u)) for u in update.message.users_shared.users]
    await add_clients(update, ctx, people)


async def cmd_myid(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text(f"Ваш Telegram ID: {update.effective_user.id}")


async def cmd_add(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    if not await allowed(update):
        return
    if not is_owner(update.effective_user.id):
        await update.message.reply_text("Добавлять клиентов может только админ.")
        return
    if ctx.args and ctx.args[0].isdigit():
        await add_clients(update, ctx, [(int(ctx.args[0]), " ".join(ctx.args[1:]))])
    else:
        await start_add_client(update)


async def cmd_users(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    if not await allowed(update):
        return
    if is_owner(update.effective_user.id):
        await show_clients(update)


async def on_button(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    if not await allowed(update):
        return
    q = update.callback_query
    uid = q.from_user.id
    data = q.data
    await q.answer()
    if data.startswith("proj:"):
        pid = int(data[5:])
        p = db.execute("SELECT * FROM projects WHERE id=? AND user_id=?", (pid, uid)).fetchone()
        if p:
            set_user(uid, active_project=pid)
            await q.edit_message_text(f"📁 Выбран проект «{p['name']}».")
    elif data == "newproj":
        set_user(uid, awaiting="project_name")
        await q.edit_message_text("Как назвать проект? Напиши название (или /cancel).")
    elif data.startswith("delproj:"):
        pid = int(data[8:])
        if db.execute("SELECT 1 FROM projects WHERE id=? AND user_id=?", (pid, uid)).fetchone():
            for t in ("messages", "files"):
                db.execute(f"DELETE FROM {t} WHERE project_id=?", (pid,))
            db.execute("DELETE FROM projects WHERE id=?", (pid,))
            db.commit()
            await q.edit_message_text(f"🗑 Удалено. Текущий проект: «{active_project(uid)['name']}».")
    elif data.startswith("delfile:"):
        db.execute("DELETE FROM files WHERE id=? AND project_id IN (SELECT id FROM projects WHERE user_id=?)",
                   (int(data[8:]), uid))
        db.commit()
        await q.edit_message_text("🗑 Файл удалён.")
    elif data.startswith("model:"):
        m = data[6:]
        if m in MODELS:
            set_user(uid, model=m)
            await q.edit_message_text(f"🧠 Модель: {MODELS[m]}")
    elif data == "clearprompt":
        p = active_project(uid)
        db.execute("UPDATE projects SET prompt='' WHERE id=?", (p["id"],))
        db.commit()
        set_user(uid, awaiting=None)
        await q.edit_message_text("🧹 Инструкции очищены.")
    elif data.startswith("rmclient:") and is_owner(uid):
        cid = int(data[9:])
        db.execute("DELETE FROM allowed_users WHERE user_id=? AND is_owner=0", (cid,))
        db.commit()
        await q.edit_message_text(f"🚫 Доступ закрыт для {cid}.")
    elif data == "noop":
        await q.edit_message_text("Отменено.")


# ---------------------------------------------------------------- сообщения
async def handle_text_input(update: Update, text: str, prefix: str = ""):
    uid = update.effective_user.id
    u = get_user(uid)
    if u["awaiting"] == "project_name":
        await create_project(update, uid, text)
        return
    if u["awaiting"] == "prompt":
        p = active_project(uid)
        db.execute("UPDATE projects SET prompt=? WHERE id=?", (text, p["id"]))
        db.commit()
        set_user(uid, awaiting=None)
        await update.effective_message.reply_text(f"📝 Инструкции проекта «{p['name']}» сохранены.")
        return
    await ask_ai(update, [{"type": "input_text", "text": text}], prefix + text)


async def on_text(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    if not await allowed(update):
        return
    t = update.message.text.strip()
    uid = update.effective_user.id
    if t == BTN_CANCEL:
        set_user(uid, awaiting=None)
        await update.message.reply_text("Отменено.", reply_markup=main_menu(uid))
        return
    if t == BTN_NEW:
        return await cmd_new(update, ctx)
    if t == BTN_PROJECTS:
        return await cmd_projects(update, ctx)
    if t == BTN_MODEL:
        return await cmd_model(update, ctx)
    if t == BTN_STATUS:
        return await cmd_status(update, ctx)
    if is_owner(uid):
        if t == BTN_CLIENTS:
            return await show_clients(update)
        if t == BTN_ADD:
            return await start_add_client(update)
        if get_user(uid)["awaiting"] == "add_client":
            m = re.match(r"^(\d{5,15})\s*(.*)$", t)
            if m:
                return await add_clients(update, ctx, [(int(m.group(1)), m.group(2).strip())])
            await update.message.reply_text("Пришлите ID цифрами (например 123456789) или нажмите «❌ Отмена».")
            return
    await handle_text_input(update, t)


async def on_voice(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    if not await allowed(update):
        return
    m = update.message
    media = m.voice or m.audio or m.video_note
    await update.effective_chat.send_action(ChatAction.TYPING)
    try:
        data = bytes(await (await media.get_file()).download_as_bytearray())
        name = "voice.ogg" if m.voice else ("note.mp4" if m.video_note else (m.audio.file_name or "audio.mp3"))
        text = await transcribe(data, name)
    except Exception as e:
        log.exception("Transcribe error")
        await m.reply_text(f"⚠️ Не удалось распознать голос: {e}")
        return
    if not text:
        await m.reply_text("🤷 Не расслышал, попробуй ещё раз.")
        return
    await m.reply_text(f"🎤 <i>{html.escape(text)}</i>", parse_mode=ParseMode.HTML)
    await handle_text_input(update, text, "[голосовое] ")


async def on_photo(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    if not await allowed(update):
        return
    m = update.message
    if m.photo:
        f, mime = await m.photo[-1].get_file(), "image/jpeg"
    else:
        f, mime = await m.document.get_file(), m.document.mime_type
    data = bytes(await f.download_as_bytearray())
    set_user(update.effective_user.id, last_photo=data, last_photo_mime=mime)
    caption = m.caption or "Что на этом фото? Коротко опиши и спроси, что с ним сделать."
    content = [
        {"type": "input_image", "image_url": f"data:{mime};base64,{base64.b64encode(data).decode()}"},
        {"type": "input_text", "text": "[Пользователь прислал фото — его можно изменить через generate_image "
                                       "с edit_photo=true]\n" + caption},
    ]
    await ask_ai(update, content, f"[прислал фото] {caption}")


TEXT_EXT = (".txt", ".md", ".csv", ".json", ".py", ".js", ".html", ".xml", ".yaml", ".yml", ".log", ".sql")


async def on_document(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    if not await allowed(update):
        return
    m = update.message
    doc = m.document
    name = doc.file_name or "file"
    if (doc.mime_type or "").startswith("image/"):
        await on_photo(update, ctx)
        return
    if doc.file_size and doc.file_size > 20_000_000:
        await m.reply_text("Файл больше 20 МБ — Telegram не даёт боту его скачать.")
        return
    data = bytes(await (await doc.get_file()).download_as_bytearray())
    try:
        if name.lower().endswith(".pdf"):
            from pypdf import PdfReader
            text = "\n\n".join((pg.extract_text() or "") for pg in PdfReader(io.BytesIO(data)).pages)
        elif name.lower().endswith(TEXT_EXT) or (doc.mime_type or "").startswith("text/"):
            text = data.decode("utf-8", errors="replace")
        else:
            await m.reply_text("Этот формат пока не поддерживается. Пришли PDF или текстовый файл.")
            return
    except Exception as e:
        await m.reply_text(f"⚠️ Не удалось прочитать файл: {e}")
        return
    text = text.strip()
    if not text:
        await m.reply_text("В файле не нашлось текста.")
        return
    if m.caption:
        prompt = f'<document name="{name}">\n{text[:150_000]}\n</document>\n\n{m.caption}'
        await ask_ai(update, [{"type": "input_text", "text": prompt}], f"[файл {name}] {m.caption}")
        return
    p = active_project(update.effective_user.id)
    db.execute("INSERT INTO files (project_id, name, content) VALUES (?,?,?)", (p["id"], name, text[:300_000]))
    db.commit()
    await m.reply_text(f"📄 «{name}» добавлен в проект «{p['name']}».\n"
                       "Чтобы просто спросить про файл без сохранения — пришли его с подписью.")


# ---------------------------------------------------------------- запуск
async def post_init(app: Application):
    await app.bot.set_my_commands([
        ("new", "Новый чат"), ("projects", "Проекты"), ("newproject", "Создать проект"),
        ("prompt", "Инструкции проекта"), ("files", "Файлы проекта"), ("model", "Модель"),
        ("status", "Лимиты и настройки"), ("cancel", "Отмена"),
    ])


def main():
    app = Application.builder().token(TELEGRAM_TOKEN).post_init(post_init).build()
    app.add_handler(CommandHandler(["start", "help"], cmd_start))
    app.add_handler(CommandHandler("status", cmd_status))
    app.add_handler(CommandHandler("new", cmd_new))
    app.add_handler(CommandHandler("projects", cmd_projects))
    app.add_handler(CommandHandler("newproject", cmd_newproject))
    app.add_handler(CommandHandler("rename", cmd_rename))
    app.add_handler(CommandHandler("deleteproject", cmd_deleteproject))
    app.add_handler(CommandHandler("prompt", cmd_prompt))
    app.add_handler(CommandHandler("files", cmd_files))
    app.add_handler(CommandHandler("model", cmd_model))
    app.add_handler(CommandHandler("cancel", cmd_cancel))
    app.add_handler(CommandHandler("myid", cmd_myid))
    app.add_handler(CommandHandler("add", cmd_add))
    app.add_handler(CommandHandler("clients", cmd_users))
    app.add_handler(MessageHandler(filters.StatusUpdate.USERS_SHARED, on_users_shared))
    app.add_handler(CommandHandler("users", cmd_users))
    app.add_handler(CallbackQueryHandler(on_button))
    app.add_handler(MessageHandler(filters.VOICE | filters.AUDIO | filters.VIDEO_NOTE, on_voice))
    app.add_handler(MessageHandler(filters.PHOTO, on_photo))
    app.add_handler(MessageHandler(filters.Document.ALL, on_document))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, on_text))
    log.info("Бот запущен")
    app.run_polling()


if __name__ == "__main__":
    main()
