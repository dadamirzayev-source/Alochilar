import os
from dataclasses import dataclass
from datetime import time
from zoneinfo import ZoneInfo

from dotenv import load_dotenv

load_dotenv()


def _time(value: str) -> time:
    h, m = value.strip().split(":")
    return time(int(h), int(m))


def _ints(value: str) -> frozenset[int]:
    return frozenset(int(x) for x in value.replace(" ", "").split(",") if x)


@dataclass(frozen=True)
class Config:
    bot_token: str
    database_url: str
    tz: ZoneInfo
    parent_whitelist: frozenset[int]   # Telegram ID родителей; пусто — регистрироваться может любой
    school_days: frozenset[int]        # 1 = понедельник ... 7 = воскресенье
    review_reminder_at: time
    student_reminder_at: time
    parent_alert_at: time
    daily_report_at: time
    weekly_report_day: str
    weekly_report_at: time
    openai_api_key: str           # пусто — бот работает без ИИ
    ai_model: str
    transcribe_model: str
    questions_per_topic: int

    @property
    def ai_enabled(self) -> bool:
        return bool(self.openai_api_key)


def load_config() -> Config:
    env = os.environ
    return Config(
        bot_token=env["BOT_TOKEN"],
        database_url=env["DATABASE_URL"],
        tz=ZoneInfo(env.get("TZ_NAME", "Asia/Tashkent")),
        parent_whitelist=_ints(env.get("PARENT_WHITELIST", "")),
        school_days=_ints(env.get("SCHOOL_DAYS", "1,2,3,4,5,6")),
        review_reminder_at=_time(env.get("REVIEW_REMINDER_AT", "16:00")),
        student_reminder_at=_time(env.get("STUDENT_REMINDER_AT", "19:00")),
        parent_alert_at=_time(env.get("PARENT_ALERT_AT", "20:30")),
        daily_report_at=_time(env.get("DAILY_REPORT_AT", "21:00")),
        weekly_report_day=env.get("WEEKLY_REPORT_DAY", "sun"),
        weekly_report_at=_time(env.get("WEEKLY_REPORT_AT", "20:00")),
        openai_api_key=env.get("OPENAI_API_KEY", "").strip(),
        ai_model=env.get("AI_MODEL") or "gpt-5.4-mini",
        transcribe_model=env.get("TRANSCRIBE_MODEL") or "gpt-4o-mini-transcribe",
        questions_per_topic=int(env.get("QUESTIONS_PER_TOPIC") or 3),
    )


config = load_config()
