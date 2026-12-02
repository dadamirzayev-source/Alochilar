"""Сценарии ученика (узбекский): ежедневный отчёт, сдача домашки, повторение и ИИ-учитель."""
import asyncio
import logging
from collections import defaultdict
from html import escape as h

from aiogram import F, Router
from aiogram.filters import StateFilter
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import CallbackQuery, Message, ReactionTypeEmoji

from .. import ai, db
from ..config import config
from ..ui import (S_CANCEL, S_DONE, S_HOMEWORK, S_NO_LESSON, S_REPORT, S_REVIEW, S_SKIP, S_STOP, S_TUTOR,
                  cancel_kb, collect_kb, download, inline, parent_kb, parse_subjects, rating_kb, skip_kb,
                  stop_kb, student_kb, today, topic_kb)

log = logging.getLogger(__name__)
router = Router()
_locks: dict[int, asyncio.Lock] = defaultdict(asyncio.Lock)

RATING_HINT = "1 — umuman tushunmadim · 3 — qisman · 5 — to'liq tushundim"


class Report(StatesGroup):
    confirm = State()
    subjects = State()
    topic = State()
    rating = State()
    hw_given = State()
    hw_text = State()
    voice = State()


class HW(StatesGroup):
    collecting = State()
    status = State()
    explaining = State()


class Quiz(StatesGroup):
    answering = State()


class Tutor(StatesGroup):
    chatting = State()


class Review(StatesGroup):
    explain = State()
    rating = State()


async def _student(m: Message):
    user = await db.get_user(m.from_user.id)
    if not user:
        await m.answer("Avval ro'yxatdan o't: /start")
        return None
    return user if user["role"] == "student" else None


async def _menu(m: Message, text: str = "Yana nima qilamiz?") -> None:
    await m.answer(text, reply_markup=student_kb)


async def _answer_text(m: Message) -> str | None:
    """Текст сообщения или распознанный голос. None — не удалось распознать."""
    if m.voice:
        if not config.ai_enabled:
            return None
        await m.bot.send_chat_action(m.chat.id, "typing")
        try:
            text = await ai.transcribe(await download(m.bot, m.voice.file_id))
        except Exception:
            log.exception("Не удалось распознать голос")
            return None
        await m.answer(f"🎤 <i>{h(text)}</i>")
        return text
    return m.text or m.caption or ""


async def _mark_choice(c: CallbackQuery, choice: str) -> None:
    """Убирает кнопки под сообщением и дописывает выбранный ответ."""
    try:
        await c.message.edit_text(f"{c.message.html_text}\n➡️ <b>{h(choice)}</b>")
    except Exception:
        pass


# ================= кнопки меню (работают из любого состояния) =================

@router.message(F.text == S_REPORT)
async def report_start(m: Message, state: FSMContext) -> None:
    student = await _student(m)
    if not student:
        return
    await state.clear()
    d = today()
    if await db.get_report(student["id"], d):
        await _menu(m, "Bugungi hisobotni allaqachon yuborgansan ✅\n"
                       "Uy vazifasini bajargan bo'lsang, «📚 Uy vazifasi» orqali rasmini yubor.")
        return
    subjects = await db.subjects_for(student["id"], d)
    if subjects:
        await state.set_state(Report.confirm)
        await state.update_data(subjects=subjects)
        await m.answer(
            "📝 <b>Kunlik hisobot</b>\n\nJadval bo'yicha bugungi darslar:\n"
            + "\n".join(f"• {h(s)}" for s in subjects) + "\n\nTo'g'rimi?",
            reply_markup=inline([[("✅ Ha, to'g'ri", "rep:ok"), ("✏️ O'zgartirish", "rep:edit")],
                                 [("🏖 Bugun dars yo'q", "rep:off")]]),
        )
    else:
        await state.set_state(Report.subjects)
        await m.answer(
            "📝 <b>Kunlik hisobot</b>\n\nBugun qaysi fanlar bo'ldi? Vergul bilan yoz.\n"
            "Masalan: <i>Matematika, Ona tili, Ingliz tili</i>",
            reply_markup=cancel_kb,
        )


@router.message(F.text == S_HOMEWORK)
async def homework_start(m: Message, state: FSMContext) -> None:
    student = await _student(m)
    if not student:
        return
    await state.clear()
    rows = await db.open_homework(student["id"])
    if not rows:
        await _menu(m, "Topshirilmagan uy vazifasi yo'q 👍")
        return
    icon = {"assigned": "⏳", "partial": "🟡", "not_done": "❗"}
    await m.answer(
        "Qaysi vazifani topshirasan?",
        reply_markup=inline([[(f"{icon[r['status']]} {r['subject']}: {r['description'][:35]}", f"hw:{r['id']}")]
                             for r in rows]),
    )


@router.message(F.text == S_REVIEW)
async def review_start(m: Message, state: FSMContext) -> None:
    student = await _student(m)
    if not student:
        return
    await state.clear()
    due = await db.due_reviews(student["id"], today())
    if not due:
        await _menu(m, "Bugun takrorlanadigan mavzu yo'q 👍")
        return
    await state.update_data(queue=[r["id"] for r in due], i=0)
    await _ask_review(m, state)


@router.message(F.text == S_TUTOR)
async def tutor_start(m: Message, state: FSMContext) -> None:
    if not await _student(m) or not config.ai_enabled:
        return
    await state.clear()
    await state.set_state(Tutor.chatting)
    await state.update_data(history=[])
    await m.answer("🙋 Qaysi mavzuni tushunmading? Yoz, ovozli xabar yubor yoki darslik rasmini yubor.\n"
                   "Tugatganda «❌ Tugatish» ni bos.", reply_markup=stop_kb)


@router.message(StateFilter(Report, HW, Review, Quiz, Tutor), F.text.in_({S_CANCEL, S_STOP}))
async def cancel(m: Message, state: FSMContext) -> None:
    await state.clear()
    await _menu(m, "Bekor qilindi.")


# ================= ежедневный отчёт =================

@router.callback_query(Report.confirm, F.data.startswith("rep:"))
async def report_confirm(c: CallbackQuery, state: FSMContext) -> None:
    await c.answer()
    action = c.data.split(":")[1]
    if action == "ok":
        await _mark_choice(c, "Ha")
        await _begin_lessons(c.message, state)
    elif action == "edit":
        await _mark_choice(c, "O'zgartirish")
        await state.set_state(Report.subjects)
        await c.message.answer("Bugun bo'lgan fanlarni vergul bilan yoz:", reply_markup=cancel_kb)
    else:
        await _mark_choice(c, "Bugun dars yo'q")
        user = await db.get_user(c.from_user.id)
        await db.save_report(user["id"], today(), [], day_off=True)
        await state.clear()
        await _menu(c.message, "Yaxshi dam ol! 🏖")


@router.message(Report.subjects, F.text)
async def report_subjects(m: Message, state: FSMContext) -> None:
    subjects = parse_subjects(m.text)
    if not subjects:
        await m.answer("Fanlarni vergul bilan yoz, masalan: Matematika, Tarix")
        return
    await state.update_data(subjects=subjects)
    await _begin_lessons(m, state)


async def _begin_lessons(m: Message, state: FSMContext) -> None:
    await state.update_data(lessons=[], idx=0, cur={})
    await _ask_topic(m, state)


async def _ask_topic(m: Message, state: FSMContext) -> None:
    data = await state.get_data()
    subj = data["subjects"][data["idx"]]
    await state.set_state(Report.topic)
    await m.answer(f"📘 <b>{h(subj)}</b> ({data['idx'] + 1}/{len(data['subjects'])})\n\n"
                   "Bugun qaysi mavzuni o'tdingiz?", reply_markup=topic_kb)


@router.message(Report.topic, F.text)
async def report_topic(m: Message, state: FSMContext) -> None:
    data = await state.get_data()
    subj = data["subjects"][data["idx"]]
    if m.text == S_NO_LESSON:
        await _push_lesson(m, state, {"subject": subj, "cancelled": True})
        return
    await state.update_data(cur={"subject": subj, "topic": m.text.strip()[:200]})
    await state.set_state(Report.rating)
    await m.answer(f"Mavzuni qanchalik tushunding?\n<i>{RATING_HINT}</i>", reply_markup=rating_kb("rt"))


@router.callback_query(Report.rating, F.data.startswith("rt:"))
async def report_rating(c: CallbackQuery, state: FSMContext) -> None:
    await c.answer()
    n = int(c.data.split(":")[1])
    await _mark_choice(c, str(n))
    cur = (await state.get_data())["cur"]
    cur["understanding"] = n
    await state.update_data(cur=cur)
    await state.set_state(Report.hw_given)
    await c.message.answer("Uyga vazifa berildimi?",
                           reply_markup=inline([[("✅ Ha", "hg:1"), ("❌ Yo'q", "hg:0")]]))


@router.callback_query(Report.hw_given, F.data.startswith("hg:"))
async def report_hw_given(c: CallbackQuery, state: FSMContext) -> None:
    await c.answer()
    if c.data == "hg:1":
        await _mark_choice(c, "Ha")
        await state.set_state(Report.hw_text)
        await c.message.answer("Vazifani qisqacha yoz. Masalan: <i>45–46-mashqlar</i> yoki <i>12-band, savollarga javob</i>")
    else:
        await _mark_choice(c, "Yo'q")
        await _push_lesson(c.message, state, (await state.get_data())["cur"])


@router.message(Report.hw_text, F.text)
async def report_hw_text(m: Message, state: FSMContext) -> None:
    cur = (await state.get_data())["cur"]
    cur["hw"] = m.text.strip()[:300]
    await _push_lesson(m, state, cur)


async def _push_lesson(m: Message, state: FSMContext, lesson: dict) -> None:
    data = await state.get_data()
    lessons = data["lessons"] + [lesson]
    idx = data["idx"] + 1
    await state.update_data(lessons=lessons, idx=idx, cur={})
    if idx < len(data["subjects"]):
        await _ask_topic(m, state)
        return
    # Все предметы пройдены → голосовое объяснение самой «трудной» темы
    real = [(i, ls) for i, ls in enumerate(lessons) if not ls.get("cancelled")]
    if not real:
        await _finish_report(m, state, None)
        return
    vi, ls = min(real, key=lambda x: x[1]["understanding"])
    await state.update_data(voice_index=vi)
    await state.set_state(Report.voice)
    await m.answer(
        f"🎤 Oxirgi qadam!\n\n<b>{h(ls['subject'])}: «{h(ls['topic'])}»</b> mavzusini o'z so'zing bilan "
        "30–60 soniyada tushuntirib ber. Ovozli xabar yubor.",
        reply_markup=skip_kb,
    )


@router.message(Report.voice, F.voice)
async def report_voice(m: Message, state: FSMContext) -> None:
    await _finish_report(m, state, m.voice.file_id)


@router.message(Report.voice, F.text == S_SKIP)
async def report_voice_skip(m: Message, state: FSMContext) -> None:
    await _finish_report(m, state, None)


@router.message(Report.voice)
async def report_voice_other(m: Message) -> None:
    await m.answer("Iltimos, ovozli xabar yubor 🎤 yoki «⏭ O'tkazib yuborish» ni bos.")


async def _finish_report(m: Message, state: FSMContext, voice_id: str | None) -> None:
    data = await state.get_data()
    await state.clear()
    student = await db.get_user(m.chat.id)
    d = today()
    lessons = data.get("lessons", [])
    for ls in lessons:
        if ls.get("hw"):
            ls["due"] = await db.next_lesson_date(student["id"], ls["subject"], d)
    voice_index = data.get("voice_index") if voice_id else None
    saved = await db.save_report(student["id"], d, lessons, voice_file_id=voice_id, voice_index=voice_index)
    if not saved:
        await _menu(m, "Bugungi hisobot allaqachon saqlangan ✅")
        return
    report_id, lesson_ids = saved
    low = [ls for ls in lessons if not ls.get("cancelled") and ls["understanding"] <= db.LOW_UNDERSTANDING]
    hw_n = sum(1 for ls in lessons if ls.get("hw"))
    text = "✅ <b>Hisobot qabul qilindi! Rahmat</b> 👏"
    if low:
        text += ("\n\n🔁 Bu mavzularni 1, 3, 7 va 14 kundan keyin takrorlaymiz:\n"
                 + "\n".join(f"• {h(ls['subject'])}: {h(ls['topic'])}" for ls in low))
    if hw_n:
        text += f"\n\n📚 Uy vazifalari: {hw_n} ta. Bajargach, «📚 Uy vazifasi» orqali rasmini yubor."
    if not config.ai_enabled:
        await _menu(m, text)
        return
    await m.answer(text)

    # --- ИИ: оценка голосового объяснения ---
    if voice_id and voice_index is not None:
        ls = lessons[voice_index]
        try:
            await m.bot.send_chat_action(m.chat.id, "typing")
            transcript = await ai.transcribe(await download(m.bot, voice_id))
            g = await ai.grade_explanation(ls["subject"], ls["topic"], transcript)
            await db.save_voice_grade(report_id, g["score"], g.get("summary_ru", ""))
            await m.answer(f"🎤 Tushuntirishing: <b>{g['score']}/100</b>\n{h(g.get('feedback_uz', ''))}")
        except Exception:
            log.exception("Не удалось оценить голосовое объяснение")

    # --- ИИ: вопросы по темам дня ---
    real = [{"lesson_id": lid, "subject": ls["subject"], "topic": ls["topic"]}
            for lid, ls in zip(lesson_ids, lessons) if not ls.get("cancelled")]
    if real:
        await _start_quiz(m, state, student, real)
    else:
        await _menu(m)


async def _start_quiz(m: Message, state: FSMContext, student, lessons: list[dict]) -> None:
    await m.answer("🧠 Endi bugungi mavzulardan bir nechta savol. Tayyorlayapman…")
    await m.bot.send_chat_action(m.chat.id, "typing")
    try:
        questions = await ai.make_quiz(lessons, student["grade"])
    except Exception:
        log.exception("Не удалось составить вопросы")
        questions = []
    if not questions:
        await _menu(m)
        return
    await state.set_state(Quiz.answering)
    await state.update_data(questions=questions, i=0, scores=[])
    await m.answer(f"Jami {len(questions)} ta savol: har bir mavzu bo'yicha {config.questions_per_topic} ta "
                   "(asosiy, tushunish, amaliy).\nJavobni yoz yoki ovozli xabar yubor. "
                   "Kitobga qarama — o'zing javob ber 💪", reply_markup=stop_kb)
    await _ask_quiz(m, state)


async def _ask_quiz(m: Message, state: FSMContext) -> None:
    data = await state.get_data()
    q = data["questions"][data["i"]]
    level = ai.LEVEL_UZ.get(q.get("level", ""), "")
    head = f"❓ <b>{data['i'] + 1}/{len(data['questions'])}</b>" + (f" · {level}" if level else "")
    if q.get("subject"):
        head += f"\n📘 {h(q['subject'])}: {h(q.get('topic') or '')}"
    await m.answer(f"{head}\n\n{h(q['question'])}")


@router.message(Quiz.answering, F.text | F.voice)
async def quiz_answer(m: Message, state: FSMContext) -> None:
    answer = await _answer_text(m)
    if not answer:
        await m.answer("Tushunmadim 😕 Javobni yozib yubor.")
        return
    data = await state.get_data()
    q = data["questions"][data["i"]]
    await m.bot.send_chat_action(m.chat.id, "typing")
    try:
        g = await ai.grade_answer(q["question"], q["expected"], answer)
    except Exception:
        log.exception("Не удалось оценить ответ")
        await m.answer("Hozir tekshira olmadim, keyingi savolga o'tamiz.")
        g = None
    if g:
        student = await db.get_user(m.from_user.id)
        await db.add_quiz_answer(student["id"], q["lesson_id"], q["question"], answer, g["score"],
                                 g.get("feedback_uz", ""), g.get("error_ru"))
        if g["score"] < 60:
            await db.schedule_review(student["id"], q["lesson_id"], today())
        await m.answer(f"{'✅' if g['score'] >= 60 else '❌'} <b>{g['score']}/100</b>\n{h(g.get('feedback_uz', ''))}")
    scores = data["scores"] + ([g["score"]] if g else [])
    i = data["i"] + 1
    await state.update_data(i=i, scores=scores)
    if i < len(data["questions"]):
        await _ask_quiz(m, state)
        return
    await state.clear()
    if scores:
        avg = round(sum(scores) / len(scores))
        await _menu(m, f"🏁 <b>Natija: {avg}/100</b>\n"
                       + ("Ajoyib! 👏" if avg >= 80 else "Yaxshi, lekin ba'zi joylarni takrorlaymiz." if avg >= 60
                          else "Bu mavzular hali qiyin. «🙋 Tushunmadim» orqali birga tushunib olamiz."))
    else:
        await _menu(m)


# ================= сдача домашки =================

@router.callback_query(F.data.startswith("hw:"))
async def homework_pick(c: CallbackQuery, state: FSMContext) -> None:
    await c.answer()
    user = await db.get_user(c.from_user.id)
    hw = await db.get_homework(int(c.data.split(":")[1]))
    if not user or not hw or hw["student_id"] != user["id"]:
        return
    await _mark_choice(c, f"{hw['subject']}")
    await state.clear()
    await state.set_state(HW.collecting)
    await state.update_data(hw_id=hw["id"], photos=[], voices=[])
    await c.message.answer(
        f"📚 <b>{h(hw['subject'])}</b>: {h(hw['description'])}\n\n"
        "Bajarilgan vazifa rasmini yubor 📷 (og'zaki vazifa bo'lsa — ovozli xabar 🎤).\n"
        "Hammasini yuborgach, «✅ Tayyor» ni bos.",
        reply_markup=collect_kb,
    )


@router.message(HW.collecting, F.text == S_DONE)
async def homework_done(m: Message, state: FSMContext) -> None:
    data = await state.get_data()
    if not data.get("photos") and not data.get("voices"):
        await m.answer("Avval vazifa rasmini yoki ovozli xabar yubor.")
        return
    await state.set_state(HW.status)
    await m.answer("Vazifani to'liq bajardingmi?",
                   reply_markup=inline([[("✅ To'liq", "hs:done"), ("🟡 Qisman", "hs:partial")]]))


@router.message(HW.collecting, F.photo | F.voice | F.document)
async def homework_collect(m: Message, state: FSMContext) -> None:
    if m.document and not (m.document.mime_type or "").startswith("image/"):
        await m.answer("Iltimos, rasm yoki ovozli xabar yubor.")
        return
    async with _locks[m.from_user.id]:  # альбом приходит пачкой
        data = await state.get_data()
        photos, voices = list(data.get("photos", [])), list(data.get("voices", []))
        if m.photo:
            photos.append(m.photo[-1].file_id)
        elif m.document:
            photos.append(m.document.file_id)
        else:
            voices.append(m.voice.file_id)
        await state.update_data(photos=photos, voices=voices)
    try:
        await m.react([ReactionTypeEmoji(emoji="👍")])
    except Exception:
        pass


@router.callback_query(HW.status, F.data.startswith("hs:"))
async def homework_status(c: CallbackQuery, state: FSMContext) -> None:
    await c.answer()
    status = c.data.split(":")[1]
    await _mark_choice(c, "To'liq" if status == "done" else "Qisman")
    data = await state.get_data()
    photos = data.get("photos", [])
    await db.submit_homework(data["hw_id"], status, photos, data.get("voices", []))
    await state.clear()
    done_text = ("Vazifa qabul qilindi ✅ Barakalla!" if status == "done"
                 else "Qabul qilindi 🟡 Qolganini tugatgach, yana yubor.")
    if not (config.ai_enabled and photos):
        await _menu(c.message, done_text)
        return
    await c.message.answer(done_text + "\n\n⏳ Endi vazifangni tekshiraman…")
    await c.bot.send_chat_action(c.message.chat.id, "typing")
    hw = await db.get_homework(data["hw_id"])
    try:
        images = [await download(c.bot, f) for f in photos[:6]]
        res = await ai.check_homework(hw["subject"], hw["description"], images)
    except Exception:
        log.exception("Не удалось проверить домашку")
        await _menu(c.message, "Hozir tekshira olmadim, lekin vazifa saqlandi ✅")
        return
    await db.save_homework_ai(hw["id"], res["score"], res)
    lines = [f"{'✅' if res['score'] >= 80 else '🟡'} <b>Tekshiruv: {res['score']}/100</b>"]
    if res.get("summary_uz"):
        lines.append(h(res["summary_uz"]))
    for e in (res.get("errors") or [])[:6]:
        lines.append(f"❗ <b>{h(str(e.get('where', '')))}</b>: {h(str(e.get('issue_uz', '')))}\n"
                     f"💡 {h(str(e.get('hint_uz', '')))}")
    if res.get("errors"):
        lines.append("Xatolarni o'zing tuzat va qayta yubor 💪")
    await c.message.answer("\n\n".join(lines))
    if res.get("explain_question_uz"):
        await state.set_state(HW.explaining)
        await state.update_data(hw_id=hw["id"], q=res["explain_question_uz"], expected=res.get("explain_expected", ""))
        await c.message.answer(f"🎤 {h(res['explain_question_uz'])}\n\nYozib yoki ovozli xabar bilan javob ber.",
                               reply_markup=stop_kb)
    else:
        await _menu(c.message)


@router.message(HW.explaining, F.text | F.voice)
async def homework_explain(m: Message, state: FSMContext) -> None:
    answer = await _answer_text(m)
    if not answer:
        await m.answer("Tushunmadim 😕 Javobni yozib yubor.")
        return
    data = await state.get_data()
    await state.clear()
    try:
        g = await ai.grade_answer(data["q"], data["expected"], answer)
    except Exception:
        log.exception("Не удалось оценить объяснение домашки")
        await _menu(m, "Rahmat! Javobing saqlandi.")
        return
    await db.save_explain_score(data["hw_id"], g["score"])
    await _menu(m, f"{'✅' if g['score'] >= 60 else '❌'} <b>{g['score']}/100</b>\n{h(g.get('feedback_uz', ''))}")


# ================= репетитор =================

@router.message(Tutor.chatting, F.text | F.voice | F.photo)
async def tutor_chat(m: Message, state: FSMContext) -> None:
    text = await _answer_text(m)
    if text is None:
        await m.answer("Tushunmadim 😕 Yozib yubor.")
        return
    images = [await download(m.bot, m.photo[-1].file_id)] if m.photo else []
    await m.bot.send_chat_action(m.chat.id, "typing")
    history = (await state.get_data()).get("history", [])
    try:
        reply = await ai.tutor_reply(history, text, images)
    except Exception:
        log.exception("Ошибка репетитора")
        await m.answer("Hozir javob bera olmadim, birozdan keyin qayta urinib ko'r.")
        return
    history += [{"role": "user", "content": ("[rasm] " if images else "") + text},
                {"role": "assistant", "content": reply}]
    await state.update_data(history=history[-12:])
    await m.answer(h(reply))


# ================= повторение =================

async def _ask_review(m: Message, state: FSMContext) -> None:
    data = await state.get_data()
    lesson = await db.get_lesson(data["queue"][data["i"]])
    await state.set_state(Review.explain)
    await m.answer(
        f"🔁 <b>Takrorlash {data['i'] + 1}/{len(data['queue'])}</b>\n"
        f"📘 {h(lesson['subject'])}: «{h(lesson['topic'] or '')}» ({lesson['lesson_date'].strftime('%d.%m')})\n\n"
        "Bu mavzuni eslaysanmi? Ovozli xabar bilan qisqacha tushuntir 🎤 (yoki yozib yubor).",
        reply_markup=cancel_kb,
    )


@router.message(Review.explain, F.voice | F.text)
async def review_explain(m: Message, state: FSMContext) -> None:
    await state.update_data(voice=m.voice.file_id if m.voice else None, text=m.text)
    await state.set_state(Review.rating)
    await m.answer(f"Endi bu mavzuni qanchalik bilasan?\n<i>{RATING_HINT}</i>", reply_markup=rating_kb("rr"))


@router.callback_query(Review.rating, F.data.startswith("rr:"))
async def review_rating(c: CallbackQuery, state: FSMContext) -> None:
    await c.answer()
    n = int(c.data.split(":")[1])
    await _mark_choice(c, str(n))
    data = await state.get_data()
    user = await db.get_user(c.from_user.id)
    lesson_id = data["queue"][data["i"]]
    await db.log_review(user["id"], lesson_id, n, data.get("voice"), data.get("text"))
    await db.advance_review(user["id"], lesson_id, n >= 4, today())
    i = data["i"] + 1
    if i < len(data["queue"]):
        await state.update_data(i=i, voice=None, text=None)
        await _ask_review(c.message, state)
    else:
        await state.clear()
        await _menu(c.message, "Takrorlash tugadi 👏 Ertaga yana davom etamiz!")


# ================= всё остальное =================

@router.message(StateFilter(None))
async def fallback(m: Message) -> None:
    user = await db.get_user(m.from_user.id)
    if not user:
        await m.answer("Boshlash uchun /start bos. / Нажмите /start, чтобы начать.")
    elif user["role"] == "student":
        await _menu(m, "Menyudan kerakli bo'limni tanla 👇")
    else:
        await m.answer("Выберите действие в меню 👇", reply_markup=parent_kb)
