# Бот Сина (OpenAI)

Отдельный бот: у Сина нет доступа к вашему боту и вашим проектам.

Возможности: 🇬🇧 раздел «Английский для детей» (36 уроков Starter→A2, проверки, повторение, голос), чат, проекты с инструкциями и файлами, голосовые сообщения, создание картинок («нарисуй…»), редактирование фото (фото с подписью «сделай в стиле аниме»), дневные лимиты.

## Установка на тот же сервер

1. В @BotFather создайте **новый** бот (`/newbot`) и скопируйте его токен.
2. Загрузите `sin_bot.zip` в `/root` на сервере.
3. Выполните:

```bash
cd /root
unzip -o sin_bot.zip && cd sin_bot
python3 -m venv venv
venv/bin/pip install -r requirements.txt
cp .env.example .env
nano .env
```

4. Заполните `TELEGRAM_TOKEN` (новый) и `OPENAI_API_KEY`. Сохраните: Ctrl+O, Enter, Ctrl+X.
5. Включите автозапуск:

```bash
cat > /etc/systemd/system/sinbot.service <<'EOF'
[Unit]
Description=Sin Telegram bot
After=network.target
[Service]
WorkingDirectory=/root/sin_bot
ExecStart=/root/sin_bot/venv/bin/python bot.py
Restart=always
[Install]
WantedBy=multi-user.target
EOF
systemctl daemon-reload && systemctl enable --now sinbot
```

6. Син пишет новому боту `/start`, бот показывает его ID. Впишите этот ID в `ALLOWED_USER_IDS` (`nano /root/sin_bot/.env`), затем выполните `systemctl restart sinbot`.

Логи: `journalctl -u sinbot -f`

## Расходы

- Картинка: несколько центов.
- Сообщение: доли цента.
- Лимиты в `.env`: `DAILY_IMAGE_LIMIT`, `DAILY_MESSAGE_LIMIT`.
- Месячный лимит расходов можно поставить на platform.openai.com → Settings → Limits.

## Если картинки не создаются

- Ошибка про **verification**: OpenAI иногда требует подтвердить организацию для моделей картинок (platform.openai.com → Settings → Organization → Verify).
- Ошибка про **model**: поменяйте `IMAGE_MODEL` на `gpt-image-2.6-sunburst` или `gpt-image-2`.
