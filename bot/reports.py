"""Отчёты и уведомления для родителя (русский язык). Всё считается по простым правилам, без ИИ."""
from datetime import date, timedelta
from html import escape as h

import logging

from . import ai, db
from .config import config

log = logging.getLogger(__name__)

MONTHS = ["января", "февраля", "марта", "апреля", "мая", "июня", "июля", "августа",
          "сентября", "октября", "ноября", "декабря"]


def ru_date(d: date) -> str:
    return f"{d.day} {MONTHS[d.month - 1]}"


def school_days_between(start: date, end: date) -> int:
    return sum(1 for i in range((end - start).days + 1)
               if (start + timedelta(days=i)).isoweekday() in config.school_days)


def stars(n: int | None) -> str:
    return "—" if n is None else f"{n}/5" + (" ⚠️" if n <= 2 else "")


async def discipline(student_id: int, start: date, end: date) -> int | None:
    """0–100: отчёты в учебные дни (60%) + домашка, сданная в срок (40%)."""
    days = school_days_between(start, end)
    if not days:
        return None
    reported = await db.pool.fetchval(
        "SELECT count(*) FROM daily_reports WHERE student_id = $1 AND report_date BETWEEN $2 AND $3",
        student_id, start, end,
    )
    hw = await db.pool.fetchrow(
        """SELECT count(*) AS total,
                  count(*) FILTER (WHERE status = 'done' AND done_at::date <= due_date) AS on_time
           FROM homework WHERE student_id = $1 AND due_date BETWEEN $2 AND $3""",
        student_id, start, end,
    )
    rep = min(1.0, reported / days) * 100
    if hw["total"]:
        return round(rep * 0.6 + hw["on_time"] / hw["total"] * 100 * 0.4)
    return round(rep)


async def repeated_low(student_id: int, d: date) -> list[str]:
    """Предметы, где самооценка ≤2 сегодня и в предыдущий отчёт по этому предмету."""
    rows = await db.pool.fetch(
        """SELECT DISTINCT ON (l.subject) l.subject, l.understanding,
                  (SELECT p.understanding FROM lessons p
                    WHERE p.student_id = l.student_id AND lower(p.subject) = lower(l.subject)
                      AND p.lesson_date < l.lesson_date AND NOT p.cancelled
                    ORDER BY p.lesson_date DESC LIMIT 1) AS prev
           FROM lessons l WHERE l.student_id = $1 AND l.lesson_date = $2 AND NOT l.cancelled""",
        student_id, d,
    )
    return [r["subject"] for r in rows if r["understanding"] <= 2 and r["prev"] is not None and r["prev"] <= 2]


# ================= ежедневный отчёт =================

async def build_daily(student, d: date) -> tuple[str, bool]:
    """Возвращает (текст, есть ли фото/голосовые за день)."""
    sid = student["id"]
    report = await db.get_report(sid, d)
    lines = [f"📅 <b>{h(student['name'])} — {ru_date(d)}</b>", ""]

    if not report:
        lines.append("❌ <b>Отчёт сегодня не отправлен.</b>")
    elif report["day_off"]:
        lines.append("🏖 Сын отметил, что сегодня уроков не было.")
    else:
        lines.append(f"✅ Отчёт отправлен в {report['submitted_at'].astimezone(config.tz):%H:%M}")
        lessons = await db.pool.fetch("SELECT * FROM lessons WHERE report_id = $1 ORDER BY id", report["id"])
        quiz = {r["lesson_id"]: r["avg"] for r in await db.pool.fetch(
            """SELECT lesson_id, round(avg(score)) AS avg FROM quiz_answers
               WHERE lesson_id = ANY($1::bigint[]) GROUP BY lesson_id""", [ls["id"] for ls in lessons])}
        lines += ["", "📚 <b>Уроки</b>" + (" (самооценка · проверка ИИ)" if quiz else " и самооценка понимания")]
        for ls in lessons:
            if ls["cancelled"]:
                lines.append(f"• {h(ls['subject'])} — урока не было")
            else:
                q = quiz.get(ls["id"])
                ai_part = f" · ИИ {q}/100" + (" ⚠️" if q < 60 else "") if q is not None else ""
                lines.append(f"• {h(ls['subject'])} — {h(ls['topic'] or '')} · {stars(ls['understanding'])}{ai_part}")

    hw = await db.pool.fetch(
        """SELECT * FROM homework WHERE student_id = $1 AND (
               assigned_on = $2 OR done_at::date = $2
               OR (status IN ('assigned', 'partial', 'not_done') AND due_date <= $2 AND due_date >= $2 - 7))
           ORDER BY due_date, id""",
        sid, d,
    )
    if hw:
        lines += ["", "🏠 <b>Домашние задания</b>"]
        for r in hw:
            media = " 📎" if r["photo_ids"] or r["voice_ids"] else ""
            if r["status"] == "done":
                late = " (с опозданием)" if r["done_at"].astimezone(config.tz).date() > r["due_date"] else ""
                st = f"✅ сдано{late}{media}"
            elif r["status"] == "partial":
                st = f"🟡 сдано частично{media}"
            elif r["status"] == "not_done" or r["due_date"] < d:
                st = "❌ не сдано в срок"
            else:
                st = f"⏳ сдать до {ru_date(r['due_date'])}"
            if r["ai_score"] is not None:
                st += f"; проверка ИИ {r['ai_score']}/100"
            if r["explain_score"] is not None:
                st += f"; объяснил решение {r['explain_score']}/100"
                if r["explain_score"] < 50:
                    st += " ⚠️ возможно, решал не сам"
            lines.append(f"• {h(r['subject'])}: {h(r['description'][:80])} — {st}")

    voice_lesson = None
    if report and report["voice_file_id"] and report["voice_lesson_id"]:
        voice_lesson = await db.get_lesson(report["voice_lesson_id"])
        lines += ["", f"🎤 Объяснил голосом тему «{h(voice_lesson['topic'] or '')}» ({h(voice_lesson['subject'])}) 📎"]
        if report["voice_score"] is not None:
            lines.append(f"   ИИ оценил понимание: <b>{report['voice_score']}/100</b>"
                         + (f" — {h(report['voice_feedback'])}" if report["voice_feedback"] else ""))
    elif report and not report["day_off"]:
        lines += ["", "🎤 Голосовое объяснение пропустил"]

    rev = await db.pool.fetchrow(
        """SELECT count(*) AS n, round(avg(rating), 1) AS avg, count(voice_file_id) AS voices
           FROM review_log WHERE student_id = $1 AND created_at::date = $2""", sid, d,
    )
    if rev["n"]:
        lines.append(f"🔁 Повторил тем: {rev['n']}, вспомнил в среднем на {rev['avg']}/5")
    pending = await db.pool.fetchval(
        "SELECT count(*) FROM reviews WHERE student_id = $1 AND active AND due_date <= $2", sid, d,
    )
    if pending:
        lines.append(f"🔁 Ждут повторения: {pending}")

    qa = await db.pool.fetchrow(
        """SELECT count(*) AS n, round(avg(score)) AS avg FROM quiz_answers
           WHERE student_id = $1 AND created_at::date = $2""", sid, d,
    )
    q_errors = [r["error_ru"] for r in await db.pool.fetch(
        """SELECT DISTINCT error_ru FROM quiz_answers WHERE student_id = $1 AND created_at::date = $2
           AND score < 60 AND error_ru IS NOT NULL LIMIT 5""", sid, d)]
    hw_errors = []
    for r in hw:
        if r["ai_result"] and r["done_at"] and r["done_at"].astimezone(config.tz).date() == d:
            hw_errors += [f"{r['subject']} (ДЗ): {e}" for e in (r["ai_result"].get("errors_ru") or [])[:3]]
    if qa["n"]:
        lines += ["", f"🧠 <b>Вопросы ИИ по темам:</b> {qa['n']} ответов, средний балл {qa['avg']}/100"]
    if q_errors or hw_errors:
        lines += ["", "❗ <b>Ошибки</b>"] + [f"• {h(e)}" for e in (q_errors + hw_errors)[:8]]

    warnings = []
    for s in await repeated_low(sid, d):
        warnings.append(f"{h(s)}: не понимает тему второй урок подряд — стоит поговорить или обратиться к учителю")
    not_done = [r for r in hw if r["status"] == "not_done" or (r["status"] == "assigned" and r["due_date"] < d)]
    if len(not_done) >= 2:
        warnings.append(f"не сдано домашних заданий: {len(not_done)}")
    if warnings:
        lines += ["", "⚠️ <b>Обратите внимание</b>"] + [f"• {w}" for w in warnings]

    disc = await discipline(sid, d - timedelta(days=6), d)
    if disc is not None:
        lines += ["", f"📊 Дисциплина за 7 дней: <b>{disc}/100</b>"]

    if config.ai_enabled and report and not report["day_off"]:
        try:
            tips = await ai.parent_tips({
                "child": student["name"], "lessons": "\n".join(lines[:40]),
                "quiz_errors": q_errors, "homework_errors": hw_errors, "warnings": warnings,
            })
            if tips:
                lines += ["", "💡 <b>Советы</b>"] + [f"• {h(t)}" for t in tips]
        except Exception:
            log.exception("Не удалось получить советы ИИ")

    has_media = bool(voice_lesson) or bool(rev["voices"]) or any(
        (r["photo_ids"] or r["voice_ids"]) and r["done_at"] and r["done_at"].astimezone(config.tz).date() == d
        for r in hw
    )
    return "\n".join(lines), has_media


async def daily_media(student, d: date) -> list[tuple[str, list[str], str]]:
    """Фото и голосовые за день: [(тип 'photo'|'voice', file_ids, подпись)]."""
    sid = student["id"]
    out = []
    report = await db.get_report(sid, d)
    if report and report["voice_file_id"]:
        lesson = await db.get_lesson(report["voice_lesson_id"]) if report["voice_lesson_id"] else None
        cap = f"🎤 Объяснение: {lesson['subject']} — «{lesson['topic']}»" if lesson else "🎤 Объяснение темы"
        out.append(("voice", [report["voice_file_id"]], cap))
    for r in await db.pool.fetch(
        "SELECT * FROM homework WHERE student_id = $1 AND done_at::date = $2 ORDER BY id", sid, d
    ):
        cap = f"🏠 {r['subject']}: {r['description'][:150]}"
        if r["photo_ids"]:
            out.append(("photo", list(r["photo_ids"]), cap))
        if r["voice_ids"]:
            out.append(("voice", list(r["voice_ids"]), cap))
    for r in await db.pool.fetch(
        """SELECT rl.*, l.subject, l.topic FROM review_log rl JOIN lessons l ON l.id = rl.lesson_id
           WHERE rl.student_id = $1 AND rl.created_at::date = $2 AND rl.voice_file_id IS NOT NULL""", sid, d,
    ):
        out.append(("voice", [r["voice_file_id"]],
                    f"🔁 Повторение: {r['subject']} — «{r['topic']}», самооценка {r['rating']}/5"))
    return out


# ================= недельная аналитика =================

async def build_weekly(student, end: date) -> str:
    sid = student["id"]
    start = end - timedelta(days=6)
    p_start, p_end = start - timedelta(days=7), start - timedelta(days=1)

    days = school_days_between(start, end)
    reported = await db.pool.fetchval(
        "SELECT count(*) FROM daily_reports WHERE student_id = $1 AND report_date BETWEEN $2 AND $3", sid, start, end
    )
    hw = await db.pool.fetchrow(
        """SELECT count(*) AS total,
                  count(*) FILTER (WHERE status IN ('done', 'partial')) AS submitted,
                  count(*) FILTER (WHERE status = 'done' AND done_at::date <= due_date) AS on_time
           FROM homework WHERE student_id = $1 AND due_date BETWEEN $2 AND $3""", sid, start, end,
    )

    async def subj_avg(a: date, b: date) -> dict[str, float]:
        rows = await db.pool.fetch(
            """SELECT subject, avg(understanding) AS avg FROM lessons
               WHERE student_id = $1 AND lesson_date BETWEEN $2 AND $3 AND NOT cancelled GROUP BY subject""",
            sid, a, b,
        )
        return {r["subject"]: round(float(r["avg"]), 1) for r in rows}

    cur, prev = await subj_avg(start, end), await subj_avg(p_start, p_end)
    ai_subj = {r["subject"]: r["avg"] for r in await db.pool.fetch(
        """SELECT l.subject, round(avg(q.score)) AS avg FROM quiz_answers q JOIN lessons l ON l.id = q.lesson_id
           WHERE q.student_id = $1 AND q.created_at::date BETWEEN $2 AND $3 GROUP BY l.subject""", sid, start, end)}
    topics_n = await db.pool.fetchval(
        "SELECT count(*) FROM lessons WHERE student_id = $1 AND lesson_date BETWEEN $2 AND $3 AND NOT cancelled",
        sid, start, end,
    )
    low_topics = await db.pool.fetch(
        """SELECT subject, topic, understanding FROM lessons WHERE student_id = $1
           AND lesson_date BETWEEN $2 AND $3 AND NOT cancelled AND understanding <= 2
           ORDER BY understanding, lesson_date LIMIT 6""", sid, start, end,
    )
    rev = await db.pool.fetchrow(
        """SELECT count(*) AS n, count(*) FILTER (WHERE rating >= 4) AS good FROM review_log
           WHERE student_id = $1 AND created_at::date BETWEEN $2 AND $3""", sid, start, end,
    )
    trend = []
    for k in range(3, -1, -1):
        e = end - timedelta(days=7 * k)
        trend.append(await discipline(sid, e - timedelta(days=6), e))

    lines = [f"📈 <b>Неделя {ru_date(start)} – {ru_date(end)} · {h(student['name'])}</b>", ""]
    lines.append(f"📝 Отчёты: <b>{reported} из {days}</b> учебных дней")
    if hw["total"]:
        lines.append(f"🏠 Домашка: сдано <b>{hw['submitted']} из {hw['total']}</b>, вовремя и полностью — {hw['on_time']}")
    lines.append(f"📚 Пройдено тем: {topics_n}")
    if rev["n"]:
        lines.append(f"🔁 Повторений: {rev['n']}, хорошо вспомнил — {rev['good']}")
    lines += ["", "📊 <b>Дисциплина по неделям</b> (последние 4)",
              " → ".join("—" if t is None else str(t) for t in trend)]

    if cur:
        lines += ["", "<b>Самооценка понимания по предметам</b> (из 5)"]
        for s, v in sorted(cur.items(), key=lambda x: x[1]):
            arrow = ""
            if s in prev:
                diff = round(v - prev[s], 1)
                arrow = f" ({'↑' if diff > 0 else '↓' if diff < 0 else '='}{abs(diff) if diff else ''})"
            ai_part = f" · ИИ {ai_subj[s]}/100" if s in ai_subj else ""
            lines.append(f"• {h(s)}: {v}{arrow}{ai_part}" + (" ⚠️" if v < 3.5 or ai_subj.get(s, 100) < 60 else ""))

    weak = [s for s, v in cur.items() if v < 3.5]
    if weak:
        lines += ["", "⚠️ <b>Требуют внимания:</b> " + h(", ".join(weak))]
    if low_topics:
        lines += ["", "<b>Темы, которые он не понял</b>"] + [
            f"• {h(r['subject'])}: {h(r['topic'] or '')} ({r['understanding']}/5)" for r in low_topics
        ]
    lines += ["", "<i>Самооценку ставит сам ребёнок. Чтобы проверить честность, иногда слушайте его "
                  "голосовые объяснения и спрашивайте тему своими словами.</i>"]
    return "\n".join(lines)


# ================= уведомления =================

async def no_report_alert(student, d: date) -> str | None:
    if d.isoweekday() not in config.school_days or await db.get_report(student["id"], d):
        return None
    if await db.log_alert_once(student["id"], "no_report", str(d)):
        return f"🔔 {h(student['name'])} сегодня ещё не отправил учебный отчёт."
    return None


async def smart_alerts(student, d: date) -> list[str]:
    sid, name = student["id"], h(student["name"])
    out = []
    for hw in await db.mark_overdue_homework(sid, d):
        if await db.log_alert_once(sid, "hw_not_done", str(hw["id"])):
            out.append(f"🔔 {name}: не сдано домашнее задание — {h(hw['subject'])}: {h(hw['description'][:80])}")
    for s in await repeated_low(sid, d):
        if await db.log_alert_once(sid, "low_twice", f"{s}:{d}"):
            out.append(f"⚠️ {name}: по предмету «{h(s)}» второй урок подряд оценивает понимание на 1–2 из 5")
    return out
