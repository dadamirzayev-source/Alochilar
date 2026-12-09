"""
Telegram-бот на OpenAI API: чат, проекты, голос, создание и редактирование фото,
три языка (uz/ru/en), админ-панель «Клиенты».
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

import english
from strings import LANG_NAMES_FOR_AI, LANGS, MENU_ACTIONS, MODEL_DESC, T

load_dotenv()

TELEGRAM_TOKEN = os.environ["TELEGRAM_TOKEN"]
OPENAI_API_KEY = os.environ["OPENAI_API_KEY"]


def _ids(name: str) -> set[int]:
    return {int(x) for x in re.split(r"[,\s]+", os.getenv(name, "")) if x.strip()}


ALLOWED = _ids("ALLOWED_USER_IDS")
ADMINS = _ids("ADMIN_IDS")  # без лимитов, управляют клиентами
DAILY_IMAGE_LIMIT = int(os.getenv("DAILY_IMAGE_LIMIT", "15"))
DAILY_MESSAGE_LIMIT = int(os.getenv("DAILY_MESSAGE_LIMIT", "150"))
HISTORY_LIMIT = int(os.getenv("HISTORY_LIMIT", "30"))
DB_PATH = os.getenv("DB_PATH", "bot.db")

DEFAULT_MODEL = os.getenv("DEFAULT_MODEL", "gpt-6.2-sol")
IMAGE_MODEL = os.getenv("IMAGE_MODEL", "gpt-image-2.6-flare")
IMAGE_QUALITY = os.getenv("IMAGE_QUALITY", "medium").strip()
IMAGE_SIZE = os.getenv("IMAGE_SIZE", "").strip()
TRANSCRIBE_MODEL = os.getenv("TRANSCRIBE_MODEL", "gpt-transcribe")
TTS_MODEL = os.getenv("TTS_MODEL", "gpt-4o-mini-tts")
TTS_VOICE = os.getenv("TTS_VOICE", "coral")
DAILY_VOICE_LIMIT = int(os.getenv("DAILY_VOICE_LIMIT", "50"))

BASE_PROMPT = (
    "You are a helpful assistant in Telegram; the user is usually on a phone. "
    "Be concise, use short paragraphs.\n"
    "Reply in {lang} unless the user clearly writes in another language — then reply in theirs.\n"
    "You can create and edit images with the generate_image function. Call it when the user asks to "
    "draw/generate/create a picture, photo, logo, avatar, poster etc., or to change a photo they sent. "
    "Write a detailed prompt in English: subject, style, lighting, composition, colors. If the user sent "
    "a photo and wants it changed, set edit_photo=true. You cannot create videos: if asked, say so honestly "
    "and offer to write a script or a prompt for a video service."
)

IMAGE_TOOL = {
    "type": "function",
    "name": "generate_image",
    "description": "Create a new image or edit the last photo the user sent.",
    "parameters": {
        "type": "object",
        "properties": {
            "prompt": {"type": "string", "description": "Detailed image description in English"},
            "edit_photo": {"type": "boolean", "description": "true to edit the user's last photo"},
        },
        "required": ["prompt", "edit_photo"],
        "additionalProperties": False,
    },
    "strict": True,
}

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
log = logging.getLogger("bot")
oai = AsyncOpenAI(api_key=OPENAI_API_KEY)
english.init(oai, ADMINS, lambda uid: lang_of(uid))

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
    CREATE TABLE IF NOT EXISTS allowed_users (user_id INTEGER PRIMARY KEY);
    """
)


def _add_column(table: str, col: str, decl: str):
    if col not in [r[1] for r in db.execute(f"PRAGMA table_info({table})")]:
        db.execute(f"ALTER TABLE {table} ADD COLUMN {col} {decl}")
        return True
    return False


if _add_column("allowed_users", "is_owner", "INTEGER DEFAULT 0"):
    db.execute("UPDATE allowed_users SET is_owner=1 WHERE rowid=(SELECT MIN(rowid) FROM allowed_users)")
_add_column("allowed_users", "name", "TEXT DEFAULT ''")
_add_column("users", "lang", "TEXT")
_add_column("users", "voice_mode", "INTEGER DEFAULT 0")
_add_column("users", "section", "TEXT DEFAULT 'ai'")
_add_column("usage", "voices", "INTEGER DEFAULT 0")
db.execute("CREATE TABLE IF NOT EXISTS tts_cache (id INTEGER PRIMARY KEY AUTOINCREMENT, user_id INTEGER, text TEXT)")
db.commit()


def get_user(uid: int) -> sqlite3.Row:
    row = db.execute("SELECT * FROM users WHERE user_id=?", (uid,)).fetchone()
    if row:
        return row
    db.execute("INSERT INTO users (user_id, model) VALUES (?,?)", (uid, DEFAULT_MODEL))
    db.commit()
    return db.execute("SELECT * FROM users WHERE user_id=?", (uid,)).fetchone()


def set_user(uid: int, **kw):
    get_user(uid)
    for k, v in kw.items():
        db.execute(f"UPDATE users SET {k}=? WHERE user_id=?", (v, uid))
    db.commit()


def lang_of(uid: int, tg_code: str | None = None) -> str:
    row = db.execute("SELECT lang FROM users WHERE user_id=?", (uid,)).fetchone()
    if row and row["lang"] in LANGS:
        return row["lang"]
    code = (tg_code or "")[:2]
    return code if code in LANGS else "ru"


def tr(uid: int, key: str, **kw) -> str:
    text = T[key][lang_of(uid)]
    return text.format(**kw) if kw else text


def active_project(uid: int) -> sqlite3.Row:
    u = get_user(uid)
    p = db.execute("SELECT * FROM projects WHERE id=? AND user_id=?", (u["active_project"], uid)).fetchone()
    if p is None:
        p = db.execute("SELECT * FROM projects WHERE user_id=? ORDER BY id", (uid,)).fetchone()
        if p is None:
            cur = db.execute("INSERT INTO projects (user_id, name) VALUES (?, ?)",
                             (uid, tr(uid, "default_project")))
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
    limit = {"images": DAILY_IMAGE_LIMIT, "voices": DAILY_VOICE_LIMIT}.get(field, DAILY_MESSAGE_LIMIT)
    return usage(uid)[field] >= limit


# ---------------------------------------------------------------- доступ
def is_owner(uid: int) -> bool:
    if uid in ADMINS:
        return True
    if ADMINS:  # если админ задан в .env — управляет только он
        return False
    return bool(db.execute("SELECT 1 FROM allowed_users WHERE user_id=? AND is_owner=1", (uid,)).fetchone())


async def allowed(update: Update) -> bool:
    user = update.effective_user
    uid = user.id
    if uid in ALLOWED or uid in ADMINS:
        return True
    if db.execute("SELECT 1 FROM allowed_users WHERE user_id=?", (uid,)).fetchone():
        return True
    if not ALLOWED and not ADMINS and not db.execute("SELECT 1 FROM allowed_users").fetchone():
        db.execute("INSERT INTO allowed_users (user_id, is_owner) VALUES (?, 1)", (uid,))
        db.commit()
        log.info("Владелец бота: %s", uid)
        return True
    msg = update.effective_message
    if msg:
        text = T["denied"][lang_of(uid, user.language_code)].format(id=uid)
        await msg.reply_text(text, parse_mode=ParseMode.HTML)
    return False


# ---------------------------------------------------------------- меню
def main_menu(uid: int) -> ReplyKeyboardMarkup:
    b = lambda k: tr(uid, k)  # noqa: E731
    voice_btn = b("btn_voice_on") if get_user(uid)["voice_mode"] else b("btn_voice_off")
    rows = [[b("btn_english")],
            [b("btn_new"), b("btn_projects")],
            [b("btn_prompt"), b("btn_files")],
            [voice_btn, b("btn_model")],
            [b("btn_status"), b("btn_lang")]]
    if is_owner(uid):
        rows.append([b("btn_clients"), b("btn_add")])
    return ReplyKeyboardMarkup(rows, resize_keyboard=True, is_persistent=True)


def lang_keyboard() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup([[InlineKeyboardButton(name, callback_data=f"lang:{code}")]
                                 for code, name in LANGS.items()])


async def ask_language(update: Update):
    await update.effective_message.reply_text(
        "🌐 Tilni tanlang / Выберите язык / Choose language:", reply_markup=lang_keyboard())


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


async def send_long(update: Update, text: str, last_markup=None):
    msg = update.effective_message
    chunks = split_text(text)
    for n, chunk in enumerate(chunks):
        markup = last_markup if n == len(chunks) - 1 else None
        try:
            await msg.reply_text(md_to_html(chunk), parse_mode=ParseMode.HTML, disable_web_page_preview=True,
                                 reply_markup=markup)
        except Exception:
            await msg.reply_text(chunk, disable_web_page_preview=True, reply_markup=markup)


# ---------------------------------------------------------------- озвучка
def text_for_speech(text: str) -> str:
    t = re.sub(r"```.*?```", " ", text, flags=re.S)          # код не читаем
    t = re.sub(r"\[([^\]]+)\]\([^)]+\)", r"\1", t)          # ссылки → текст
    t = re.sub(r"https?://\S+", "", t)
    t = re.sub(r"[*_`#>|]", "", t)
    t = re.sub(r"\s+\n", "\n", t).strip()
    return t[:4000]


async def send_voice_answer(update: Update, uid: int, text: str):
    if over_limit(uid, "voices"):
        await update.effective_message.reply_text(tr(uid, "limit_voice", n=DAILY_VOICE_LIMIT))
        return
    speech = text_for_speech(text)
    if not speech:
        return
    await update.effective_chat.send_action(ChatAction.RECORD_VOICE)
    try:
        res = await oai.audio.speech.create(
            model=TTS_MODEL, voice=TTS_VOICE, input=speech, response_format="opus",
            instructions=f"Speak naturally and warmly in {LANG_NAMES_FOR_AI[lang_of(uid)]}, "
                         "unless the text is clearly in another language.")
        audio = res.read() if hasattr(res, "read") else res.content
        if hasattr(audio, "__await__"):
            audio = await audio
    except Exception as e:
        log.exception("TTS error")
        await update.effective_message.reply_text(tr(uid, "tts_fail", e=e))
        return
    bump(uid, "voices")
    await update.effective_message.reply_voice(io.BytesIO(audio))


def listen_button(uid: int, text: str) -> InlineKeyboardMarkup:
    cur = db.execute("INSERT INTO tts_cache (user_id, text) VALUES (?,?)", (uid, text[:8000]))
    db.execute("DELETE FROM tts_cache WHERE user_id=? AND id < ?", (uid, cur.lastrowid - 200))  # храним последние 200
    db.commit()
    return InlineKeyboardMarkup([[InlineKeyboardButton(tr(uid, "btn_listen"), callback_data=f"tts:{cur.lastrowid}")]])


# ---------------------------------------------------------------- OpenAI
def build_instructions(uid: int, project: sqlite3.Row) -> str:
    text = BASE_PROMPT.format(lang=LANG_NAMES_FOR_AI[lang_of(uid)])
    if project["prompt"]:
        text += f"\n\n<project_instructions>\n{project['prompt']}\n</project_instructions>"
    files = db.execute("SELECT name, content FROM files WHERE project_id=?", (project["id"],)).fetchall()
    if files:
        text += "\n\nProject files (knowledge base):"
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
    uid = update.effective_user.id
    if over_limit(uid, "images"):
        await update.effective_message.reply_text(tr(uid, "limit_images", n=DAILY_IMAGE_LIMIT))
        return "[image limit reached for today]"
    status = await update.effective_message.reply_text(tr(uid, "drawing"))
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
        await status.edit_text(tr(uid, "image_fail", e=e))
        return "[image generation failed]"
    bump(uid, "images")
    left = "∞" if uid in ADMINS else DAILY_IMAGE_LIMIT - usage(uid)["images"]
    await update.effective_message.reply_photo(io.BytesIO(img))
    await update.effective_message.reply_document(
        io.BytesIO(img), filename="image.png", caption=tr(uid, "image_caption", left=left))
    try:
        await status.delete()
    except Exception:
        pass
    return f"[image created, prompt: {prompt}]"


async def ask_ai(update: Update, user_content: list[dict], history_text: str, voice_reply: bool = False):
    uid = update.effective_user.id
    if over_limit(uid, "messages"):
        await update.effective_message.reply_text(tr(uid, "limit_msgs"))
        return
    project = active_project(uid)
    model = get_user(uid)["model"] or DEFAULT_MODEL
    inputs = load_history(project["id"]) + [{"role": "user", "content": user_content}]
    await update.effective_chat.send_action(ChatAction.TYPING)
    try:
        resp = await oai.responses.create(
            model=model, instructions=build_instructions(uid, project), input=inputs, tools=[IMAGE_TOOL])
    except Exception as e:
        log.exception("OpenAI error")
        await update.effective_message.reply_text(tr(uid, "ai_error", e=e))
        return
    bump(uid, "messages")

    answer_parts = []
    text = (resp.output_text or "").strip()
    if text:
        auto_voice = voice_reply or bool(get_user(uid)["voice_mode"])
        await send_long(update, text, None if auto_voice else listen_button(uid, text))
        if auto_voice:
            await send_voice_answer(update, uid, text)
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
        await update.effective_message.reply_text(tr(uid, "empty"))
        return
    save_turn(project["id"], history_text, "\n".join(answer_parts))


async def transcribe(data: bytes, filename: str) -> str:
    res = await oai.audio.transcriptions.create(model=TRANSCRIBE_MODEL, file=(filename, data))
    return (res.text or "").strip()


# ---------------------------------------------------------------- команды
async def cmd_start(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    if not await allowed(update):
        return
    uid = update.effective_user.id
    if not get_user(uid)["lang"]:
        await ask_language(update)
        return
    set_user(uid, section="ai")
    await update.effective_message.reply_text(tr(uid, "help"), parse_mode=ParseMode.HTML,
                                              reply_markup=main_menu(uid))


async def cmd_language(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    if not await allowed(update):
        return
    await ask_language(update)


async def cmd_myid(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    u = update.effective_user
    await update.message.reply_text(T["myid"][lang_of(u.id, u.language_code)].format(id=u.id),
                                     parse_mode=ParseMode.HTML)


async def cmd_status(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    if not await allowed(update):
        return
    uid = update.effective_user.id
    p = active_project(uid)
    us = usage(uid)
    nfiles = db.execute("SELECT COUNT(*) FROM files WHERE project_id=?", (p["id"],)).fetchone()[0]
    await update.effective_message.reply_text(tr(
        uid, "status", project=p["name"], model=get_user(uid)["model"], files=nfiles,
        prompt=tr(uid, "yes") if p["prompt"] else tr(uid, "no"),
        img=us["images"], img_lim="∞" if uid in ADMINS else DAILY_IMAGE_LIMIT,
        msg=us["messages"], msg_lim="∞" if uid in ADMINS else DAILY_MESSAGE_LIMIT,
        vo=us["voices"], vo_lim="∞" if uid in ADMINS else DAILY_VOICE_LIMIT))


async def cmd_new(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    if not await allowed(update):
        return
    uid = update.effective_user.id
    p = active_project(uid)
    db.execute("DELETE FROM messages WHERE project_id=?", (p["id"],))
    db.commit()
    set_user(uid, last_photo=None, last_photo_mime=None)
    await update.effective_message.reply_text(tr(uid, "new_chat", name=p["name"]))


def projects_keyboard(uid: int) -> InlineKeyboardMarkup:
    active = active_project(uid)["id"]
    rows = [
        [InlineKeyboardButton(("✅ " if p["id"] == active else "📁 ") + p["name"], callback_data=f"proj:{p['id']}")]
        for p in db.execute("SELECT * FROM projects WHERE user_id=? ORDER BY id", (uid,))
    ]
    rows.append([InlineKeyboardButton(tr(uid, "btn_new_project"), callback_data="newproj")])
    rows.append([InlineKeyboardButton(tr(uid, "btn_delete_project"), callback_data="askdelproj")])
    return InlineKeyboardMarkup(rows)


async def cmd_projects(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    if not await allowed(update):
        return
    uid = update.effective_user.id
    await update.effective_message.reply_text(tr(uid, "projects_title"), reply_markup=projects_keyboard(uid))


async def create_project(update: Update, uid: int, name: str):
    name = name.strip()[:60]
    cur = db.execute("INSERT INTO projects (user_id, name) VALUES (?,?)", (uid, name))
    set_user(uid, active_project=cur.lastrowid, awaiting=None)
    await update.effective_message.reply_text(tr(uid, "project_created", name=name), reply_markup=main_menu(uid))


async def cmd_newproject(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    if not await allowed(update):
        return
    uid = update.effective_user.id
    if ctx.args:
        await create_project(update, uid, " ".join(ctx.args))
    else:
        set_user(uid, awaiting="project_name")
        await update.effective_message.reply_text(tr(uid, "ask_project_name"))


async def cmd_rename(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    if not await allowed(update):
        return
    uid = update.effective_user.id
    if not ctx.args:
        await update.message.reply_text(tr(uid, "rename_usage"))
        return
    p = active_project(uid)
    db.execute("UPDATE projects SET name=? WHERE id=?", (" ".join(ctx.args)[:60], p["id"]))
    db.commit()
    await update.message.reply_text(tr(uid, "renamed"))


async def ask_delete_project(update: Update, uid: int):
    p = active_project(uid)
    kb = InlineKeyboardMarkup([[
        InlineKeyboardButton(tr(uid, "btn_yes_delete"), callback_data=f"delproj:{p['id']}"),
        InlineKeyboardButton(tr(uid, "btn_no"), callback_data="noop"),
    ]])
    await update.effective_message.reply_text(tr(uid, "delete_confirm", name=p["name"]), reply_markup=kb)


async def cmd_deleteproject(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    if not await allowed(update):
        return
    await ask_delete_project(update, update.effective_user.id)


async def cmd_prompt(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    if not await allowed(update):
        return
    uid = update.effective_user.id
    p = active_project(uid)
    text = (update.message.text or "").partition(" ")[2].strip() if update.message.text.startswith("/") else ""
    if text:
        db.execute("UPDATE projects SET prompt=? WHERE id=?", (text, p["id"]))
        db.commit()
        await update.message.reply_text(tr(uid, "prompt_saved", name=p["name"]))
        return
    set_user(uid, awaiting="prompt")
    kb = InlineKeyboardMarkup([[InlineKeyboardButton(tr(uid, "btn_clear"), callback_data="clearprompt")]])
    await update.message.reply_text(
        tr(uid, "prompt_show", name=p["name"], prompt=(p["prompt"] or tr(uid, "prompt_empty"))[:3000]),
        reply_markup=kb)


async def cmd_files(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    if not await allowed(update):
        return
    uid = update.effective_user.id
    p = active_project(uid)
    files = db.execute("SELECT id, name FROM files WHERE project_id=?", (p["id"],)).fetchall()
    if not files:
        await update.message.reply_text(tr(uid, "files_none"))
        return
    kb = InlineKeyboardMarkup([[InlineKeyboardButton(f"🗑 {f['name']}"[:60], callback_data=f"delfile:{f['id']}")]
                               for f in files])
    await update.message.reply_text(tr(uid, "files_title"), reply_markup=kb)


async def cmd_model(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    if not await allowed(update):
        return
    uid = update.effective_user.id
    cur = get_user(uid)["model"]
    lang = lang_of(uid)
    kb = InlineKeyboardMarkup([[InlineKeyboardButton(("✅ " if m == cur else "") + d[lang], callback_data=f"model:{m}")]
                               for m, d in MODEL_DESC.items()])
    await update.message.reply_text(tr(uid, "choose_model"), reply_markup=kb)


async def cmd_cancel(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    if not await allowed(update):
        return
    uid = update.effective_user.id
    set_user(uid, awaiting=None)
    await update.effective_message.reply_text(tr(uid, "cancelled"), reply_markup=main_menu(uid))


# ---------------------------------------------------------------- клиенты (админ)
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
    names = ", ".join(f"{n or tr(uid, 'no_name')} ({c})" for c, n in people)
    await update.effective_message.reply_text(tr(uid, "clients_added", names=names), reply_markup=main_menu(uid))
    for cid, _ in people:
        try:  # сообщение на трёх языках — язык клиента ещё неизвестен
            await ctx.bot.send_message(cid, "\n".join(T["granted_notify"].values()))
        except Exception:
            pass  # человек ещё не писал боту — увидит доступ, когда напишет /start


async def show_clients(update: Update):
    uid = update.effective_user.id
    rows = db.execute("SELECT user_id, name FROM allowed_users WHERE is_owner=0 ORDER BY rowid").fetchall()
    if not rows:
        await update.effective_message.reply_text(tr(uid, "clients_none"), reply_markup=main_menu(uid))
        return
    lines, kb = [tr(uid, "clients_title")], []
    for r in rows:
        us = db.execute("SELECT messages, images FROM usage WHERE user_id=? AND day=?",
                        (r["user_id"], today())).fetchone()
        m, i = (us["messages"], us["images"]) if us else (0, 0)
        name = html.escape(r["name"] or tr(uid, "no_name"))
        lines.append(f"👤 {name} · <code>{r['user_id']}</code> · 💬{m} 🖼{i} · {english.progress_line(r['user_id'])}")
        short = (r["name"] or str(r["user_id"]))[:20]
        kb.append([InlineKeyboardButton(f"🇬🇧 {short}", callback_data=f"en:card:{r['user_id']}"),
                   InlineKeyboardButton(tr(uid, "client_remove_btn", n=short)[:40],
                                        callback_data=f"rmclient:{r['user_id']}")])
    await update.effective_message.reply_text("\n".join(lines), parse_mode=ParseMode.HTML,
                                              reply_markup=InlineKeyboardMarkup(kb))


async def start_add_client(update: Update):
    uid = update.effective_user.id
    set_user(uid, awaiting="add_client")
    kb = ReplyKeyboardMarkup(
        [[KeyboardButton(tr(uid, "btn_contacts"), request_users=KeyboardButtonRequestUsers(
            request_id=1, user_is_bot=False, max_quantity=10, request_name=True, request_username=True))],
         [tr(uid, "btn_cancel")]],
        resize_keyboard=True, one_time_keyboard=True)
    await update.effective_message.reply_text(tr(uid, "add_client_help"), parse_mode=ParseMode.HTML, reply_markup=kb)


async def on_users_shared(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    if not await allowed(update) or not is_owner(update.effective_user.id):
        return
    people = [(u.user_id, client_name(u)) for u in update.message.users_shared.users]
    await add_clients(update, ctx, people)


async def cmd_add(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    if not await allowed(update):
        return
    uid = update.effective_user.id
    if not is_owner(uid):
        await update.message.reply_text(tr(uid, "only_admin"))
        return
    if ctx.args and ctx.args[0].isdigit():
        await add_clients(update, ctx, [(int(ctx.args[0]), " ".join(ctx.args[1:]))])
    else:
        await start_add_client(update)


async def cmd_clients(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    if not await allowed(update):
        return
    uid = update.effective_user.id
    if is_owner(uid):
        await show_clients(update)
    else:
        await update.message.reply_text(tr(uid, "only_admin"))


# ---------------------------------------------------------------- кнопки
async def on_button(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    if not await allowed(update):
        return
    q = update.callback_query
    uid = q.from_user.id
    data = q.data
    await q.answer()
    if data.startswith("en:"):
        return await english.handle_callback(update, uid, data)
    if data.startswith("lang:"):
        code = data[5:]
        if code in LANGS:
            first_time = not get_user(uid)["lang"]
            set_user(uid, lang=code)
            await q.edit_message_text(tr(uid, "lang_set"))
            if first_time:
                await q.message.reply_text(tr(uid, "help"), parse_mode=ParseMode.HTML, reply_markup=main_menu(uid))
            else:
                await q.message.reply_text("👇", reply_markup=main_menu(uid))
    elif data.startswith("proj:"):
        pid = int(data[5:])
        p = db.execute("SELECT * FROM projects WHERE id=? AND user_id=?", (pid, uid)).fetchone()
        if p:
            set_user(uid, active_project=pid)
            await q.edit_message_text(tr(uid, "project_selected", name=p["name"]))
    elif data == "newproj":
        set_user(uid, awaiting="project_name")
        await q.edit_message_text(tr(uid, "ask_project_name"))
    elif data == "askdelproj":
        await ask_delete_project(update, uid)
    elif data.startswith("delproj:"):
        pid = int(data[8:])
        if db.execute("SELECT 1 FROM projects WHERE id=? AND user_id=?", (pid, uid)).fetchone():
            for t in ("messages", "files"):
                db.execute(f"DELETE FROM {t} WHERE project_id=?", (pid,))
            db.execute("DELETE FROM projects WHERE id=?", (pid,))
            db.commit()
            await q.edit_message_text(tr(uid, "project_deleted", name=active_project(uid)["name"]))
    elif data.startswith("delfile:"):
        db.execute("DELETE FROM files WHERE id=? AND project_id IN (SELECT id FROM projects WHERE user_id=?)",
                   (int(data[8:]), uid))
        db.commit()
        await q.edit_message_text(tr(uid, "file_deleted"))
    elif data.startswith("model:"):
        m = data[6:]
        if m in MODEL_DESC:
            set_user(uid, model=m)
            await q.edit_message_text(tr(uid, "model_set", m=MODEL_DESC[m][lang_of(uid)]))
    elif data == "clearprompt":
        p = active_project(uid)
        db.execute("UPDATE projects SET prompt='' WHERE id=?", (p["id"],))
        db.commit()
        set_user(uid, awaiting=None)
        await q.edit_message_text(tr(uid, "prompt_cleared"))
    elif data.startswith("rmclient:") and is_owner(uid):
        cid = int(data[9:])
        db.execute("DELETE FROM allowed_users WHERE user_id=? AND is_owner=0", (cid,))
        db.commit()
        await q.edit_message_text(tr(uid, "client_removed", id=cid))
    elif data.startswith("tts:"):
        row = db.execute("SELECT text FROM tts_cache WHERE id=? AND user_id=?", (int(data[4:]), uid)).fetchone()
        if not row:
            await q.message.reply_text(tr(uid, "tts_expired"))
            return
        try:
            await q.edit_message_reply_markup(None)  # убираем кнопку, чтобы не нажали дважды
        except Exception:
            pass
        await send_voice_answer(update, uid, row["text"])
    elif data == "noop":
        await q.edit_message_text(tr(uid, "cancelled"))


# ---------------------------------------------------------------- сообщения
async def handle_text_input(update: Update, text: str, prefix: str = "", voice_reply: bool = False):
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
        await update.effective_message.reply_text(tr(uid, "prompt_saved", name=p["name"]))
        return
    await ask_ai(update, [{"type": "input_text", "text": text}], prefix + text, voice_reply=voice_reply)


async def on_text(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    if not await allowed(update):
        return
    uid = update.effective_user.id
    if not get_user(uid)["lang"]:
        await ask_language(update)
        return
    t = update.message.text.strip()
    if get_user(uid)["section"] == "english":
        if await english.handle_text(update, uid, t) == "back":
            set_user(uid, section="ai")
            await update.message.reply_text("👇", reply_markup=main_menu(uid))
        return
    action = MENU_ACTIONS.get(t)
    if action == "btn_english":
        set_user(uid, section="english", awaiting=None)
        return await english.enter(update, uid, update.effective_user.first_name)
    if action == "btn_cancel":
        return await cmd_cancel(update, ctx)
    if action == "btn_new":
        return await cmd_new(update, ctx)
    if action == "btn_projects":
        return await cmd_projects(update, ctx)
    if action == "btn_prompt":
        return await cmd_prompt(update, ctx)
    if action == "btn_files":
        return await cmd_files(update, ctx)
    if action == "btn_model":
        return await cmd_model(update, ctx)
    if action == "btn_status":
        return await cmd_status(update, ctx)
    if action == "btn_lang":
        return await ask_language(update)
    if action in ("btn_voice_on", "btn_voice_off"):
        new = 0 if get_user(uid)["voice_mode"] else 1
        set_user(uid, voice_mode=new)
        return await update.message.reply_text(tr(uid, "voice_mode_on" if new else "voice_mode_off"),
                                               reply_markup=main_menu(uid))
    if is_owner(uid):
        if action == "btn_clients":
            return await show_clients(update)
        if action == "btn_add":
            return await start_add_client(update)
        if get_user(uid)["awaiting"] == "add_client":
            m = re.match(r"^(\d{5,15})\s*(.*)$", t)
            if m:
                return await add_clients(update, ctx, [(int(m.group(1)), m.group(2).strip())])
            await update.message.reply_text(tr(uid, "need_digits"))
            return
    await handle_text_input(update, t)


async def on_voice(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    if not await allowed(update):
        return
    uid = update.effective_user.id
    m = update.message
    media = m.voice or m.audio or m.video_note
    await update.effective_chat.send_action(ChatAction.TYPING)
    if get_user(uid)["section"] == "english":
        data = bytes(await (await media.get_file()).download_as_bytearray())
        return await english.handle_voice(update, uid, data, "voice.ogg" if m.voice else "audio.mp4")
    try:
        data = bytes(await (await media.get_file()).download_as_bytearray())
        name = "voice.ogg" if m.voice else ("note.mp4" if m.video_note else (m.audio.file_name or "audio.mp3"))
        text = await transcribe(data, name)
    except Exception as e:
        log.exception("Transcribe error")
        await m.reply_text(tr(uid, "voice_fail", e=e))
        return
    if not text:
        await m.reply_text(tr(uid, "voice_empty"))
        return
    await m.reply_text(f"🎤 <i>{html.escape(text)}</i>", parse_mode=ParseMode.HTML)
    await handle_text_input(update, text, "[voice] ", voice_reply=True)


async def on_photo(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    if not await allowed(update):
        return
    uid = update.effective_user.id
    m = update.message
    if m.photo:
        f, mime = await m.photo[-1].get_file(), "image/jpeg"
    else:
        f, mime = await m.document.get_file(), m.document.mime_type
    data = bytes(await f.download_as_bytearray())
    set_user(uid, last_photo=data, last_photo_mime=mime)
    caption = m.caption or tr(uid, "photo_default")
    content = [
        {"type": "input_image", "image_url": f"data:{mime};base64,{base64.b64encode(data).decode()}"},
        {"type": "input_text", "text": "[The user sent a photo — it can be edited via generate_image "
                                       "with edit_photo=true]\n" + caption},
    ]
    await ask_ai(update, content, f"[photo] {caption}")


TEXT_EXT = (".txt", ".md", ".csv", ".json", ".py", ".js", ".html", ".xml", ".yaml", ".yml", ".log", ".sql")


async def on_document(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    if not await allowed(update):
        return
    uid = update.effective_user.id
    m = update.message
    doc = m.document
    name = doc.file_name or "file"
    if (doc.mime_type or "").startswith("image/"):
        await on_photo(update, ctx)
        return
    if doc.file_size and doc.file_size > 20_000_000:
        await m.reply_text(tr(uid, "file_too_big"))
        return
    data = bytes(await (await doc.get_file()).download_as_bytearray())
    try:
        if name.lower().endswith(".pdf"):
            from pypdf import PdfReader
            text = "\n\n".join((pg.extract_text() or "") for pg in PdfReader(io.BytesIO(data)).pages)
        elif name.lower().endswith(TEXT_EXT) or (doc.mime_type or "").startswith("text/"):
            text = data.decode("utf-8", errors="replace")
        else:
            await m.reply_text(tr(uid, "file_unsupported"))
            return
    except Exception as e:
        await m.reply_text(tr(uid, "file_read_fail", e=e))
        return
    text = text.strip()
    if not text:
        await m.reply_text(tr(uid, "file_no_text"))
        return
    if m.caption:
        prompt = f'<document name="{name}">\n{text[:150_000]}\n</document>\n\n{m.caption}'
        await ask_ai(update, [{"type": "input_text", "text": prompt}], f"[file {name}] {m.caption}")
        return
    p = active_project(uid)
    db.execute("INSERT INTO files (project_id, name, content) VALUES (?,?,?)", (p["id"], name, text[:300_000]))
    db.commit()
    await m.reply_text(tr(uid, "file_added", name=name, project=p["name"]))


# ---------------------------------------------------------------- запуск
async def post_init(app: Application):
    cmds = {
        "ru": [("start", "Меню"), ("new", "Новый чат"), ("projects", "Проекты"), ("language", "Язык"),
               ("myid", "Мой ID")],
        "uz": [("start", "Menyu"), ("new", "Yangi chat"), ("projects", "Loyihalar"), ("language", "Til"),
               ("myid", "Mening ID")],
        "en": [("start", "Menu"), ("new", "New chat"), ("projects", "Projects"), ("language", "Language"),
               ("myid", "My ID")],
    }
    await app.bot.set_my_commands(cmds["ru"])
    for code, c in cmds.items():
        await app.bot.set_my_commands(c, language_code=code)


def main():
    app = Application.builder().token(TELEGRAM_TOKEN).post_init(post_init).build()
    app.add_handler(CommandHandler(["start", "help"], cmd_start))
    app.add_handler(CommandHandler(["language", "lang"], cmd_language))
    app.add_handler(CommandHandler("myid", cmd_myid))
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
    app.add_handler(CommandHandler("add", cmd_add))
    app.add_handler(CommandHandler(["clients", "users"], cmd_clients))
    app.add_handler(CallbackQueryHandler(on_button))
    app.add_handler(MessageHandler(filters.StatusUpdate.USERS_SHARED, on_users_shared))
    app.add_handler(MessageHandler(filters.VOICE | filters.AUDIO | filters.VIDEO_NOTE, on_voice))
    app.add_handler(MessageHandler(filters.PHOTO, on_photo))
    app.add_handler(MessageHandler(filters.Document.ALL, on_document))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, on_text))
    log.info("Bot started")
    app.run_polling()


if __name__ == "__main__":
    main()
