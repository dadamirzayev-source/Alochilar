"""Меню родителя (русский): отчёты, расписание, дети."""
from datetime import date
from html import escape as h

from aiogram import Bot, F, Router
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import CallbackQuery, InputMediaPhoto, Message

from .. import db, reports
from ..config import config
from ..ui import (P_ADD, P_ADD_PARENT, P_KIDS, P_TIMETABLE, P_TODAY, P_WEEK, RU_DAYS, RU_DAYS_SHORT, answer_long, inline,
                  parent_kb, parse_subjects, send_long, today)

router = Router()


class TT(StatesGroup):
    waiting = State()


class EditKid(StatesGroup):
    name = State()
    grade = State()


async def _parent(user_tg_id: int):
    user = await db.get_user(user_tg_id)
    return user if user and user["role"] == "parent" else None


async def _kids(m: Message, parent):
    kids = await db.children(parent["id"])
    if not kids:
        await m.answer("Пока ни один ребёнок не подключён. Нажмите «➕ Добавить ребёнка».", reply_markup=parent_kb)
    return kids


def media_kb(student_id: int, d: date):
    return inline([[("📎 Фото домашки и голосовые", f"media:{student_id}:{d.isoformat()}")]])


async def send_daily(bot: Bot, chat_id: int, kid, d: date) -> None:
    text, has_media = await reports.build_daily(kid, d)
    await send_long(bot, chat_id, text, media_kb(kid["id"], d) if has_media else None)


# ---------- меню ----------

@router.message(F.text == P_ADD)
async def add_child(m: Message, state: FSMContext) -> None:
    parent = await _parent(m.from_user.id)
    if not parent:
        return
    await state.clear()
    code = await db.create_invite(parent["id"])
    me = await m.bot.me()
    await m.answer(
        "Отправьте ребёнку эту ссылку — по ней он сразу зарегистрируется:\n"
        f"https://t.me/{me.username}?start={code}\n\n"
        f"Или пусть откроет @{me.username}, выберет «Men o'quvchiman» и введёт код: <code>{code}</code>\n\n"
        "Код одноразовый. Для второго ребёнка создайте новый.",
        disable_web_page_preview=True,
    )


@router.message(F.text == P_ADD_PARENT)
async def add_parent(m: Message, state: FSMContext) -> None:
    parent = await _parent(m.from_user.id)
    if not parent:
        return
    await state.clear()
    if not await _kids(m, parent):
        return
    code = await db.create_invite(parent["id"], kind="parent")
    me = await m.bot.me()
    await m.answer(
        "Отправьте эту ссылку второму родителю (например, маме или папе):\n"
        f"https://t.me/{me.username}?start={code}\n\n"
        "По ней он увидит всех ваших детей: ежедневные и недельные отчёты, уведомления, фото домашки. "
        "Детей, которых вы добавите позже, он тоже будет видеть.\n\n"
        "Ссылка одноразовая — отправляйте только тому, кому доверяете.",
        disable_web_page_preview=True,
    )


@router.message(F.text == P_KIDS)
async def list_kids(m: Message, state: FSMContext) -> None:
    parent = await _parent(m.from_user.id)
    if not parent:
        return
    await state.clear()
    for k in await _kids(m, parent):
        parents = await db.parents_of(k["id"])
        others = [p for p in parents if p["id"] != parent["id"]]
        text = (f"🎒 <b>{h(k['name'])}</b>, {k['grade']} класс\n"
                f"Родители: {h(', '.join(p['name'] for p in parents))}")
        buttons = [[("✏️ Имя", f"kname:{k['id']}"), ("🎓 Класс", f"kgrade:{k['id']}")],
                   [("🗓 Расписание", f"ttk:{k['id']}")],
                   [("🗑 Удалить ребёнка", f"kdel:{k['id']}")]]
        if others:
            buttons.insert(0, [("🔕 Перестать получать его отчёты", f"kunl:{k['id']}")])
        await m.answer(text, reply_markup=inline(buttons))


@router.callback_query(F.data.startswith("kdel:") | F.data.startswith("kunl:"))
async def kid_action_confirm(c: CallbackQuery) -> None:
    await c.answer()
    parent = await _parent(c.from_user.id)
    action, kid_id = c.data.split(":")
    if not parent or not await db.is_parent_of(parent["id"], int(kid_id)):
        return
    kid = await db.get_user_by_id(int(kid_id))
    if action == "kdel":
        text = (f"⚠️ Удалить <b>{h(kid['name'])}</b> из бота?\n\n"
                "Будут удалены <b>все его данные</b>: отчёты, уроки, домашние задания, фото, оценки, "
                "расписание. Другие родители тоже перестанут его видеть. <b>Отменить это нельзя.</b>\n\n"
                "Чтобы снова подключить ребёнка, нужно будет отправить ему новую ссылку — всё начнётся с нуля.")
        yes = ("🗑 Да, удалить навсегда", f"kdel!:{kid_id}")
    else:
        text = (f"Перестать получать отчёты о <b>{h(kid['name'])}</b>?\n"
                "Данные ребёнка сохранятся, другие родители продолжат получать отчёты.")
        yes = ("🔕 Да, отключить", f"kunl!:{kid_id}")
    await c.message.answer(text, reply_markup=inline([[yes], [("Отмена", "kcancel")]]))


@router.callback_query(F.data == "kcancel")
async def kid_action_cancel(c: CallbackQuery) -> None:
    await c.answer("Отменено")
    try:
        await c.message.edit_text(c.message.html_text + "\n\n➡️ Отменено")
    except Exception:
        pass


@router.callback_query(F.data.startswith("kdel!:") | F.data.startswith("kunl!:"))
async def kid_action_do(c: CallbackQuery) -> None:
    await c.answer()
    parent = await _parent(c.from_user.id)
    action, kid_id = c.data.split(":")
    kid_id = int(kid_id)
    if not parent or not await db.is_parent_of(parent["id"], kid_id):
        return
    kid = await db.get_user_by_id(kid_id)
    if action == "kunl!":
        await db.unlink(parent["id"], kid_id)
        await c.message.edit_text(f"🔕 Вы больше не получаете отчёты о {h(kid['name'])}.")
        return
    others = [p for p in await db.parents_of(kid_id) if p["id"] != parent["id"]]
    await db.delete_student(kid_id)
    await c.message.edit_text(f"🗑 {h(kid['name'])} удалён из бота вместе со всеми данными.")
    for p in others:
        try:
            await c.bot.send_message(p["tg_id"], f"🗑 {h(parent['name'])} удалил(а) {h(kid['name'])} из бота.")
        except Exception:
            pass
    try:
        await c.bot.send_message(kid["tg_id"], "Siz USTOZ botidan o'chirildingiz. Savollar bo'lsa, ota-onangizga murojaat qiling.")
    except Exception:
        pass


@router.message(F.text == P_TODAY)
async def today_report(m: Message, state: FSMContext) -> None:
    parent = await _parent(m.from_user.id)
    if not parent:
        return
    await state.clear()
    for kid in await _kids(m, parent):
        await send_daily(m.bot, m.chat.id, kid, today())


@router.message(F.text == P_WEEK)
async def week_report(m: Message, state: FSMContext) -> None:
    parent = await _parent(m.from_user.id)
    if not parent:
        return
    await state.clear()
    for kid in await _kids(m, parent):
        await answer_long(m, await reports.build_weekly(kid, today()))


# ---------- фото и голосовые за день ----------

@router.callback_query(F.data.startswith("media:"))
async def show_media(c: CallbackQuery) -> None:
    await c.answer()
    parent = await _parent(c.from_user.id)
    _, kid_id, d = c.data.split(":")
    if not parent or not await db.is_parent_of(parent["id"], int(kid_id)):
        return
    kid = await db.get_user_by_id(int(kid_id))
    items = await reports.daily_media(kid, date.fromisoformat(d))
    if not items:
        await c.message.answer("За этот день файлов нет.")
        return
    for kind, ids, caption in items:
        if kind == "photo":
            for i in range(0, len(ids), 10):  # в одном альбоме максимум 10 фото
                group = [InputMediaPhoto(media=fid, caption=caption if j == 0 else None)
                         for j, fid in enumerate(ids[i:i + 10])]
                await c.bot.send_media_group(c.message.chat.id, group)
        else:
            for fid in ids:
                await c.bot.send_voice(c.message.chat.id, fid, caption=caption)


# ---------- расписание ----------

async def _show_timetable(m: Message, kid) -> None:
    tt = await db.get_timetable(kid["id"])
    days = sorted(config.school_days)
    lines = [f"🗓 <b>Расписание: {h(kid['name'])}</b>", ""]
    for wd in days:
        subj = tt.get(wd, [])
        lines.append(f"<b>{RU_DAYS_SHORT[wd - 1]}</b>: {h(', '.join(subj)) if subj else '—'}")
    lines += ["", "Нажмите день, чтобы изменить:"]
    buttons = [(RU_DAYS_SHORT[wd - 1], f"tt:{kid['id']}:{wd}") for wd in days]
    await m.answer("\n".join(lines), reply_markup=inline([buttons[:4], buttons[4:]] if len(buttons) > 4 else [buttons]))


@router.message(F.text == P_TIMETABLE)
async def timetable(m: Message, state: FSMContext) -> None:
    parent = await _parent(m.from_user.id)
    if not parent:
        return
    await state.clear()
    kids = await _kids(m, parent)
    if len(kids) == 1:
        await _show_timetable(m, kids[0])
    elif kids:
        await m.answer("Чьё расписание?", reply_markup=inline([[(k["name"], f"ttk:{k['id']}")] for k in kids]))


@router.callback_query(F.data.startswith("ttk:"))
async def timetable_kid(c: CallbackQuery) -> None:
    await c.answer()
    parent = await _parent(c.from_user.id)
    kid_id = int(c.data.split(":")[1])
    if parent and await db.is_parent_of(parent["id"], kid_id):
        await _show_timetable(c.message, await db.get_user_by_id(kid_id))


@router.callback_query(F.data.startswith("tt:"))
async def timetable_day(c: CallbackQuery, state: FSMContext) -> None:
    await c.answer()
    parent = await _parent(c.from_user.id)
    _, kid_id, wd = c.data.split(":")
    if not parent or not await db.is_parent_of(parent["id"], int(kid_id)):
        return
    await state.set_state(TT.waiting)
    await state.update_data(kid_id=int(kid_id), wd=int(wd))
    await c.message.answer(
        f"Напишите предметы на <b>{RU_DAYS[int(wd) - 1].lower()}</b> по порядку, через запятую.\n"
        "Например: <i>Matematika, Ona tili, Ingliz tili, Tarix</i>\n\n"
        "Пишите названия так, как их понимает ребёнок. Чтобы очистить день, отправьте «-»."
    )


@router.message(TT.waiting, F.text)
async def timetable_save(m: Message, state: FSMContext) -> None:
    data = await state.get_data()
    subjects = [] if m.text.strip() == "-" else parse_subjects(m.text)
    await db.set_timetable(data["kid_id"], data["wd"], subjects)
    await state.clear()
    await m.answer("Сохранено ✅", reply_markup=parent_kb)
    await _show_timetable(m, await db.get_user_by_id(data["kid_id"]))


# ---------- редактирование ребёнка ----------

@router.callback_query(F.data.startswith("kname:") | F.data.startswith("kgrade:"))
async def kid_edit_start(c: CallbackQuery, state: FSMContext) -> None:
    await c.answer()
    parent = await _parent(c.from_user.id)
    action, kid_id = c.data.split(":")
    if not parent or not await db.is_parent_of(parent["id"], int(kid_id)):
        return
    kid = await db.get_user_by_id(int(kid_id))
    await state.clear()
    await state.update_data(kid_id=int(kid_id))
    if action == "kname":
        await state.set_state(EditKid.name)
        await c.message.answer(f"Напишите новое имя для <b>{h(kid['name'])}</b>:")
    else:
        await state.set_state(EditKid.grade)
        await c.message.answer(f"В каком классе учится <b>{h(kid['name'])}</b>? Напишите число от 1 до 11 "
                               f"(сейчас: {kid['grade']}).")


@router.message(EditKid.name, F.text)
async def kid_edit_name(m: Message, state: FSMContext) -> None:
    name = m.text.strip()[:50]
    if not name:
        return
    kid_id = (await state.get_data())["kid_id"]
    await db.update_student(kid_id, name=name)
    await state.clear()
    await m.answer(f"✅ Имя изменено: <b>{h(name)}</b>", reply_markup=parent_kb)


@router.message(EditKid.grade, F.text)
async def kid_edit_grade(m: Message, state: FSMContext) -> None:
    t = m.text.strip()
    if not t.isdigit() or not 1 <= int(t) <= 11:
        await m.answer("Напишите число от 1 до 11.")
        return
    kid_id = (await state.get_data())["kid_id"]
    await db.update_student(kid_id, grade=int(t))
    await state.clear()
    await m.answer(f"✅ Класс изменён: <b>{t}</b>. Вопросы ИИ теперь будут под этот класс.", reply_markup=parent_kb)
