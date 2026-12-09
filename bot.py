"""
Бот-учитель английского для детей 6–12 лет (Starter → A1 → A2).

Режимы:
  • Урок — ведёт AI по контексту от сервера (цель, шаг, материал, повторение).
  • Повторение — AI спрашивает слова, которые выдал сервер (интервальное повторение);
    результат AI сообщает через функцию, расписание меняет сервер.
  • Проверка — вопросы и результат показывает бот сам, без AI. Только сервер решает, сдан ли урок/модуль.
Голос: озвучка слов и ответов, ребёнок может отвечать голосом.
Админ (ADMIN_IDS) добавляет детей, видит прогресс, меняет уровень.
"""
import datetime as dt
import html
import io
import json
import logging
import math
import os
import random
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

import curriculum as C
from texts import HINT_LANG_FOR_AI, HINT_LANGS, MENU_ACTIONS, TEACHER_PROMPT, T

load_dotenv()
TELEGRAM_TOKEN = os.environ["TELEGRAM_TOKEN"]
OPENAI_API_KEY = os.environ["OPENAI_API_KEY"]
ADMINS = {int(x) for x in re.split(r"[,\s]+", os.getenv("ADMIN_IDS", "")) if x.strip()}
MODEL = os.getenv("MODEL", "gpt-6.2-sol")
TRANSCRIBE_MODEL = os.getenv("TRANSCRIBE_MODEL", "gpt-transcribe")
TTS_MODEL = os.getenv("TTS_MODEL", "gpt-4o-mini-tts")
TTS_VOICE = os.getenv("TTS_VOICE", "coral")
DAILY_MESSAGE_LIMIT = int(os.getenv("DAILY_MESSAGE_LIMIT", "80"))
DAILY_TTS_LIMIT = int(os.getenv("DAILY_TTS_LIMIT", "80"))
LESSON_STEPS = int(os.getenv("LESSON_STEPS", "6"))
DB_PATH = os.getenv("DB_PATH", "english.db")

LESSON_Q, LESSON_PASS = 5, 4    # проверка урока: 5 вопросов, нужно 4
MODULE_Q, MODULE_PASS = 8, 6    # проверка модуля: 8 вопросов, нужно 6
REVIEW_BATCH = 6
SRS_DAYS = {1: 1, 2: 2, 3: 4, 4: 8, 5: 16}  # коробка → через сколько дней повторить

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
log = logging.getLogger("english")
oai = AsyncOpenAI(api_key=OPENAI_API_KEY)

# ================================================================ база данных
db = sqlite3.connect(DB_PATH, check_same_thread=False)
db.row_factory = sqlite3.Row
db.executescript("""
CREATE TABLE IF NOT EXISTS children (
    user_id INTEGER PRIMARY KEY, name TEXT, age INTEGER, hint_lang TEXT DEFAULT 'ru',
    lesson_idx INTEGER DEFAULT 0, placement_done INTEGER DEFAULT 0, pending_module TEXT,
    created TEXT, last_day TEXT, streak INTEGER DEFAULT 0);
CREATE TABLE IF NOT EXISTS lesson_results (
    user_id INTEGER, lesson_id TEXT, attempts INTEGER DEFAULT 0, best INTEGER DEFAULT 0,
    passed INTEGER DEFAULT 0, PRIMARY KEY (user_id, lesson_id));
CREATE TABLE IF NOT EXISTS module_results (
    user_id INTEGER, module_id TEXT, attempts INTEGER DEFAULT 0, best INTEGER DEFAULT 0,
    passed INTEGER DEFAULT 0, PRIMARY KEY (user_id, module_id));
CREATE TABLE IF NOT EXISTS srs (
    user_id INTEGER, item TEXT, kind TEXT, lesson_id TEXT, box INTEGER DEFAULT 1, due TEXT,
    wrong INTEGER DEFAULT 0, PRIMARY KEY (user_id, item));
CREATE TABLE IF NOT EXISTS session (user_id INTEGER PRIMARY KEY, mode TEXT, data TEXT);
CREATE TABLE IF NOT EXISTS messages (id INTEGER PRIMARY KEY AUTOINCREMENT, user_id INTEGER, role TEXT, content TEXT);
CREATE TABLE IF NOT EXISTS usage (user_id INTEGER, day TEXT, messages INTEGER DEFAULT 0, tts INTEGER DEFAULT 0,
    PRIMARY KEY (user_id, day));
CREATE TABLE IF NOT EXISTS voice_cache (key TEXT PRIMARY KEY, file_id TEXT);
CREATE TABLE IF NOT EXISTS tts_text (id INTEGER PRIMARY KEY AUTOINCREMENT, user_id INTEGER, text TEXT);
CREATE TABLE IF NOT EXISTS admin_state (user_id INTEGER PRIMARY KEY, awaiting TEXT, data TEXT);
""")
db.commit()


def today() -> str:
    return dt.date.today().isoformat()


def in_days(n: int) -> str:
    return (dt.date.today() + dt.timedelta(days=n)).isoformat()


def child(uid: int):
    return db.execute("SELECT * FROM children WHERE user_id=?", (uid,)).fetchone()


def upd_child(uid: int, **kw):
    for k, v in kw.items():
        db.execute(f"UPDATE children SET {k}=? WHERE user_id=?", (v, uid))
    db.commit()


def lang(uid: int) -> str:
    c = child(uid)
    return c["hint_lang"] if c and c["hint_lang"] in HINT_LANGS else "ru"


def tr(uid: int, key: str, **kw) -> str:
    s = T[key][lang(uid)]
    return s.format(**kw) if kw else s


def get_session(uid: int):
    r = db.execute("SELECT mode, data FROM session WHERE user_id=?", (uid,)).fetchone()
    return (r["mode"], json.loads(r["data"] or "{}")) if r else (None, {})


def set_session(uid: int, mode, data: dict | None = None):
    db.execute("INSERT OR REPLACE INTO session (user_id, mode, data) VALUES (?,?,?)",
               (uid, mode, json.dumps(data or {}, ensure_ascii=False)))
    db.commit()


def clear_messages(uid: int):
    db.execute("DELETE FROM messages WHERE user_id=?", (uid,))
    db.commit()


def usage_row(uid: int):
    db.execute("INSERT OR IGNORE INTO usage (user_id, day) VALUES (?,?)", (uid, today()))
    return db.execute("SELECT * FROM usage WHERE user_id=? AND day=?", (uid, today())).fetchone()


def bump(uid: int, field: str):
    usage_row(uid)
    db.execute(f"UPDATE usage SET {field}={field}+1 WHERE user_id=? AND day=?", (uid, today()))
    db.commit()


def over(uid: int, field: str) -> bool:
    if uid in ADMINS:
        return False
    return usage_row(uid)[field] >= (DAILY_MESSAGE_LIMIT if field == "messages" else DAILY_TTS_LIMIT)


def touch_streak(uid: int):
    c = child(uid)
    if not c or c["last_day"] == today():
        return
    yesterday = in_days(-1)
    upd_child(uid, streak=(c["streak"] or 0) + 1 if c["last_day"] == yesterday else 1, last_day=today())


def ensure_admin_profile(uid: int):
    """Админ тоже может пройти уроки как ученик — для проверки."""
    if uid in ADMINS and not child(uid):
        db.execute("INSERT INTO children (user_id, name, age, hint_lang, placement_done, created) VALUES (?,?,?,?,?,?)",
                   (uid, "Админ (тест)", 10, "ru", 1, today()))
        db.commit()


# ================================================================ клавиатуры
def child_menu(uid: int) -> ReplyKeyboardMarkup:
    b = lambda k: tr(uid, k)  # noqa: E731
    rows = [[b("btn_lesson"), b("btn_review")], [b("btn_words"), b("btn_progress")]]
    if uid in ADMINS:
        rows.append(["👶 Дети", "➕ Добавить ребёнка"])
    return ReplyKeyboardMarkup(rows, resize_keyboard=True, is_persistent=True)


def ikb(rows) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup([[InlineKeyboardButton(t, callback_data=d) for t, d in row] for row in rows])


# ================================================================ форматирование
def md_to_html(text: str) -> str:
    t = html.escape(text)
    t = re.sub(r"\*\*(.+?)\*\*", r"<b>\1</b>", t)
    t = re.sub(r"`([^`\n]+)`", r"<code>\1</code>", t)
    t = re.sub(r"(?m)^#{1,6}\s+(.+)$", r"<b>\1</b>", t)
    return t


async def reply(update: Update, text: str, markup=None, as_html: bool = True):
    msg = update.effective_message
    for i in range(0, max(len(text), 1), 3500):
        part = text[i:i + 3500]
        last = i + 3500 >= len(text)
        try:
            await msg.reply_text(md_to_html(part) if as_html else part, parse_mode=ParseMode.HTML,
                                 reply_markup=markup if last else None, disable_web_page_preview=True)
        except Exception:
            await msg.reply_text(part, reply_markup=markup if last else None)


# ================================================================ голос
def speech_text(text: str) -> str:
    t = re.sub(r"[*_`#>|]", "", text)
    t = re.sub(r"https?://\S+", "", t)
    return t.strip()[:4000]


async def tts_bytes(text: str, words_mode: bool, hint_lang: str) -> bytes:
    if words_mode:
        instr = "Pronounce slowly and very clearly in natural English, for a young child learning English."
    else:
        instr = (f"You are a warm, friendly teacher talking to a child. Read English words and sentences with clear, "
                 f"natural English pronunciation; read the parts in {HINT_LANG_FOR_AI[hint_lang]} in that language.")
    res = await oai.audio.speech.create(model=TTS_MODEL, voice=TTS_VOICE, input=speech_text(text),
                                        response_format="opus", instructions=instr)
    return res.read()


async def send_voice(update: Update, uid: int, text: str, words_mode: bool = False, cache: bool = False):
    """Отправить голосовое. Для слов кэшируем file_id Telegram, чтобы не платить дважды."""
    key = f"{TTS_VOICE}|{int(words_mode)}|{text}"
    msg = update.effective_message
    if cache:
        row = db.execute("SELECT file_id FROM voice_cache WHERE key=?", (key,)).fetchone()
        if row:
            try:
                await msg.reply_voice(row["file_id"])
                return True
            except Exception:
                pass
    if over(uid, "tts"):
        await msg.reply_text(tr(uid, "limit"))
        return False
    await update.effective_chat.send_action(ChatAction.RECORD_VOICE)
    try:
        audio = await tts_bytes(text, words_mode, lang(uid))
    except Exception:
        log.exception("TTS error")
        return False
    bump(uid, "tts")
    sent = await msg.reply_voice(io.BytesIO(audio))
    if cache and getattr(sent, "voice", None):
        db.execute("INSERT OR REPLACE INTO voice_cache (key, file_id) VALUES (?,?)", (key, sent.voice.file_id))
        db.commit()
    return True


def listen_markup(uid: int, text: str, extra=None) -> InlineKeyboardMarkup:
    cur = db.execute("INSERT INTO tts_text (user_id, text) VALUES (?,?)", (uid, text[:6000]))
    db.execute("DELETE FROM tts_text WHERE user_id=? AND id < ?", (uid, cur.lastrowid - 100))
    db.commit()
    rows = [[(tr(uid, "btn_listen"), f"say:{cur.lastrowid}")]]
    if extra:
        rows.append(extra)
    return ikb(rows)


async def transcribe(data: bytes, name: str) -> str:
    res = await oai.audio.transcriptions.create(model=TRANSCRIBE_MODEL, file=(name, data))
    return (res.text or "").strip()


# ================================================================ контекст для AI
def lesson_material(les: dict) -> str:
    words = ", ".join(w for w, _ in les["words"])
    phrases = " | ".join(les["phrases"])
    return f"- Слова: {words}\n- Фразы: {phrases}\n- Грамматика: {les['grammar']}"


def due_items(uid: int, limit: int) -> list[sqlite3.Row]:
    return db.execute("SELECT * FROM srs WHERE user_id=? AND due<=? ORDER BY due, box LIMIT ?",
                      (uid, today(), limit)).fetchall()


def server_context(uid: int, mode: str, data: dict) -> str:
    c = child(uid)
    les = C.LESSONS[min(c["lesson_idx"], len(C.LESSONS) - 1)]
    lines = ["", "=== Контекст от сервера ===",
             f"Режим: {mode}",
             f"Ребёнок: {c['name']}, {c['age']} лет",
             f"Уровень: {les['level']}",
             f"Язык подсказок: {HINT_LANG_FOR_AI[lang(uid)]}"]
    if mode == "Урок":
        module = C.MODULE_BY_ID[les["module"]]
        step = data.get("step", 0)
        lines += [f"Урок: «{les['title']}» (модуль «{module['title']}»)",
                  f"Цель урока: {les['goal']}",
                  f"Навык: {les['skill']}",
                  f"Текущий шаг: {step} из {LESSON_STEPS}",
                  "Материал урока:", lesson_material(les)]
        rev = [r["item"] for r in due_items(uid, 3)]
        lines.append("Темы для повторения: " + (", ".join(rev) if rev else "нет"))
        if step == 0:
            lines.append("Задача на этот ответ: начало урока — коротко скажи, чему ребёнок научится, "
                         "дай один пример и первое задание.")
        elif step < LESSON_STEPS:
            lines.append("Задача на этот ответ: отреагируй на ответ ребёнка по правилам, затем дай одно следующее задание.")
        else:
            lines.append("Задача на этот ответ: это последний шаг. Отреагируй на ответ, затем подведи итог: "
                         "что получилось и что стоит потренировать. Новых заданий не давай. "
                         "Скажи, что дальше будет короткая проверка от бота.")
    elif mode == "Повторение":
        items = [i for i in data.get("items", []) if i not in data.get("graded", {})]
        lines += ["Слова и фразы для повторения (ещё не проверены, через « | »): " + (" | ".join(items) or "все проверены"),
                  "Когда ребёнок ответил по одному из них, обязательно вызови функцию record_review "
                  "(item — точно как в списке, correct — справился ли ребёнок сам, без раскрытия ответа). "
                  "Проверяй по одному пункту за раз."]
    lines.append("Ответ — одно короткое сообщение для ребёнка, без таблиц.")
    return TEACHER_PROMPT + "\n".join(lines)


REVIEW_TOOL = {
    "type": "function", "name": "record_review",
    "description": "Сообщить серверу результат повторения одного слова или фразы.",
    "parameters": {"type": "object", "properties": {
        "item": {"type": "string", "description": "Слово/фраза точно как в списке сервера"},
        "correct": {"type": "boolean", "description": "Ребёнок справился сам"}},
        "required": ["item", "correct"], "additionalProperties": False},
    "strict": True,
}


def history(uid: int) -> list[dict]:
    rows = db.execute("SELECT role, content FROM messages WHERE user_id=? ORDER BY id DESC LIMIT 30", (uid,)).fetchall()
    h = [{"role": r["role"], "content": r["content"]} for r in reversed(rows)]
    while h and h[0]["role"] != "user":
        h.pop(0)
    return h


def save_pair(uid: int, user_text: str, answer: str):
    db.execute("INSERT INTO messages (user_id, role, content) VALUES (?,?,?)", (uid, "user", user_text))
    db.execute("INSERT INTO messages (user_id, role, content) VALUES (?,?,?)", (uid, "assistant", answer))
    db.commit()


async def run_ai(uid: int, mode: str, data: dict, user_text: str) -> tuple[str, list[dict]]:
    """Вызов AI. Возвращает текст ответа и список вызовов record_review."""
    tools = [REVIEW_TOOL] if mode == "Повторение" else []
    kwargs = dict(model=MODEL, instructions=server_context(uid, mode, data),
                  input=history(uid) + [{"role": "user", "content": user_text}])
    if tools:
        kwargs["tools"] = tools
    resp = await oai.responses.create(**kwargs)
    calls, texts = [], []
    for _ in range(3):  # если AI вызвал функцию — отвечаем и получаем текст
        if resp.output_text:
            texts.append(resp.output_text.strip())
        fcs = [o for o in resp.output if getattr(o, "type", "") == "function_call"]
        if not fcs:
            break
        outputs = []
        for fc in fcs:
            try:
                args = json.loads(fc.arguments)
            except Exception:
                args = {}
            calls.append(args)
            outputs.append({"type": "function_call_output", "call_id": fc.call_id, "output": "recorded"})
        resp = await oai.responses.create(model=MODEL, previous_response_id=resp.id, input=outputs,
                                          instructions=kwargs["instructions"], tools=tools)
    return "\n\n".join(t for t in texts if t), calls


# ================================================================ проверки (без AI)
def word_question(uid: int, word: str, emoji: str, level: str, prefer_listen: bool) -> dict:
    # отвлекающие варианты: тот же уровень, другое слово и другой эмодзи (boy/brother/he — все 👦)
    pool = [w for les in C.LESSONS if les["level"] == level for w, e in les["words"]
            if w != word and (not emoji or e != emoji)]
    pool = list(dict.fromkeys(pool))
    options = random.sample(pool, 2) + [word]
    random.shuffle(options)
    if emoji and not prefer_listen:
        return {"type": "emoji", "emoji": emoji, "options": options, "answer": word}
    return {"type": "listen", "audio": word, "options": options, "answer": word}


def gap_question(gap) -> dict:
    sentence, opts, ok = gap
    options = opts[:]
    random.shuffle(options)
    return {"type": "gap", "text": sentence, "options": options, "answer": opts[ok]}


def build_quiz(uid: int, lessons: list[dict], n: int) -> list[dict]:
    words = [(w, e, les["level"]) for les in lessons for w, e in les["words"]]
    gaps = [g for les in lessons for g in les["gaps"]]
    n_gaps = 2 if n <= 5 else 3
    qs = [gap_question(g) for g in random.sample(gaps, min(n_gaps, len(gaps)))]
    picked = random.sample(words, min(n - len(qs), len(words)))
    for i, (w, e, lvl) in enumerate(picked):
        qs.append(word_question(uid, w, e, lvl, prefer_listen=(i % 3 == 2) or not e))
    random.shuffle(qs)
    return qs


async def ask_question(update: Update, uid: int):
    mode, data = get_session(uid)
    q = data["questions"][data["idx"]]
    head = tr(uid, "q_header", n=data["idx"] + 1, total=len(data["questions"]))
    buttons = [[(opt, f"qa:{data['idx']}:{i}")] for i, opt in enumerate(q["options"])]
    msg = update.effective_message
    if q["type"] == "emoji":
        text = f"{head}\n\n{tr(uid, 'q_emoji', emoji=q['emoji'])}"
    elif q["type"] == "listen":
        if not await send_voice(update, uid, q["audio"], words_mode=True, cache=True):
            # озвучка не сработала — убираем вопрос на слух, чтобы не показывать его без звука
            data["questions"].pop(data["idx"])
            set_session(uid, mode, data)
            if data["idx"] < len(data["questions"]):
                return await ask_question(update, uid)
            return await finish_quiz(update, uid, data)
        text = f"{head}\n\n{tr(uid, 'q_listen')}"
    elif q["type"] == "gap":
        text = f"{head}\n\n{tr(uid, 'q_gap')}\n<b>{html.escape(q['text'])}</b>"
    else:
        text = f"{head}\n\n{tr(uid, 'q_choose')}\n<b>{html.escape(q['text'])}</b>"
    await msg.reply_text(text, parse_mode=ParseMode.HTML, reply_markup=ikb(buttons))


async def start_quiz(update: Update, uid: int, kind: str, ref: str, questions: list[dict], header: str):
    set_session(uid, "quiz", {"kind": kind, "ref": ref, "questions": questions, "idx": 0, "score": 0,
                              "by_level": {}})
    await update.effective_message.reply_text(header, parse_mode=ParseMode.HTML, reply_markup=child_menu(uid))
    await ask_question(update, uid)


async def on_quiz_answer(update: Update, ctx, uid: int, qidx: int, opt: int):
    q_ = update.callback_query
    mode, data = get_session(uid)
    if mode != "quiz" or qidx != data.get("idx"):
        return  # повторное нажатие
    q = data["questions"][qidx]
    chosen = q["options"][opt]
    ok = chosen == q["answer"]
    if ok:
        data["score"] += 1
        if "level" in q:
            data["by_level"][q["level"]] = data["by_level"].get(q["level"], 0) + 1
    try:
        await q_.edit_message_reply_markup(None)
    except Exception:
        pass
    # в режиме «Проверка» не раскрываем ответы во время теста уровня
    if data["kind"] == "placement":
        await q_.message.reply_text("👍")
    else:
        await q_.message.reply_text(tr(uid, "correct") if ok else tr(uid, "wrong", ans=q["answer"]))
    data["idx"] += 1
    if data["idx"] < len(data["questions"]):
        set_session(uid, "quiz", data)
        await ask_question(update, uid)
        return
    await finish_quiz(update, uid, data)


async def finish_quiz(update: Update, uid: int, data: dict):
    score, total, kind, ref = data["score"], len(data["questions"]), data["kind"], data["ref"]
    set_session(uid, None)
    clear_messages(uid)
    msg = update.effective_message
    if kind == "placement":
        level = C.placement_level(data["by_level"])
        upd_child(uid, lesson_idx=C.first_lesson_index(level), placement_done=1)
        await msg.reply_text(tr(uid, "placement_done", score=score, total=total, level=level),
                             parse_mode=ParseMode.HTML, reply_markup=child_menu(uid))
        return
    table = "lesson_results" if kind == "lesson" else "module_results"
    col = "lesson_id" if kind == "lesson" else "module_id"
    # порог пропорционален числу вопросов (если вопрос на слух пришлось убрать)
    ratio = LESSON_PASS / LESSON_Q if kind == "lesson" else MODULE_PASS / MODULE_Q
    need = max(1, math.ceil(ratio * total))
    passed = score >= need
    db.execute(f"INSERT OR IGNORE INTO {table} (user_id, {col}) VALUES (?,?)", (uid, ref))
    db.execute(f"UPDATE {table} SET attempts=attempts+1, best=MAX(best, ?), passed=MAX(passed, ?) "
               f"WHERE user_id=? AND {col}=?", (score, int(passed), uid, ref))
    db.commit()
    if kind == "lesson":
        if not passed:
            await msg.reply_text(tr(uid, "lesson_fail", score=score, total=total, need=need), reply_markup=child_menu(uid))
            return
        les = C.LESSON_BY_ID[ref]
        for w, _ in les["words"]:
            add_srs(uid, w, "word", ref)
        for p in les["phrases"]:
            add_srs(uid, p, "phrase", ref)
        c = child(uid)
        new_idx = c["lesson_idx"] + 1
        upd_child(uid, lesson_idx=new_idx)
        await msg.reply_text(tr(uid, "lesson_pass", score=score, total=total), reply_markup=child_menu(uid))
        module_done = new_idx >= len(C.LESSONS) or C.LESSONS[new_idx]["module"] != les["module"]
        if module_done:
            upd_child(uid, pending_module=les["module"])
            await msg.reply_text(tr(uid, "module_ready", title=C.MODULE_BY_ID[les["module"]]["title"]))
    else:
        if passed:
            upd_child(uid, pending_module=None)
            await msg.reply_text(tr(uid, "module_pass", score=score, total=total), reply_markup=child_menu(uid))
            if child(uid)["lesson_idx"] >= len(C.LESSONS):
                await msg.reply_text(tr(uid, "course_done"))
        else:
            await msg.reply_text(tr(uid, "module_fail", score=score, total=total, need=need), reply_markup=child_menu(uid))


def add_srs(uid: int, item: str, kind: str, lesson_id: str):
    db.execute("INSERT OR IGNORE INTO srs (user_id, item, kind, lesson_id, box, due) VALUES (?,?,?,?,1,?)",
               (uid, item, kind, lesson_id, in_days(1)))
    db.commit()


def grade_srs(uid: int, item: str, correct: bool):
    row = db.execute("SELECT box FROM srs WHERE user_id=? AND item=?", (uid, item)).fetchone()
    if not row:
        return
    if correct:
        box = min(row["box"] + 1, 5)
        db.execute("UPDATE srs SET box=?, due=? WHERE user_id=? AND item=?", (box, in_days(SRS_DAYS[box]), uid, item))
    else:
        db.execute("UPDATE srs SET box=1, due=?, wrong=wrong+1 WHERE user_id=? AND item=?", (in_days(1), uid, item))
    db.commit()


# ================================================================ режимы ребёнка
async def start_placement(update: Update, uid: int):
    qs = []
    for text, opts, ok, level in C.PLACEMENT:
        options = opts[:]
        random.shuffle(options)
        qs.append({"type": "choose", "text": text, "options": options, "answer": opts[ok], "level": level})
    c = child(uid)
    await start_quiz(update, uid, "placement", "placement", qs,
                     tr(uid, "welcome", name=html.escape(c["name"]), n=len(qs)))


async def start_lesson(update: Update, uid: int):
    c = child(uid)
    if c["pending_module"]:
        mod = C.MODULE_BY_ID[c["pending_module"]]
        qs = build_quiz(uid, C.module_lessons(mod["id"]), MODULE_Q)
        await start_quiz(update, uid, "module", mod["id"], qs,
                         tr(uid, "module_header", title=mod["title"], n=len(qs), need=MODULE_PASS))
        return
    if c["lesson_idx"] >= len(C.LESSONS):
        await reply(update, tr(uid, "course_done"))
        return
    les = C.LESSONS[c["lesson_idx"]]
    clear_messages(uid)
    set_session(uid, "lesson", {"lesson_id": les["id"], "step": 0})
    await update.effective_message.reply_text(
        tr(uid, "lesson_header", n=c["lesson_idx"] + 1, total=len(C.LESSONS), level=les["level"], title=les["title"]),
        parse_mode=ParseMode.HTML, reply_markup=child_menu(uid))
    await lesson_turn(update, uid, "(Ребёнок открыл урок.)")


async def lesson_turn(update: Update, uid: int, child_text: str):
    mode, data = get_session(uid)
    if over(uid, "messages"):
        await reply(update, tr(uid, "limit"))
        return
    await update.effective_chat.send_action(ChatAction.TYPING)
    try:
        answer, _ = await run_ai(uid, "Урок", data, child_text)
    except Exception:
        log.exception("AI error")
        await reply(update, tr(uid, "error"))
        return
    bump(uid, "messages")
    save_pair(uid, child_text, answer)
    finished = data["step"] >= LESSON_STEPS
    extra = [(tr(uid, "btn_to_check"), "tocheck")] if finished else None
    await reply(update, answer or "…", listen_markup(uid, answer, extra))
    data["step"] += 1
    if finished:
        data["finished"] = True
    set_session(uid, "lesson", data)


async def start_check(update: Update, uid: int):
    mode, data = get_session(uid)
    if mode != "lesson" or not data.get("finished"):
        return
    les = C.LESSON_BY_ID[data["lesson_id"]]
    qs = build_quiz(uid, [les], LESSON_Q)
    await start_quiz(update, uid, "lesson", les["id"], qs,
                     tr(uid, "check_header", title=les["title"], n=len(qs), need=LESSON_PASS))


async def start_review(update: Update, uid: int):
    items = [r["item"] for r in due_items(uid, REVIEW_BATCH)]
    if not items:
        await reply(update, tr(uid, "review_none"))
        return
    clear_messages(uid)
    set_session(uid, "review", {"items": items, "graded": {}})
    await reply(update, tr(uid, "review_header", n=len(items)))
    await review_turn(update, uid, "(Ребёнок открыл повторение.)")


async def review_turn(update: Update, uid: int, child_text: str):
    mode, data = get_session(uid)
    if over(uid, "messages"):
        await reply(update, tr(uid, "limit"))
        return
    await update.effective_chat.send_action(ChatAction.TYPING)
    try:
        answer, calls = await run_ai(uid, "Повторение", data, child_text)
    except Exception:
        log.exception("AI error")
        await reply(update, tr(uid, "error"))
        return
    bump(uid, "messages")
    for call in calls:  # сервер обновляет расписание по отчёту AI
        item = call.get("item", "")
        if item in data["items"] and item not in data["graded"]:
            data["graded"][item] = bool(call.get("correct"))
            grade_srs(uid, item, bool(call.get("correct")))
    save_pair(uid, child_text, answer)
    if answer:
        await reply(update, answer, listen_markup(uid, answer))
    if len(data["graded"]) >= len(data["items"]):
        ok = sum(1 for v in data["graded"].values() if v)
        set_session(uid, None)
        clear_messages(uid)
        await reply(update, tr(uid, "review_done", ok=ok, total=len(data["items"])))
    else:
        set_session(uid, "review", data)


async def show_progress(update: Update, uid: int):
    c = child(uid)
    idx = min(c["lesson_idx"], len(C.LESSONS) - 1)
    les = C.LESSONS[idx]
    done = db.execute("SELECT COUNT(*) FROM lesson_results WHERE user_id=? AND passed=1", (uid,)).fetchone()[0]
    mods = db.execute("SELECT COUNT(*) FROM module_results WHERE user_id=? AND passed=1", (uid,)).fetchone()[0]
    srs = db.execute("SELECT COUNT(*) FROM srs WHERE user_id=?", (uid,)).fetchone()[0]
    due = db.execute("SELECT COUNT(*) FROM srs WHERE user_id=? AND due<=?", (uid, today())).fetchone()[0]
    await update.effective_message.reply_text(
        tr(uid, "progress", level=les["level"], n=c["lesson_idx"] + 1, total=len(C.LESSONS), title=les["title"],
           done=done, modules=mods, srs=srs, due=due, streak=c["streak"] or 0),
        parse_mode=ParseMode.HTML)


async def show_words(update: Update, uid: int):
    c = child(uid)
    les = C.LESSONS[min(c["lesson_idx"], len(C.LESSONS) - 1)]
    lines = [tr(uid, "words_title", title=les["title"])]
    lines += [f"{e or '•'} {w}" for w, e in les["words"]]
    lines += [""] + [f"💬 {p}" for p in les["phrases"]]
    await update.effective_message.reply_text("\n".join(lines))
    spoken = ". ".join(w for w, _ in les["words"]) + ". " + " ".join(les["phrases"])
    await send_voice(update, uid, spoken, words_mode=True, cache=True)


# ================================================================ админка
def admin_state(uid: int):
    r = db.execute("SELECT awaiting, data FROM admin_state WHERE user_id=?", (uid,)).fetchone()
    return (r["awaiting"], json.loads(r["data"] or "{}")) if r else (None, {})


def set_admin_state(uid: int, awaiting, data: dict | None = None):
    db.execute("INSERT OR REPLACE INTO admin_state (user_id, awaiting, data) VALUES (?,?,?)",
               (uid, awaiting, json.dumps(data or {}, ensure_ascii=False)))
    db.commit()


async def admin_add_start(update: Update, uid: int):
    set_admin_state(uid, "add_who")
    kb = ReplyKeyboardMarkup(
        [[KeyboardButton("📇 Выбрать из контактов", request_users=KeyboardButtonRequestUsers(
            request_id=1, user_is_bot=False, max_quantity=1, request_name=True))],
         ["❌ Отмена"]], resize_keyboard=True, one_time_keyboard=True)
    await update.effective_message.reply_text(
        "➕ <b>Новый ученик</b>\n\n"
        "📇 Выберите ребёнка (или родителя, с чьего телефона он учится) из контактов\n"
        "— или —\n🔢 пришлите его Telegram ID (он узнает его, написав боту /start).",
        parse_mode=ParseMode.HTML, reply_markup=kb)


async def admin_add_got_user(update: Update, uid: int, cid: int, name: str):
    if child(cid):
        set_admin_state(uid, None)
        await update.effective_message.reply_text("Этот ученик уже добавлен.", reply_markup=child_menu(uid))
        return
    set_admin_state(uid, "add_name", {"id": cid, "name": name})
    hint = f"\nИз контакта: <b>{html.escape(name)}</b> — нажмите кнопку или напишите другое." if name else ""
    kb = ReplyKeyboardMarkup([[name]] if name else [["❌ Отмена"]], resize_keyboard=True, one_time_keyboard=True)
    await update.effective_message.reply_text(f"Как зовут ребёнка?{hint}", parse_mode=ParseMode.HTML, reply_markup=kb)


async def admin_add_finish(update: Update, ctx, uid: int, data: dict):
    cid = data["id"]
    level = data["level"]
    placement_done = 0 if level == "test" else 1
    idx = 0 if level == "test" else C.first_lesson_index(level)
    db.execute("INSERT OR REPLACE INTO children (user_id, name, age, hint_lang, lesson_idx, placement_done, created) "
               "VALUES (?,?,?,?,?,?,?)", (cid, data["name"], data["age"], data["lang"], idx, placement_done, today()))
    db.commit()
    set_admin_state(uid, None)
    lvl = "тест уровня при первом входе" if level == "test" else level
    await update.effective_message.reply_text(
        f"✅ Ученик добавлен: <b>{html.escape(data['name'])}</b>, {data['age']} лет, "
        f"подсказки: {HINT_LANGS[data['lang']]}, уровень: {lvl}.", parse_mode=ParseMode.HTML,
        reply_markup=child_menu(uid))
    try:
        await ctx.bot.send_message(cid, T["granted"][data["lang"]])
    except Exception:
        await update.effective_message.reply_text(
            "ℹ️ Ребёнок ещё не писал боту. Пусть откроет бота и нажмёт /start — доступ уже есть.")


async def admin_children(update: Update):
    rows = db.execute("SELECT * FROM children WHERE user_id NOT IN (%s) ORDER BY created" %
                      ",".join(str(a) for a in ADMINS or {0})).fetchall()
    if not rows:
        await update.effective_message.reply_text("Учеников пока нет. Нажмите «➕ Добавить ребёнка».")
        return
    lines, kb = ["👶 <b>Ученики</b>\n"], []
    for c in rows:
        les = C.LESSONS[min(c["lesson_idx"], len(C.LESSONS) - 1)]
        st = "🧪 тест" if not c["placement_done"] else f"{les['level']} · урок {c['lesson_idx'] + 1}/{len(C.LESSONS)}"
        last = c["last_day"] or "ещё не занимался"
        lines.append(f"👤 <b>{html.escape(c['name'])}</b>, {c['age']} — {st} · 🔥{c['streak'] or 0} · {last}")
        kb.append([(f"👤 {c['name']}"[:40], f"ch:{c['user_id']}")])
    await update.effective_message.reply_text("\n".join(lines), parse_mode=ParseMode.HTML, reply_markup=ikb(kb))


async def admin_child_card(update: Update, cid: int, edit: bool = False):
    c = child(cid)
    if not c:
        await update.effective_message.reply_text("Ученик не найден.")
        return
    les = C.LESSONS[min(c["lesson_idx"], len(C.LESSONS) - 1)]
    results = db.execute("SELECT lesson_id, best, attempts FROM lesson_results WHERE user_id=? AND passed=1",
                         (cid,)).fetchall()
    avg = round(sum(r["best"] for r in results) / len(results) / LESSON_Q * 100) if results else 0
    mods = db.execute("SELECT module_id, best FROM module_results WHERE user_id=? AND passed=1", (cid,)).fetchall()
    srs_n = db.execute("SELECT COUNT(*) FROM srs WHERE user_id=?", (cid,)).fetchone()[0]
    due = db.execute("SELECT COUNT(*) FROM srs WHERE user_id=? AND due<=?", (cid, today())).fetchone()[0]
    weak = db.execute("SELECT item FROM srs WHERE user_id=? AND wrong>=2 ORDER BY wrong DESC LIMIT 8",
                      (cid,)).fetchall()
    u = usage_row(cid)
    text = (f"👤 <b>{html.escape(c['name'])}</b>, {c['age']} лет · ID <code>{cid}</code>\n"
            f"Подсказки: {HINT_LANGS.get(c['hint_lang'], c['hint_lang'])}\n\n"
            f"📍 Сейчас: {les['level']} · урок {c['lesson_idx'] + 1}/{len(C.LESSONS)} «{les['title']}»"
            + (" · <i>ждёт проверку модуля</i>" if c["pending_module"] else "") +
            ("\n🧪 Тест уровня ещё не пройден" if not c["placement_done"] else "") +
            f"\n✅ Пройдено уроков: {len(results)} (средний балл {avg}%)\n"
            f"🏆 Сдано модулей: {len(mods)}\n"
            f"🔁 В повторении: {srs_n} (на сегодня: {due})\n"
            f"⚠️ Трудные: {', '.join(r['item'] for r in weak) or 'нет'}\n"
            f"🔥 Дней подряд: {c['streak'] or 0} · последний раз: {c['last_day'] or '—'}\n"
            f"Сегодня: 💬 {u['messages']} сообщений · 🔊 {u['tts']} озвучек")
    kb = ikb([[("📈 Уровень", f"chlvl:{cid}"), ("🌐 Язык подсказок", f"chlang:{cid}")],
              [("🧪 Тест заново", f"chtest:{cid}"), ("🗑 Удалить", f"chdel:{cid}")]])
    if edit:
        await update.callback_query.edit_message_text(text, parse_mode=ParseMode.HTML, reply_markup=kb)
    else:
        await update.effective_message.reply_text(text, parse_mode=ParseMode.HTML, reply_markup=kb)


async def admin_callback(update: Update, ctx, uid: int, data: str) -> bool:
    q = update.callback_query
    if data.startswith("ch:"):
        await admin_child_card(update, int(data[3:]))
    elif data.startswith("chlvl:"):
        cid = data[6:]
        await q.edit_message_reply_markup(ikb([[(lv, f"setlvl:{cid}:{lv}") for lv in C.LEVELS]]))
    elif data.startswith("setlvl:"):
        _, cid, lv = data.split(":")
        upd_child(int(cid), lesson_idx=C.first_lesson_index(lv), pending_module=None, placement_done=1)
        set_session(int(cid), None)
        await admin_child_card(update, int(cid), edit=True)
    elif data.startswith("chlang:"):
        cid = data[7:]
        await q.edit_message_reply_markup(ikb([[(n, f"setlang:{cid}:{c}") for c, n in HINT_LANGS.items()]]))
    elif data.startswith("setlang:"):
        _, cid, code = data.split(":")
        upd_child(int(cid), hint_lang=code)
        await admin_child_card(update, int(cid), edit=True)
    elif data.startswith("chtest:"):
        cid = int(data[7:])
        upd_child(cid, placement_done=0)
        set_session(cid, None)
        await q.message.reply_text("🧪 При следующем входе ребёнок пройдёт тест уровня.")
    elif data.startswith("chdel:"):
        cid = data[6:]
        await q.edit_message_reply_markup(ikb([[("🗑 Да, удалить со всем прогрессом", f"chdelok:{cid}"),
                                                ("Отмена", f"ch:{cid}")]]))
    elif data.startswith("chdelok:"):
        cid = int(data[8:])
        for t in ("children", "lesson_results", "module_results", "srs", "session", "messages"):
            db.execute(f"DELETE FROM {t} WHERE user_id=?", (cid,))
        db.commit()
        await q.edit_message_text("🗑 Ученик удалён.")
    elif data.startswith("addage:"):
        st, d = admin_state(uid)
        d["age"] = int(data[7:])
        set_admin_state(uid, "add_lang", d)
        await q.edit_message_text(f"Возраст: {d['age']}. Язык подсказок?",
                                  reply_markup=ikb([[(n, f"addlang:{c}") for c, n in HINT_LANGS.items()]]))
    elif data.startswith("addlang:"):
        st, d = admin_state(uid)
        d["lang"] = data[8:]
        set_admin_state(uid, "add_level", d)
        await q.edit_message_text(
            "Уровень? «Тест» — бот сам определит уровень при первом входе.",
            reply_markup=ikb([[("🧪 Тест", "addlvl:test")], [(lv, f"addlvl:{lv}") for lv in C.LEVELS]]))
    elif data.startswith("addlvl:"):
        st, d = admin_state(uid)
        if "id" not in d:
            return True
        d["level"] = data[7:]
        await q.edit_message_reply_markup(None)
        await admin_add_finish(update, ctx, uid, d)
    else:
        return False
    return True


async def admin_text(update: Update, ctx, uid: int, text: str) -> bool:
    """Обработка текста админа. True — если сообщение обработано админкой."""
    if text == "❌ Отмена":
        set_admin_state(uid, None)
        await update.message.reply_text("Отменено.", reply_markup=child_menu(uid))
        return True
    if text == "👶 Дети":
        await admin_children(update)
        return True
    if text == "➕ Добавить ребёнка":
        await admin_add_start(update, uid)
        return True
    st, d = admin_state(uid)
    if st == "add_who":
        m = re.match(r"^(\d{5,15})\s*(.*)$", text)
        if not m:
            await update.message.reply_text("Пришлите ID цифрами или выберите из контактов. «❌ Отмена» — выйти.")
            return True
        await admin_add_got_user(update, uid, int(m.group(1)), m.group(2).strip())
        return True
    if st == "add_name":
        d["name"] = text.strip()[:40]
        set_admin_state(uid, "add_age", d)
        await update.message.reply_text(f"Имя: {d['name']}. Сколько лет?", reply_markup=child_menu(uid))
        await update.message.reply_text("Возраст:", reply_markup=ikb(
            [[(str(a), f"addage:{a}") for a in range(6, 10)], [(str(a), f"addage:{a}") for a in range(10, 13)]]))
        return True
    return False


async def on_users_shared(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    uid = update.effective_user.id
    if uid not in ADMINS or admin_state(uid)[0] != "add_who":
        return
    u = update.message.users_shared.users[0]
    name = " ".join(x for x in [getattr(u, "first_name", None), getattr(u, "last_name", None)] if x)
    await admin_add_got_user(update, uid, u.user_id, name)


# ================================================================ обработчики Telegram
async def gate(update: Update) -> bool:
    uid = update.effective_user.id
    ensure_admin_profile(uid)
    if child(uid):
        touch_streak(uid)
        return True
    code = (update.effective_user.language_code or "")[:2]
    l_ = "uz" if code == "uz" else "ru"
    if update.effective_message:
        await update.effective_message.reply_text(T["denied"][l_].format(id=uid), parse_mode=ParseMode.HTML)
    return False


async def cmd_start(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    if not await gate(update):
        return
    uid = update.effective_user.id
    c = child(uid)
    if not c["placement_done"]:
        await start_placement(update, uid)
        return
    if uid in ADMINS:
        await update.message.reply_text(
            "👑 Админ-панель: «👶 Дети» и «➕ Добавить ребёнка».\n"
            "Кнопки ученика сверху — чтобы самому попробовать уроки.", reply_markup=child_menu(uid))
        return
    await update.message.reply_text(tr(uid, "welcome_back", name=html.escape(c["name"])), reply_markup=child_menu(uid))


async def on_text(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    if not await gate(update):
        return
    uid = update.effective_user.id
    text = update.message.text.strip()
    if uid in ADMINS and await admin_text(update, ctx, uid, text):
        return
    await child_input(update, uid, text)


async def child_input(update: Update, uid: int, text: str):
    c = child(uid)
    if not c["placement_done"]:
        await start_placement(update, uid)
        return
    action = MENU_ACTIONS.get(text)
    mode, data = get_session(uid)
    if mode == "quiz" and action != "btn_progress":
        await reply(update, tr(uid, "answer_quiz_first"))
        return
    if action == "btn_lesson":
        return await start_lesson(update, uid)
    if action == "btn_review":
        return await start_review(update, uid)
    if action == "btn_progress":
        return await show_progress(update, uid)
    if action == "btn_words":
        return await show_words(update, uid)
    if mode == "lesson":
        if data.get("finished"):
            await reply(update, tr(uid, "press_check"), ikb([[(tr(uid, "btn_to_check"), "tocheck")]]))
            return
        return await lesson_turn(update, uid, text)
    if mode == "review":
        return await review_turn(update, uid, text)
    await reply(update, tr(uid, "press_lesson"))


async def on_voice(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    if not await gate(update):
        return
    uid = update.effective_user.id
    m = update.message
    media = m.voice or m.audio or m.video_note
    await update.effective_chat.send_action(ChatAction.TYPING)
    try:
        data = bytes(await (await media.get_file()).download_as_bytearray())
        text = await transcribe(data, "voice.ogg" if m.voice else "audio.mp4")
    except Exception:
        log.exception("Transcribe error")
        text = ""
    if not text:
        await m.reply_text(tr(uid, "voice_fail"))
        return
    await m.reply_text(tr(uid, "you_said", text=text))
    mode, _ = get_session(uid)
    if mode in ("lesson", "review"):
        await child_input(update, uid, f"[Ребёнок ответил голосом, распознано: «{text}»]")
    else:
        await child_input(update, uid, text)


async def on_button(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    q = update.callback_query
    uid = q.from_user.id
    await q.answer()
    if not child(uid) and uid not in ADMINS:
        return
    data = q.data
    if uid in ADMINS and await admin_callback(update, ctx, uid, data):
        return
    if data.startswith("qa:"):
        _, qi, oi = data.split(":")
        await on_quiz_answer(update, ctx, uid, int(qi), int(oi))
    elif data == "tocheck":
        await start_check(update, uid)
    elif data.startswith("say:"):
        row = db.execute("SELECT text FROM tts_text WHERE id=? AND user_id=?", (int(data[4:]), uid)).fetchone()
        if row:
            await send_voice(update, uid, row["text"])


async def post_init(app: Application):
    await app.bot.set_my_commands([("start", "Menu / Меню")])


def main():
    app = Application.builder().token(TELEGRAM_TOKEN).post_init(post_init).build()
    app.add_handler(CommandHandler(["start", "help", "menu"], cmd_start))
    app.add_handler(CallbackQueryHandler(on_button))
    app.add_handler(MessageHandler(filters.StatusUpdate.USERS_SHARED, on_users_shared))
    app.add_handler(MessageHandler(filters.VOICE | filters.AUDIO | filters.VIDEO_NOTE, on_voice))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, on_text))
    log.info("English bot started")
    app.run_polling()


if __name__ == "__main__":
    main()
