-- USTOZ (версия без ИИ) — схема базы данных. Выполняется при каждом запуске, безопасно.

CREATE TABLE IF NOT EXISTS users (
    id          BIGSERIAL PRIMARY KEY,
    tg_id       BIGINT UNIQUE NOT NULL,
    role        TEXT NOT NULL CHECK (role IN ('parent', 'student')),
    name        TEXT NOT NULL,
    grade       INT,
    created_at  TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS invites (
    code        TEXT PRIMARY KEY,
    parent_id   BIGINT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    used_by     BIGINT REFERENCES users(id),
    created_at  TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS parent_student (
    parent_id   BIGINT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    student_id  BIGINT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    PRIMARY KEY (parent_id, student_id)
);

-- Школьное расписание: weekday 1 = понедельник ... 7 = воскресенье
CREATE TABLE IF NOT EXISTS timetable (
    student_id  BIGINT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    weekday     INT NOT NULL CHECK (weekday BETWEEN 1 AND 7),
    subjects    TEXT[] NOT NULL DEFAULT '{}',
    PRIMARY KEY (student_id, weekday)
);

-- Один отчёт в день
CREATE TABLE IF NOT EXISTS daily_reports (
    id              BIGSERIAL PRIMARY KEY,
    student_id      BIGINT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    report_date     DATE NOT NULL,
    day_off         BOOLEAN NOT NULL DEFAULT FALSE,
    voice_file_id   TEXT,
    voice_lesson_id BIGINT,
    submitted_at    TIMESTAMPTZ NOT NULL DEFAULT now(),
    UNIQUE (student_id, report_date)
);

-- Уроки дня: тема и самооценка понимания (1–5)
CREATE TABLE IF NOT EXISTS lessons (
    id            BIGSERIAL PRIMARY KEY,
    report_id     BIGINT NOT NULL REFERENCES daily_reports(id) ON DELETE CASCADE,
    student_id    BIGINT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    lesson_date   DATE NOT NULL,
    subject       TEXT NOT NULL,
    topic         TEXT,
    understanding INT CHECK (understanding BETWEEN 1 AND 5),
    cancelled     BOOLEAN NOT NULL DEFAULT FALSE
);
CREATE INDEX IF NOT EXISTS lessons_student_date ON lessons (student_id, lesson_date);

CREATE TABLE IF NOT EXISTS homework (
    id           BIGSERIAL PRIMARY KEY,
    student_id   BIGINT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    lesson_id    BIGINT REFERENCES lessons(id) ON DELETE SET NULL,
    subject      TEXT NOT NULL,
    description  TEXT NOT NULL,
    assigned_on  DATE NOT NULL,
    due_date     DATE NOT NULL,
    -- assigned → done / partial; not_done — срок прошёл, а не сдано
    status       TEXT NOT NULL DEFAULT 'assigned'
                 CHECK (status IN ('assigned', 'done', 'partial', 'not_done')),
    photo_ids    TEXT[] NOT NULL DEFAULT '{}',
    voice_ids    TEXT[] NOT NULL DEFAULT '{}',
    done_at      TIMESTAMPTZ
);
CREATE INDEX IF NOT EXISTS homework_student_status ON homework (student_id, status);

-- Повторение тем, которые ребёнок понял на 3 и ниже: через 1, 3, 7, 14 дней
CREATE TABLE IF NOT EXISTS reviews (
    student_id   BIGINT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    lesson_id    BIGINT NOT NULL REFERENCES lessons(id) ON DELETE CASCADE,
    stage        INT NOT NULL DEFAULT 0,
    anchor_date  DATE NOT NULL,
    due_date     DATE NOT NULL,
    active       BOOLEAN NOT NULL DEFAULT TRUE,
    PRIMARY KEY (student_id, lesson_id)
);

CREATE TABLE IF NOT EXISTS review_log (
    id             BIGSERIAL PRIMARY KEY,
    student_id     BIGINT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    lesson_id      BIGINT NOT NULL REFERENCES lessons(id) ON DELETE CASCADE,
    rating         INT NOT NULL CHECK (rating BETWEEN 1 AND 5),
    voice_file_id  TEXT,
    answer_text    TEXT,
    created_at     TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS alerts_log (
    student_id  BIGINT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    kind        TEXT NOT NULL,
    key         TEXT NOT NULL,
    sent_at     TIMESTAMPTZ NOT NULL DEFAULT now(),
    PRIMARY KEY (student_id, kind, key)
);

-- ===== ИИ-учитель (используется, если указан OPENAI_API_KEY) =====
ALTER TABLE homework ADD COLUMN IF NOT EXISTS ai_score INT;
ALTER TABLE homework ADD COLUMN IF NOT EXISTS ai_result JSONB;
ALTER TABLE homework ADD COLUMN IF NOT EXISTS explain_score INT;
ALTER TABLE daily_reports ADD COLUMN IF NOT EXISTS voice_score INT;
ALTER TABLE daily_reports ADD COLUMN IF NOT EXISTS voice_feedback TEXT;

-- Ответы на вопросы ИИ по темам дня
CREATE TABLE IF NOT EXISTS quiz_answers (
    id          BIGSERIAL PRIMARY KEY,
    student_id  BIGINT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    lesson_id   BIGINT REFERENCES lessons(id) ON DELETE CASCADE,
    question    TEXT NOT NULL,
    answer      TEXT,
    score       INT NOT NULL,
    feedback    TEXT,
    error_ru    TEXT,
    created_at  TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS quiz_answers_student_time ON quiz_answers (student_id, created_at);

-- ===== Приглашения второго родителя =====
ALTER TABLE invites ADD COLUMN IF NOT EXISTS kind TEXT NOT NULL DEFAULT 'student';
