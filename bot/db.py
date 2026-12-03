"""Доступ к PostgreSQL через asyncpg."""
import json
import secrets
import string
from datetime import date, timedelta
from pathlib import Path

import asyncpg

from .config import config

pool: asyncpg.Pool

REVIEW_INTERVALS = [1, 3, 7, 14]  # дни от даты, когда тема была понята плохо
LOW_UNDERSTANDING = 3             # самооценка 3 и ниже → тема идёт на повторение


async def _init_conn(conn: asyncpg.Connection) -> None:
    await conn.set_type_codec("jsonb", encoder=json.dumps, decoder=json.loads, schema="pg_catalog")
    await conn.execute(f"SET TIME ZONE '{config.tz.key}'")


async def init() -> None:
    global pool
    # statement_cache_size=0 — чтобы работало и с облачными базами через пулер (Neon и т.п.)
    pool = await asyncpg.create_pool(config.database_url, min_size=1, max_size=5, init=_init_conn,
                                     statement_cache_size=0)
    schema = (Path(__file__).resolve().parent.parent / "schema.sql").read_text(encoding="utf-8")
    async with pool.acquire() as conn:
        await conn.execute(schema)


async def close() -> None:
    await pool.close()


# ---------- пользователи ----------

async def get_user(tg_id: int):
    return await pool.fetchrow("SELECT * FROM users WHERE tg_id = $1", tg_id)


async def get_user_by_id(user_id: int):
    return await pool.fetchrow("SELECT * FROM users WHERE id = $1", user_id)


async def create_user(tg_id: int, role: str, name: str, grade: int | None = None):
    return await pool.fetchrow(
        "INSERT INTO users (tg_id, role, name, grade) VALUES ($1, $2, $3, $4) RETURNING *",
        tg_id, role, name, grade,
    )


async def create_invite(parent_id: int, kind: str = "student") -> str:
    """kind: 'student' — приглашение ребёнку, 'parent' — второму родителю."""
    alphabet = string.ascii_uppercase + string.digits
    while True:
        code = "".join(secrets.choice(alphabet) for _ in range(6))
        done = await pool.fetchval(
            "INSERT INTO invites (code, parent_id, kind) VALUES ($1, $2, $3) ON CONFLICT DO NOTHING RETURNING code",
            code, parent_id, kind,
        )
        if done:
            return code


async def invite_parent(code: str) -> int | None:
    return await pool.fetchval(
        "SELECT parent_id FROM invites WHERE code = $1 AND used_by IS NULL AND kind = 'student'",
        code.strip().upper(),
    )


async def invite_kind(code: str) -> str | None:
    return await pool.fetchval(
        "SELECT kind FROM invites WHERE code = $1 AND used_by IS NULL", code.strip().upper()
    )


async def register_student(tg_id: int, name: str, grade: int, code: str):
    code = code.strip().upper()
    async with pool.acquire() as conn, conn.transaction():
        parent_id = await conn.fetchval(
            "SELECT parent_id FROM invites WHERE code = $1 AND used_by IS NULL AND kind = 'student' FOR UPDATE",
            code,
        )
        if not parent_id:
            return None
        student = await conn.fetchrow(
            "INSERT INTO users (tg_id, role, name, grade) VALUES ($1, 'student', $2, $3) RETURNING *",
            tg_id, name, grade,
        )
        await conn.execute("UPDATE invites SET used_by = $1 WHERE code = $2", student["id"], code)
        await conn.execute(
            "INSERT INTO parent_student (parent_id, student_id) VALUES ($1, $2)", parent_id, student["id"]
        )
        # второй родитель (у кого есть общий ребёнок с пригласившим) тоже видит нового ребёнка
        await conn.execute(
            """INSERT INTO parent_student (parent_id, student_id)
               SELECT DISTINCT ps2.parent_id, $2::bigint FROM parent_student ps1
               JOIN parent_student ps2 ON ps2.student_id = ps1.student_id
               WHERE ps1.parent_id = $1
               ON CONFLICT DO NOTHING""",
            parent_id, student["id"],
        )
        return student


async def join_as_parent(tg_id: int, name: str, code: str):
    """Подключает второго родителя ко всем детям пригласившего.
    Возвращает (родитель, пригласивший, дети) или None, если код неверный."""
    code = code.strip().upper()
    async with pool.acquire() as conn, conn.transaction():
        inviter_id = await conn.fetchval(
            "SELECT parent_id FROM invites WHERE code = $1 AND used_by IS NULL AND kind = 'parent' FOR UPDATE",
            code,
        )
        if not inviter_id:
            return None
        user = await conn.fetchrow("SELECT * FROM users WHERE tg_id = $1", tg_id)
        if user and user["role"] != "parent":
            return None
        if not user:
            user = await conn.fetchrow(
                "INSERT INTO users (tg_id, role, name) VALUES ($1, 'parent', $2) RETURNING *", tg_id, name
            )
        await conn.execute(
            """INSERT INTO parent_student (parent_id, student_id)
               SELECT $1::bigint, student_id FROM parent_student WHERE parent_id = $2
               ON CONFLICT DO NOTHING""",
            user["id"], inviter_id,
        )
        await conn.execute("UPDATE invites SET used_by = $1 WHERE code = $2", user["id"], code)
        inviter = await conn.fetchrow("SELECT * FROM users WHERE id = $1", inviter_id)
        kids = await conn.fetch(
            """SELECT u.* FROM users u JOIN parent_student ps ON ps.student_id = u.id
               WHERE ps.parent_id = $1 ORDER BY u.name""", user["id"],
        )
        return user, inviter, kids


async def parents_of(student_id: int):
    return await pool.fetch(
        """SELECT u.* FROM users u JOIN parent_student ps ON ps.parent_id = u.id
           WHERE ps.student_id = $1 ORDER BY u.name""",
        student_id,
    )


async def unlink(parent_id: int, student_id: int) -> None:
    await pool.execute("DELETE FROM parent_student WHERE parent_id = $1 AND student_id = $2", parent_id, student_id)


async def delete_student(student_id: int) -> None:
    """Удаляет ребёнка и все его данные (отчёты, уроки, домашку, ответы) — необратимо."""
    await pool.execute("DELETE FROM invites WHERE used_by = $1", student_id)
    await pool.execute("DELETE FROM users WHERE id = $1 AND role = 'student'", student_id)


async def children(parent_id: int):
    return await pool.fetch(
        """SELECT u.* FROM users u JOIN parent_student ps ON ps.student_id = u.id
           WHERE ps.parent_id = $1 ORDER BY u.name""",
        parent_id,
    )


async def is_parent_of(parent_id: int, student_id: int) -> bool:
    return bool(await pool.fetchval(
        "SELECT 1 FROM parent_student WHERE parent_id = $1 AND student_id = $2", parent_id, student_id
    ))


async def parent_tg_ids(student_id: int) -> list[int]:
    rows = await pool.fetch(
        """SELECT u.tg_id FROM users u JOIN parent_student ps ON ps.parent_id = u.id
           WHERE ps.student_id = $1""",
        student_id,
    )
    return [r["tg_id"] for r in rows]


async def all_students():
    return await pool.fetch("SELECT * FROM users WHERE role = 'student' ORDER BY id")


# ---------- расписание ----------

async def get_timetable(student_id: int) -> dict[int, list[str]]:
    rows = await pool.fetch("SELECT weekday, subjects FROM timetable WHERE student_id = $1", student_id)
    return {r["weekday"]: list(r["subjects"]) for r in rows}


async def set_timetable(student_id: int, weekday: int, subjects: list[str]) -> None:
    await pool.execute(
        """INSERT INTO timetable (student_id, weekday, subjects) VALUES ($1, $2, $3)
           ON CONFLICT (student_id, weekday) DO UPDATE SET subjects = EXCLUDED.subjects""",
        student_id, weekday, subjects,
    )


async def subjects_for(student_id: int, d: date) -> list[str]:
    return (await get_timetable(student_id)).get(d.isoweekday(), [])


async def next_lesson_date(student_id: int, subject: str, d: date) -> date:
    """Срок сдачи домашки: следующий день, когда этот предмет стоит в расписании."""
    tt = await get_timetable(student_id)
    s = subject.strip().lower()
    for i in range(1, 8):
        day = d + timedelta(days=i)
        if any(x.strip().lower() == s for x in tt.get(day.isoweekday(), [])):
            return day
    day = d + timedelta(days=1)
    while day.isoweekday() not in config.school_days:
        day += timedelta(days=1)
    return day


# ---------- отчёты ----------

async def get_report(student_id: int, d: date):
    return await pool.fetchrow(
        "SELECT * FROM daily_reports WHERE student_id = $1 AND report_date = $2", student_id, d
    )


async def save_report(student_id: int, d: date, lessons: list[dict], day_off: bool = False,
                      voice_file_id: str | None = None,
                      voice_index: int | None = None) -> tuple[int, list[int]] | None:
    """Сохраняет отчёт целиком. lessons: [{subject, topic, understanding, cancelled, hw, due}].
    Возвращает (id отчёта, id уроков по порядку) или None, если отчёт за этот день уже есть."""
    async with pool.acquire() as conn, conn.transaction():
        report_id = await conn.fetchval(
            """INSERT INTO daily_reports (student_id, report_date, day_off, voice_file_id)
               VALUES ($1, $2, $3, $4) ON CONFLICT DO NOTHING RETURNING id""",
            student_id, d, day_off, voice_file_id,
        )
        if not report_id:
            return None
        lesson_ids: list[int] = []
        for i, ls in enumerate(lessons):
            lesson_id = await conn.fetchval(
                """INSERT INTO lessons (report_id, student_id, lesson_date, subject, topic, understanding, cancelled)
                   VALUES ($1, $2, $3, $4, $5, $6, $7) RETURNING id""",
                report_id, student_id, d, ls["subject"], ls.get("topic"), ls.get("understanding"),
                ls.get("cancelled", False),
            )
            lesson_ids.append(lesson_id)
            if i == voice_index:
                await conn.execute("UPDATE daily_reports SET voice_lesson_id = $1 WHERE id = $2", lesson_id, report_id)
            if ls.get("hw"):
                await conn.execute(
                    """INSERT INTO homework (student_id, lesson_id, subject, description, assigned_on, due_date)
                       VALUES ($1, $2, $3, $4, $5, $6)""",
                    student_id, lesson_id, ls["subject"], ls["hw"], d, ls["due"],
                )
            if not ls.get("cancelled") and (ls.get("understanding") or 5) <= LOW_UNDERSTANDING:
                await conn.execute(
                    """INSERT INTO reviews (student_id, lesson_id, stage, anchor_date, due_date)
                       VALUES ($1, $2, 0, $3, $4) ON CONFLICT DO NOTHING""",
                    student_id, lesson_id, d, d + timedelta(days=REVIEW_INTERVALS[0]),
                )
        return report_id, lesson_ids


# ---------- домашние задания ----------

async def open_homework(student_id: int):
    return await pool.fetch(
        """SELECT * FROM homework WHERE student_id = $1 AND status IN ('assigned', 'partial', 'not_done')
           ORDER BY due_date, id LIMIT 15""",
        student_id,
    )


async def get_homework(hw_id: int):
    return await pool.fetchrow("SELECT * FROM homework WHERE id = $1", hw_id)


async def submit_homework(hw_id: int, status: str, photo_ids: list[str], voice_ids: list[str]) -> None:
    await pool.execute(
        """UPDATE homework SET status = $2, photo_ids = photo_ids || $3::text[],
           voice_ids = voice_ids || $4::text[], done_at = now() WHERE id = $1""",
        hw_id, status, photo_ids, voice_ids,
    )


async def mark_overdue_homework(student_id: int, today: date):
    return await pool.fetch(
        """UPDATE homework SET status = 'not_done'
           WHERE student_id = $1 AND status = 'assigned' AND due_date < $2 RETURNING *""",
        student_id, today,
    )


# ---------- повторение ----------

async def due_reviews(student_id: int, today: date, limit: int = 3):
    return await pool.fetch(
        """SELECT l.* FROM reviews r JOIN lessons l ON l.id = r.lesson_id
           WHERE r.student_id = $1 AND r.active AND r.due_date <= $2
           ORDER BY r.due_date, l.id LIMIT $3""",
        student_id, today, limit,
    )


async def get_lesson(lesson_id: int):
    return await pool.fetchrow("SELECT * FROM lessons WHERE id = $1", lesson_id)


async def log_review(student_id: int, lesson_id: int, rating: int, voice_file_id: str | None,
                     answer_text: str | None) -> None:
    await pool.execute(
        """INSERT INTO review_log (student_id, lesson_id, rating, voice_file_id, answer_text)
           VALUES ($1, $2, $3, $4, $5)""",
        student_id, lesson_id, rating, voice_file_id, answer_text,
    )


async def advance_review(student_id: int, lesson_id: int, passed: bool, today: date) -> None:
    if not passed:
        await pool.execute(
            """UPDATE reviews SET stage = 0, anchor_date = $3, due_date = $4, active = TRUE
               WHERE student_id = $1 AND lesson_id = $2""",
            student_id, lesson_id, today, today + timedelta(days=REVIEW_INTERVALS[0]),
        )
        return
    row = await pool.fetchrow(
        "SELECT stage, anchor_date FROM reviews WHERE student_id = $1 AND lesson_id = $2", student_id, lesson_id
    )
    if not row:
        return
    stage = row["stage"] + 1
    if stage >= len(REVIEW_INTERVALS):
        await pool.execute(
            "UPDATE reviews SET stage = $3, active = FALSE WHERE student_id = $1 AND lesson_id = $2",
            student_id, lesson_id, stage,
        )
        return
    due = max(row["anchor_date"] + timedelta(days=REVIEW_INTERVALS[stage]), today + timedelta(days=1))
    await pool.execute(
        "UPDATE reviews SET stage = $3, due_date = $4 WHERE student_id = $1 AND lesson_id = $2",
        student_id, lesson_id, stage, due,
    )


# ---------- уведомления ----------

async def log_alert_once(student_id: int, kind: str, key: str) -> bool:
    res = await pool.fetchval(
        "INSERT INTO alerts_log (student_id, kind, key) VALUES ($1, $2, $3) ON CONFLICT DO NOTHING RETURNING 1",
        student_id, kind, key,
    )
    return bool(res)


# ---------- ИИ-учитель ----------

async def save_voice_grade(report_id: int, score: int, feedback: str) -> None:
    await pool.execute(
        "UPDATE daily_reports SET voice_score = $2, voice_feedback = $3 WHERE id = $1", report_id, score, feedback
    )


async def save_homework_ai(hw_id: int, score: int, result: dict) -> None:
    await pool.execute("UPDATE homework SET ai_score = $2, ai_result = $3 WHERE id = $1", hw_id, score, result)


async def save_explain_score(hw_id: int, score: int) -> None:
    await pool.execute("UPDATE homework SET explain_score = $2 WHERE id = $1", hw_id, score)


async def add_quiz_answer(student_id: int, lesson_id: int | None, question: str, answer: str, score: int,
                          feedback: str, error_ru: str | None) -> None:
    await pool.execute(
        """INSERT INTO quiz_answers (student_id, lesson_id, question, answer, score, feedback, error_ru)
           VALUES ($1, $2, $3, $4, $5, $6, $7)""",
        student_id, lesson_id, question, answer, score, feedback, error_ru or None,
    )


async def schedule_review(student_id: int, lesson_id: int, today: date) -> None:
    """Тема, на вопросы по которой ребёнок ответил плохо, — в повторение (с начала цикла)."""
    await pool.execute(
        """INSERT INTO reviews (student_id, lesson_id, stage, anchor_date, due_date, active)
           VALUES ($1, $2, 0, $3, $4, TRUE)
           ON CONFLICT (student_id, lesson_id)
           DO UPDATE SET stage = 0, anchor_date = $3, due_date = $4, active = TRUE""",
        student_id, lesson_id, today, today + timedelta(days=REVIEW_INTERVALS[0]),
    )


async def update_student(student_id: int, name: str | None = None, grade: int | None = None) -> None:
    if name is not None:
        await pool.execute("UPDATE users SET name = $2 WHERE id = $1 AND role = 'student'", student_id, name)
    if grade is not None:
        await pool.execute("UPDATE users SET grade = $2 WHERE id = $1 AND role = 'student'", student_id, grade)
