#!/bin/bash
# Установка бота Сина одной командой
set -e
REPO="https://raw.githubusercontent.com/dadamirzayev-source/Alochilar/sin-bot"
DIR=/root/sin_bot

echo "=== Установка бота ==="
apt-get update -qq && apt-get install -y -qq python3-venv curl >/dev/null
mkdir -p "$DIR" && cd "$DIR"
for f in bot.py strings.py english.py en_texts.py en_curriculum.py requirements.txt .env.example README.md; do
  curl -fsSL "$REPO/$f" -o "$f"
done
python3 -m venv venv
venv/bin/pip install -q -r requirements.txt

if ! grep -qs "^TELEGRAM_TOKEN=..*" .env || ! grep -qs "^OPENAI_API_KEY=..*" .env; then
  echo
  read -r -p "Вставьте ТОКЕН нового бота от @BotFather: " TG < /dev/tty
  read -r -p "Вставьте ключ OpenAI API (sk-...): " OA < /dev/tty
  TG=$(echo "$TG" | tr -d '[:space:]'); OA=$(echo "$OA" | tr -d '[:space:]')
  sed -e "s|^TELEGRAM_TOKEN=.*|TELEGRAM_TOKEN=$TG|" -e "s|^OPENAI_API_KEY=.*|OPENAI_API_KEY=$OA|" .env.example > .env
  chmod 600 .env
fi

# Админ: bash i.sh 123456789
if [[ "$1" =~ ^[0-9]+$ ]]; then
  if grep -q "^ADMIN_IDS=" .env; then
    sed -i "s/^ADMIN_IDS=.*/ADMIN_IDS=$1/" .env
  else
    echo "ADMIN_IDS=$1" >> .env
  fi
  echo "👑 Админ: $1"
fi

cat > /etc/systemd/system/sinbot.service <<'EOF'
[Unit]
Description=Sin Telegram bot
After=network.target
[Service]
WorkingDirectory=/root/sin_bot
ExecStart=/root/sin_bot/venv/bin/python bot.py
Restart=always
RestartSec=5
[Install]
WantedBy=multi-user.target
EOF
systemctl daemon-reload
systemctl reset-failed sinbot 2>/dev/null || true
systemctl enable sinbot >/dev/null 2>&1
systemctl restart sinbot
sleep 4
echo
if systemctl is-active --quiet sinbot; then
  echo "✅ ГОТОВО! Бот работает."
  echo "Напишите боту /start — внизу появится меню с вкладкой «Клиенты»."
else
  echo "❌ Бот не запустился. Ошибка:"
  journalctl -u sinbot -n 15 --no-pager
fi
