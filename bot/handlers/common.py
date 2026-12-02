"""Регистрация: /start, выбор роли, привязка ученика к родителю по коду."""
from aiogram import F, Router
from aiogram.filters import CommandObject, CommandStart
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import CallbackQuery, InlineKeyboardButton, InlineKeyboardMarkup, Message

from .. import db
from ..config import config
from html import escape as h

from ..ui import parent_kb, student_kb

router = Router()


class Reg(StatesGroup):
    name = State()
    grade = State()
    code = State()


role_kb = InlineKeyboardMarkup(inline_keyboard=[
    [InlineKeyboardButton(text="👨‍👩‍👦 Я родитель", callback_data="role:parent")],
    [InlineKeyboardButton(text="🎒 Men o'quvchiman", callback_data="role:student")],
])


async def show_menu(m: Message, user) -> None:
    if user["role"] == "parent":
        await m.answer(f"Здравствуйте, {h(user['name'])}! Выберите действие.", reply_markup=parent_kb)
    else:
        await m.answer(f"Salom, {h(user['name'])}! Bugun nima qilamiz?", reply_markup=student_kb)


@router.message(CommandStart())
async def start(m: Message, state: FSMContext, command: CommandObject) -> None:
    await state.clear()
    user = await db.get_user(m.from_user.id)
    code = (command.args or "").strip().upper()
    if code and await db.invite_kind(code) == "parent":
        # второй родитель пришёл по приглашению
        res = await db.join_as_parent(m.from_user.id, m.from_user.full_name, code)
        if not res:
            await m.answer("Это приглашение для родителя, но вы зарегистрированы как ученик.")
            return
        parent, inviter, kids = res
        names = ", ".join(h(k["name"]) for k in kids) or "—"
        await m.answer(f"Вы подключены как родитель ✅\nТеперь вы видите отчёты: {names}.\n"
                       "Каждый вечер в 21:00 вам будет приходить отчёт.", reply_markup=parent_kb)
        try:
            await m.bot.send_message(inviter["tg_id"], f"👥 {h(parent['name'])} подключился как родитель.")
        except Exception:
            pass
        return
    if user:
        await show_menu(m, user)
        return
    if code and await db.invite_parent(code):
        # пришёл по ссылке-приглашению от родителя
        await state.update_data(code=code)
        await state.set_state(Reg.name)
        await m.answer("Assalomu alaykum! Men — USTOZ, sening o'quv yordamchingman 📚\n\nIsmingni yoz:")
        return
    await m.answer(
        "USTOZ — ежедневный учебный дневник и контроль для родителя.\n"
        "USTOZ — o'quvchining kundalik o'quv yordamchisi.\n\nКто вы? / Sen kimsan?",
        reply_markup=role_kb,
    )


@router.callback_query(F.data == "role:parent")
async def role_parent(c: CallbackQuery, state: FSMContext) -> None:
    await c.answer()
    if await db.get_user(c.from_user.id):
        return
    if config.parent_whitelist and c.from_user.id not in config.parent_whitelist:
        await c.message.answer("Регистрация родителей закрыта. Если вас пригласили, откройте ссылку-приглашение "
                               "от другого родителя.")
        return
    await db.create_user(c.from_user.id, "parent", c.from_user.full_name)
    await c.message.answer(
        "Вы зарегистрированы как родитель ✅\n\n"
        "1. Нажмите «➕ Добавить ребёнка» — я дам ссылку, которую нужно отправить сыну или дочери.\n"
        "2. Затем заполните «🗓 Расписание» уроков — по нему бот будет спрашивать ребёнка о каждом предмете.",
        reply_markup=parent_kb,
    )


@router.callback_query(F.data == "role:student")
async def role_student(c: CallbackQuery, state: FSMContext) -> None:
    await c.answer()
    if await db.get_user(c.from_user.id):
        return
    await state.set_state(Reg.name)
    await c.message.answer("Ismingni yoz:")


@router.message(Reg.name, F.text)
async def reg_name(m: Message, state: FSMContext) -> None:
    await state.update_data(name=m.text.strip()[:50])
    await state.set_state(Reg.grade)
    await m.answer("Nechanchi sinfda o'qiysan? Raqam bilan yoz (1–11):")


@router.message(Reg.grade, F.text)
async def reg_grade(m: Message, state: FSMContext) -> None:
    if not m.text.strip().isdigit() or not 1 <= int(m.text.strip()) <= 11:
        await m.answer("Iltimos, 1 dan 11 gacha raqam yoz.")
        return
    await state.update_data(grade=int(m.text.strip()))
    data = await state.get_data()
    if data.get("code"):
        await _finish_student(m, state, data["code"])
        return
    await state.set_state(Reg.code)
    await m.answer("Ota-onang bergan taklif kodini yoz (6 ta belgi):")


@router.message(Reg.code, F.text)
async def reg_code(m: Message, state: FSMContext) -> None:
    await _finish_student(m, state, m.text)


async def _finish_student(m: Message, state: FSMContext, code: str) -> None:
    data = await state.get_data()
    student = await db.register_student(m.from_user.id, data["name"], data["grade"], code)
    if not student:
        await state.set_state(Reg.code)
        await m.answer("Bu kod noto'g'ri yoki allaqachon ishlatilgan. Ota-onangdan yangi kod so'ra va qayta yoz:")
        return
    await state.clear()
    await m.answer(
        f"Zo'r, {h(student['name'])}! Ro'yxatdan o'tding ✅\n\n"
        "Har kuni kechqurun «📝 Kunlik hisobot» tugmasini bos — men har bir fan bo'yicha savol beraman: "
        "qaysi mavzu o'tildi, qanchalik tushunding, uyga nima berildi.\n"
        "Uy vazifasini bajargach, «📚 Uy vazifasi» orqali rasmini yubor 📷",
        reply_markup=student_kb,
    )
    for tg in await db.parent_tg_ids(student["id"]):
        await m.bot.send_message(tg, f"✅ {h(student['name'])} ({student['grade']} класс) подключился к USTOZ.\nНе забудьте заполнить «🗓 Расписание».")
