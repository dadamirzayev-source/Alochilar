"""Точка входа: python -m bot.main"""
import asyncio
import logging

from aiogram import Bot, Dispatcher
from aiogram.client.default import DefaultBotProperties
from aiogram.enums import ParseMode
from aiogram.fsm.storage.memory import MemoryStorage
from aiogram.types import ErrorEvent

from . import db, scheduler
from .config import config
from .handlers import common, parent, student


async def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    await db.init()

    bot = Bot(config.bot_token, default=DefaultBotProperties(parse_mode=ParseMode.HTML))
    dp = Dispatcher(storage=MemoryStorage())
    dp.include_routers(common.router, parent.router, student.router)

    @dp.errors()
    async def on_error(event: ErrorEvent) -> bool:
        logging.exception("Ошибка обработки обновления", exc_info=event.exception)
        msg = event.update.message or (event.update.callback_query and event.update.callback_query.message)
        if msg:
            try:
                await msg.answer("⚠️ Xatolik yuz berdi, birozdan keyin qayta urinib ko'r. / Произошла ошибка, "
                                 "попробуйте ещё раз чуть позже.")
            except Exception:
                pass
        return True

    sch = scheduler.setup(bot)
    sch.start()
    try:
        await dp.start_polling(bot)
    finally:
        sch.shutdown()
        await db.close()
        await bot.session.close()


if __name__ == "__main__":
    asyncio.run(main())
