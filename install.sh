#!/bin/bash
# Установка бота-учителя английского одной командой:  bash e.sh ВАШ_ID
set -e
REPO="https://raw.githubusercontent.com/dadamirzayev-source/Alochilar/english-bot"
DIR=/root/english_bot

echo "=== Установка бота-учителя ==="
apt-get update -qq && apt-get install -y -qq python3-venv curl >/dev/null
mkdir -p "$DIR" && cd "$DIR"
for f in bot.py curriculum.py texts.py requirements.txt .env.example README.md; do
  curl -fsSL "$REPO/$f" -o "$f"
done
python3 -m venv venv
venv/bin/pip install -q -r requirements.txt

[ -f .env ] || cp .env.example .env
set_var() { if grep -q "^$1=" .env; then sed -i "s|^$1=.*|$1=$2|" .env; else echo "$1=$2" >> .env; fi; }

if ! grep -qs "^TELEGRAM_TOKEN=..*" .env; then
  echo
  read -r -p "Вставьте ТОКЕН бота-учителя от @BotFather: " TG < /dev/tty
  set_var TELEGRAM_TOKEN "$(echo "$TG" | tr -d '[:space:]')"
fi
if ! grep -qs "^OPENAI_API_KEY=..*" .env; then
  OLD=$(grep -s "^OPENAI_API_KEY=" /root/sin_bot/.env | cut -d= -f2-)
  if [ -n "$OLD" ]; then
    set_var OPENAI_API_KEY "$OLD"; echo "🔑 Ключ OpenAI взят из бота Сина."
  else
    read -r -p "Вставьте ключ OpenAI API (sk-...): " OA < /dev/tty
    set_var OPENAI_API_KEY "$(echo "$OA" | tr -d '[:space:]')"
  fi
fi
if [[ "$1" =~ ^[0-9]+$ ]]; then set_var ADMIN_IDS "$1"; echo "👑 Админ: $1"; fi
chmod 600 .env

cat > /etc/systemd/system/englishbot.service <<'UNIT'
[Unit]
Description=English teacher Telegram bot
After=network.target
[Service]
WorkingDirectory=/root/english_bot
ExecStart=/root/english_bot/venv/bin/python bot.py
Restart=always
RestartSec=5
[Install]
WantedBy=multi-user.target
UNIT
systemctl daemon-reload
systemctl reset-failed englishbot 2>/dev/null || true
systemctl enable englishbot >/dev/null 2>&1
systemctl restart englishbot
sleep 4
echo
if systemctl is-active --quiet englishbot; then
  echo "✅ ГОТОВО! Бот-учитель работает."
  echo "Напишите ему /start — появятся «👶 Дети» и «➕ Добавить ребёнка»."
else
  echo "❌ Бот не запустился. Ошибка:"
  journalctl -u englishbot -n 15 --no-pager
fi
