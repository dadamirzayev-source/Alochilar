"""Меню родителя (русский): отчёты, расписание, дети."""
from datetime import date
from html import escape as h

from aiogram import Bot, F, Router
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import CallbackQuery, InputMediaPhoto, Message

from .. import db, reports
from ..config import config
from ..ui import (P_ADD, P_KIDS, P_TIMETABLE, P_TODAY, P_WEEK, RU_DAYS, RU_DAYS_SHORT, answer_long, inline,
                  parent_kb, parse_subjects, send_long, today)

router = Router()


class TT(StatesGroup):
    waiting = State()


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


@router.message(F.text == P_KIDS)
async def list_kids(m: Message, state: FSMContext) -> None:
    parent = await _parent(m.from_user.id)
    if not parent:
        return
    await state.clear()
    kids = await _kids(m, parent)
    if kids:
        await m.answer("Подключённые дети:\n" + "\n".join(f"• {h(k['name'])}, {k['grade']} класс" for k in kids))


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
