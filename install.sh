#!/usr/bin/env bash
# Установка бота USTOZ на чистый сервер Ubuntu одной командой.
# Запуск: curl -fsSL <ссылка на этот файл> | sudo bash
set -euo pipefail

REPO_URL="${REPO_URL:-https://github.com/dadamirzayev-source/Alochilar.git}"
DIR=/opt/ustoz

say() { printf '\n\033[1;32m==> %s\033[0m\n' "$1"; }

if [ "$(id -u)" -ne 0 ]; then
  echo "Запустите от root (или через sudo)."; exit 1
fi

say "Устанавливаю Docker и git (1–3 минуты)…"
if ! command -v docker >/dev/null 2>&1; then
  curl -fsSL https://get.docker.com | sh
fi
command -v git >/dev/null 2>&1 || (apt-get update -y && apt-get install -y git)

say "Скачиваю бота…"
if [ -d "$DIR/.git" ]; then
  git -C "$DIR" pull --ff-only
else
  git clone "$REPO_URL" "$DIR"
fi
cd "$DIR"

if [ ! -f .env ]; then
  say "Настройка"
  read -rp "Вставьте токен бота от @BotFather: " BOT_TOKEN < /dev/tty
  read -rp "Ваш Telegram ID от @userinfobot (только цифры): " PARENT_ID < /dev/tty
  DB_PASS="$(head -c 32 /dev/urandom | base64 | tr -dc 'A-Za-z0-9' | cut -c1-24)"
  cp .env.example .env
  sed -i "s|^BOT_TOKEN=.*|BOT_TOKEN=${BOT_TOKEN}|" .env
  sed -i "s|^PARENT_WHITELIST=.*|PARENT_WHITELIST=${PARENT_ID}|" .env
  sed -i "s|^POSTGRES_PASSWORD=.*|POSTGRES_PASSWORD=${DB_PASS}|" .env
  sed -i "s|^DATABASE_URL=.*|DATABASE_URL=postgresql://ustoz:${DB_PASS}@db:5432/ustoz|" .env
  chmod 600 .env
fi

# ИИ-учитель: спрашиваем ключ OpenAI, если его ещё нет
if ! grep -q '^OPENAI_API_KEY=.\+' .env; then
  say "ИИ-учитель (необязательно)"
  read -rp "Вставьте ключ OpenAI (начинается с sk-) или просто нажмите Enter, чтобы пропустить: " OPENAI_KEY < /dev/tty || true
  if [ -n "${OPENAI_KEY:-}" ]; then
    sed -i '/^OPENAI_API_KEY=/d' .env
    echo "OPENAI_API_KEY=${OPENAI_KEY}" >> .env
    echo "Ключ сохранён — ИИ-учитель включён."
  fi
fi

say "Запускаю бота…"
docker compose up -d --build

sleep 5
if docker compose ps --status running | grep -q bot; then
  say "Готово! Откройте своего бота в Telegram и нажмите /start"
  echo "Логи:        cd $DIR && docker compose logs -f bot"
  echo "Обновление:  cd $DIR && git pull && docker compose up -d --build"
else
  echo "Что-то пошло не так. Последние строки логов:"
  docker compose logs --tail 40 bot
fi
