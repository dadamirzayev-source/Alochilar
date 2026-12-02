"""ИИ-учитель на OpenAI. Работает, только если в .env указан OPENAI_API_KEY.

Ученику ИИ пишет на узбекском (латиница), родителю — на русском.
Главное правило: не давать готовых ответов на домашнее задание.
"""
import base64
import json
import logging
import re

from .config import config

log = logging.getLogger(__name__)
_client = None

BASE = (
    "Ты — USTOZ, доброжелательный и требовательный школьный наставник. Ученику пишешь только на узбекском "
    "языке (латиница), просто и по-доброму, с учётом его возраста. Ты развиваешь самостоятельность: никогда не "
    "решаешь домашнее задание за ученика и не пишешь готовых ответов на него — только подсказки и наводящие "
    "вопросы. Не обсуждай темы, не связанные с учёбой."
)


def client():
    global _client
    if _client is None:
        from openai import AsyncOpenAI
        _client = AsyncOpenAI(api_key=config.openai_api_key)
    return _client


def _parse(raw: str) -> dict:
    raw = re.sub(r"^```(?:json)?\s*|\s*```$", "", (raw or "").strip())
    try:
        return json.loads(raw)
    except json.JSONDecodeError:
        a, b = raw.find("{"), raw.rfind("}")
        if a != -1 and b > a:
            try:
                return json.loads(raw[a:b + 1])
            except json.JSONDecodeError:
                pass
    log.error("Невалидный JSON от модели: %s", raw[:300])
    return {}


async def _chat(system: str, text: str, images: list[bytes] | None = None, history: list[dict] | None = None,
                json_mode: bool = False) -> str:
    content: list[dict] | str = text
    if images:
        content = [{"type": "text", "text": text}] + [
            {"type": "image_url",
             "image_url": {"url": "data:image/jpeg;base64," + base64.b64encode(i).decode(), "detail": "high"}}
            for i in images
        ]
    kw = {"response_format": {"type": "json_object"}} if json_mode else {}
    resp = await client().chat.completions.create(
        model=config.ai_model,
        messages=[{"role": "system", "content": system}, *(history or []), {"role": "user", "content": content}],
        **kw,
    )
    return resp.choices[0].message.content or ""


async def _json(system: str, text: str, images: list[bytes] | None = None) -> dict:
    return _parse(await _chat(system, text, images, json_mode=True))


def _score(v) -> int:
    try:
        return max(0, min(100, int(v)))
    except (TypeError, ValueError):
        return 0


# ---------------- голос ----------------

async def transcribe(audio: bytes) -> str:
    """Распознаёт голосовое Telegram (OGG/Opus). Пробует несколько вариантов, пока не получится."""
    attempts = [(config.transcribe_model, "uz"), (config.transcribe_model, None)]
    if config.transcribe_model != "whisper-1":
        attempts += [("whisper-1", "uz"), ("whisper-1", None)]
    last: Exception | None = None
    for model, lang in attempts:
        try:
            kw = {"language": lang} if lang else {}
            resp = await client().audio.transcriptions.create(
                model=model, file=("voice.ogg", audio, "audio/ogg"), **kw
            )
            text = (getattr(resp, "text", "") or "").strip()
            if text:
                return text
            log.warning("Пустое распознавание: модель %s, язык %s", model, lang)
        except Exception as e:  # noqa: BLE001 — пробуем следующий вариант
            last = e
            log.warning("Распознавание не удалось (модель %s, язык %s): %s", model, lang, e)
    raise last or RuntimeError("Голос не распознан")


# ---------------- проверка домашки ----------------

HOMEWORK = BASE + """

Проверь домашнее задание по фотографиям.
- Найди ошибки и укажи, где они (номер задачи / строка).
- НЕ пиши правильные ответы и решения. Дай подсказку: какое правило вспомнить, где искать ошибку.
- Оцени, сделано ли задание целиком.
- Задай один вопрос, чтобы ученик объяснил ход решения одной из задач (так видно, решал ли он сам).
- Если на фото не домашнее задание или ничего не разобрать — так и скажи, score = 0.

Верни строго JSON:
{"completed": true/false, "score": 0-100,
 "errors": [{"where": "...", "issue_uz": "...", "hint_uz": "..."}],
 "summary_uz": "итог ученику, с поддержкой",
 "explain_question_uz": "Yechimingni tushuntir: ...",
 "explain_expected": "по-русски: что должно быть в хорошем объяснении",
 "summary_ru": "1–2 предложения для родителя",
 "errors_ru": ["ошибка по-русски для родителя"]}"""


async def check_homework(subject: str, description: str, images: list[bytes]) -> dict:
    data = await _json(HOMEWORK, f"Предмет: {subject}\nЗадание: {description}", images)
    data["score"] = _score(data.get("score"))
    return data


# ---------------- вопросы по темам дня ----------------

QUIZ = BASE + """

Ученик {grade}-го класса написал, какие темы прошёл сегодня. Для КАЖДОЙ темы составь РОВНО {per_topic}
вопроса разного уровня, чтобы понять реальный уровень знаний:
1. level = "basic" — знает ли главное правило, определение или факт темы;
2. level = "understanding" — понимает ли суть: «почему так?», «объясни своими словами», «приведи свой пример»;
3. level = "practice" — может ли применить: небольшая задача или упражнение, которое решается в уме
   или на листке за 1–3 минуты (ответ — число, слово, предложение или короткое решение).
Вопросы должны быть понятны без учебника, подходить по возрасту и не повторять друг друга.
Если тема написана неясно — задавай вопросы по самой вероятной трактовке.

Верни строго JSON:
{{"questions": [{{"lesson_id": 1, "level": "basic", "question": "на узбекском",
  "expected": "по-русски: правильный ответ и критерии оценки"}}]}}"""

LEVEL_UZ = {"basic": "Asosiy", "understanding": "Tushunish", "practice": "Amaliy"}


async def make_quiz(lessons: list[dict], grade: int | None) -> list[dict]:
    per_topic = config.questions_per_topic
    data = await _json(QUIZ.format(grade=grade or "?", per_topic=per_topic), json.dumps(lessons, ensure_ascii=False))
    valid = {ls["lesson_id"]: ls for ls in lessons}
    by_lesson: dict[int, list[dict]] = {lid: [] for lid in valid}
    for q in data.get("questions", []):
        try:
            lid = int(q.get("lesson_id"))
        except (TypeError, ValueError):
            continue
        if lid in valid and q.get("question") and len(by_lesson[lid]) < per_topic:
            by_lesson[lid].append({
                "lesson_id": lid,
                "subject": valid[lid]["subject"],
                "topic": valid[lid]["topic"],
                "level": str(q.get("level", "")),
                "question": str(q["question"]),
                "expected": str(q.get("expected", "")),
            })
    # по порядку тем: сначала все вопросы первой темы, потом второй и т.д.
    return [q for lid in valid for q in by_lesson[lid]]


GRADE = BASE + """

Оцени ответ ученика. Засчитывай ответ своими словами, если суть верна. Ответ мог быть распознан из голоса
с ошибками — не снижай за это оценку.

Верни строго JSON:
{"score": 0-100,
 "feedback_uz": "коротко ученику: что верно, что нет; если ошибка — кратко объясни правильную мысль",
 "error_ru": "одна фраза для родителя, в чём ошибка; пусто, если всё верно"}"""


async def grade_answer(question: str, expected: str, answer: str) -> dict:
    data = await _json(GRADE, json.dumps(
        {"question": question, "expected": expected, "student_answer": answer}, ensure_ascii=False))
    data["score"] = _score(data.get("score"))
    return data


EXPLAIN = BASE + """

Ученик голосом объяснил тему своими словами (текст распознан автоматически, возможны ошибки распознавания).
Оцени, насколько он понимает тему: 0 — не понимает / говорит не о том, 100 — понимает и объясняет ясно.

Верни строго JSON: {"score": 0-100, "feedback_uz": "2–3 предложения ученику: что хорошо, что уточнить",
 "summary_ru": "одна фраза для родителя"}"""


async def grade_explanation(subject: str, topic: str, transcript: str) -> dict:
    data = await _json(EXPLAIN, f"Предмет: {subject}\nТема: {topic}\nОбъяснение ученика: {transcript}")
    data["score"] = _score(data.get("score"))
    return data


# ---------------- репетитор ----------------

TUTOR = BASE + """

Сейчас ты репетитор: ученик не понял тему.
- Объясни на узбекском простыми словами, с примером из жизни.
- Если он снова не понял — объясни по-другому (аналогия, пошагово, другой пример).
- Если просит решить домашнее задание — не решай, а разбери похожий пример.
- Пиши коротко, не больше 8–10 предложений, без markdown. В конце — один короткий вопрос на понимание."""


async def tutor_reply(history: list[dict], text: str, images: list[bytes] | None = None) -> str:
    return (await _chat(TUTOR, text or "Rasmdagi mavzuni tushuntirib bering", images, history)).strip()


# ---------------- советы родителю ----------------

PARENT = """Ты — помощник родителя. По данным учебного дня ребёнка дай 2–4 конкретных совета на русском:
что похвалить, на что обратить внимание, что сделать вечером или завтра (например, «попросите рассказать
правило X своими словами»). Не повторяй цифры, без общих фраз. Тон спокойный: цель — самостоятельность
ребёнка, а не слежка.

Верни строго JSON: {"tips": ["...", "..."]}"""


async def parent_tips(data: dict) -> list[str]:
    res = await _json(PARENT, json.dumps(data, ensure_ascii=False, default=str))
    return [str(x) for x in res.get("tips", [])][:4]
