"""Напоминания, уведомления и отчёты по расписанию."""
import logging

from aiogram import Bot
from apscheduler.schedulers.asyncio import AsyncIOScheduler
from apscheduler.triggers.cron import CronTrigger

from . import db, reports
from .config import config
from .handlers.parent import send_daily
from .ui import send_long, today

log = logging.getLogger(__name__)


async def _send(bot: Bot, chat_id: int, text: str) -> None:
    try:
        await send_long(bot, chat_id, text)
    except Exception:
        log.exception("Не удалось отправить сообщение %s", chat_id)


async def review_reminder(bot: Bot) -> None:
    for s in await db.all_students():
        due = await db.due_reviews(s["id"], today(), limit=10)
        if due:
            await _send(bot, s["tg_id"], f"🔁 Bugun {len(due)} ta mavzuni takrorlash vaqti. «🔁 Takrorlash» ni bos!")


async def student_reminder(bot: Bot) -> None:
    d = today()
    if d.isoweekday() not in config.school_days:
        return
    for s in await db.all_students():
        if not await db.get_report(s["id"], d):
            await _send(bot, s["tg_id"], "📝 Bugungi hisobotni hali yubormading. «📝 Kunlik hisobot» ni bos.")


async def parent_alerts(bot: Bot) -> None:
    d = today()
    for s in await db.all_students():
        text = await reports.no_report_alert(s, d)
        if text:
            for tg in await db.parent_tg_ids(s["id"]):
                await _send(bot, tg, text)


async def daily_reports(bot: Bot) -> None:
    d = today()
    for s in await db.all_students():
        parents = await db.parent_tg_ids(s["id"])
        if not parents:
            continue
        try:
            alerts = await reports.smart_alerts(s, d)
        except Exception:
            log.exception("Ошибка уведомлений для %s", s["id"])
            alerts = []
        for tg in parents:
            if alerts:
                await _send(bot, tg, "\n\n".join(alerts))
            try:
                await send_daily(bot, tg, s, d)
            except Exception:
                log.exception("Ошибка отчёта для %s", s["id"])


async def weekly_reports(bot: Bot) -> None:
    d = today()
    for s in await db.all_students():
        parents = await db.parent_tg_ids(s["id"])
        if not parents:
            continue
        try:
            text = await reports.build_weekly(s, d)
        except Exception:
            log.exception("Ошибка недельного отчёта для %s", s["id"])
            continue
        for tg in parents:
            await _send(bot, tg, text)


def setup(bot: Bot) -> AsyncIOScheduler:
    sch = AsyncIOScheduler(timezone=config.tz)

    def at(t, **kw):
        return CronTrigger(hour=t.hour, minute=t.minute, timezone=config.tz, **kw)

    sch.add_job(review_reminder, at(config.review_reminder_at), args=[bot])
    sch.add_job(student_reminder, at(config.student_reminder_at), args=[bot])
    sch.add_job(parent_alerts, at(config.parent_alert_at), args=[bot])
    sch.add_job(daily_reports, at(config.daily_report_at), args=[bot])
    sch.add_job(weekly_reports, at(config.weekly_report_at, day_of_week=config.weekly_report_day), args=[bot])
    return sch
