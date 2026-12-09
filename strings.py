"""Тексты бота на трёх языках: uz (o'zbekcha), ru (русский), en (english)."""

LANGS = {"uz": "🇺🇿 O'zbekcha", "ru": "🇷🇺 Русский", "en": "🇬🇧 English"}
LANG_NAMES_FOR_AI = {"uz": "Uzbek (Latin script)", "ru": "Russian", "en": "English"}

T = {
    "choose_lang": {
        "uz": "🌐 Tilni tanlang:", "ru": "🌐 Выберите язык:", "en": "🌐 Choose your language:"},
    "lang_set": {
        "uz": "✅ Til: O'zbekcha", "ru": "✅ Язык: русский", "en": "✅ Language: English"},
    "help": {
        "uz": ("👋 Salom! Men sizning AI yordamchingizman.\n\n"
               "🎨 <b>Rasm:</b> «chizib ber…» yoki «logotip yasa…» deb yozing.\n"
               "🖼 <b>Rasmni o'zgartirish:</b> rasmni izoh bilan yuboring, masalan «anime uslubida qil».\n"
               "🎤 <b>Ovoz:</b> ovozli xabar yuborishingiz mumkin.\n"
               "📄 <b>Fayllar:</b> PDF/TXT yuboring — loyihaga saqlanadi.\n\n"
               "Pastdagi menyu tugmalaridan foydalaning 👇"),
        "ru": ("👋 Привет! Я твой AI-помощник.\n\n"
               "🎨 <b>Картинки:</b> напиши «нарисуй…» или «сделай логотип…».\n"
               "🖼 <b>Изменить фото:</b> пришли фото с подписью, например «сделай в стиле аниме».\n"
               "🎤 <b>Голос:</b> можно говорить голосовыми.\n"
               "📄 <b>Файлы:</b> пришли PDF/TXT — он сохранится в проект.\n\n"
               "Кнопки меню внизу экрана 👇"),
        "en": ("👋 Hi! I'm your AI assistant.\n\n"
               "🎨 <b>Images:</b> write «draw…» or «make a logo…».\n"
               "🖼 <b>Edit a photo:</b> send a photo with a caption, e.g. «make it anime style».\n"
               "🎤 <b>Voice:</b> you can send voice messages.\n"
               "📄 <b>Files:</b> send a PDF/TXT — it will be saved to the project.\n\n"
               "Use the menu buttons below 👇"),
    },
    # --- кнопки меню
    "btn_english": {"uz": "🇬🇧 Ingliz tili (bolalar uchun)", "ru": "🇬🇧 Английский для детей", "en": "🇬🇧 English for kids"},
    "btn_new": {"uz": "🆕 Yangi chat", "ru": "🆕 Новый чат", "en": "🆕 New chat"},
    "btn_projects": {"uz": "📁 Loyihalar", "ru": "📁 Проекты", "en": "📁 Projects"},
    "btn_prompt": {"uz": "📝 Ko'rsatmalar", "ru": "📝 Инструкции", "en": "📝 Instructions"},
    "btn_files": {"uz": "📄 Fayllar", "ru": "📄 Файлы", "en": "📄 Files"},
    "btn_model": {"uz": "🧠 Model", "ru": "🧠 Модель", "en": "🧠 Model"},
    "btn_status": {"uz": "📊 Limitlar", "ru": "📊 Лимиты", "en": "📊 Limits"},
    "btn_lang": {"uz": "🌐 Til", "ru": "🌐 Язык", "en": "🌐 Language"},
    "btn_clients": {"uz": "👥 Mijozlar", "ru": "👥 Клиенты", "en": "👥 Clients"},
    "btn_add": {"uz": "➕ Mijoz qo'shish", "ru": "➕ Добавить клиента", "en": "➕ Add client"},
    "btn_cancel": {"uz": "❌ Bekor qilish", "ru": "❌ Отмена", "en": "❌ Cancel"},
    "btn_contacts": {"uz": "📇 Kontaktlardan tanlash", "ru": "📇 Выбрать из контактов", "en": "📇 Pick from contacts"},
    "btn_new_project": {"uz": "➕ Yangi loyiha", "ru": "➕ Новый проект", "en": "➕ New project"},
    "btn_yes_delete": {"uz": "🗑 Ha, o'chirish", "ru": "🗑 Да, удалить", "en": "🗑 Yes, delete"},
    "btn_no": {"uz": "Yo'q", "ru": "Отмена", "en": "Cancel"},
    "btn_clear": {"uz": "🧹 Tozalash", "ru": "🧹 Очистить", "en": "🧹 Clear"},
    "btn_delete_project": {"uz": "🗑 Joriy loyihani o'chirish", "ru": "🗑 Удалить текущий проект",
                           "en": "🗑 Delete current project"},
    # --- доступ
    "denied": {
        "uz": "⛔ Kirish yopiq.\nSizning Telegram ID: <code>{id}</code>\nShu ID ni bot egasiga yuboring.",
        "ru": "⛔ Доступ закрыт.\nВаш Telegram ID: <code>{id}</code>\nОтправьте этот ID владельцу бота.",
        "en": "⛔ Access denied.\nYour Telegram ID: <code>{id}</code>\nSend this ID to the bot owner."},
    "myid": {"uz": "Sizning Telegram ID: <code>{id}</code>", "ru": "Ваш Telegram ID: <code>{id}</code>",
             "en": "Your Telegram ID: <code>{id}</code>"},
    "granted_notify": {
        "uz": "✅ Sizga AI-botdan foydalanish ruxsati berildi! /start bosing",
        "ru": "✅ Вам открыли доступ к AI-боту! Нажмите /start",
        "en": "✅ You've been given access to the AI bot! Press /start"},
    "only_admin": {"uz": "Bu faqat admin uchun.", "ru": "Это доступно только админу.", "en": "Admins only."},
    "cancelled": {"uz": "Bekor qilindi.", "ru": "Отменено.", "en": "Cancelled."},
    # --- лимиты
    "limit_images": {
        "uz": "🖼 Bugungi rasm limiti tugadi ({n}). Ertaga yana mumkin!",
        "ru": "🖼 На сегодня лимит картинок исчерпан ({n}). Завтра можно снова!",
        "en": "🖼 Today's image limit is reached ({n}). Try again tomorrow!"},
    "limit_msgs": {
        "uz": "💬 Bugungi xabar limiti tugadi. Ertagacha!",
        "ru": "💬 На сегодня лимит сообщений исчерпан. До завтра!",
        "en": "💬 Today's message limit is reached. See you tomorrow!"},
    # --- картинки / AI
    "drawing": {"uz": "🎨 Chizyapman, bir daqiqagacha…", "ru": "🎨 Рисую, это займёт до минуты…",
                "en": "🎨 Drawing, this takes up to a minute…"},
    "image_fail": {"uz": "⚠️ Rasm yaratib bo'lmadi: {e}", "ru": "⚠️ Не получилось создать картинку: {e}",
                   "en": "⚠️ Couldn't create the image: {e}"},
    "image_caption": {"uz": "To'liq sifatdagi original · bugun qoldi: {left}",
                      "ru": "Оригинал в полном качестве · осталось сегодня: {left}",
                      "en": "Full-quality original · left today: {left}"},
    "ai_error": {"uz": "⚠️ Xatolik: {e}", "ru": "⚠️ Ошибка: {e}", "en": "⚠️ Error: {e}"},
    "empty": {"uz": "(bo'sh javob, boshqacha yozib ko'ring)", "ru": "(пустой ответ, попробуйте переформулировать)",
              "en": "(empty answer, try rephrasing)"},
    "voice_fail": {"uz": "⚠️ Ovozni tanib bo'lmadi: {e}", "ru": "⚠️ Не удалось распознать голос: {e}",
                   "en": "⚠️ Couldn't recognize the voice: {e}"},
    "voice_empty": {"uz": "🤷 Eshitmadim, qayta urinib ko'ring.", "ru": "🤷 Не расслышал, попробуй ещё раз.",
                    "en": "🤷 Didn't catch that, try again."},
    "photo_default": {"uz": "Bu rasmda nima bor? Qisqacha tasvirlab, u bilan nima qilishni so'ra.",
                      "ru": "Что на этом фото? Коротко опиши и спроси, что с ним сделать.",
                      "en": "What's in this photo? Briefly describe it and ask what to do with it."},
    # --- файлы
    "file_too_big": {"uz": "Fayl 20 MB dan katta — Telegram uni yuklab olishga ruxsat bermaydi.",
                     "ru": "Файл больше 20 МБ — Telegram не даёт боту его скачать.",
                     "en": "The file is over 20 MB — Telegram doesn't let bots download it."},
    "file_unsupported": {"uz": "Bu format hozircha qo'llab-quvvatlanmaydi. PDF yoki matnli fayl yuboring.",
                         "ru": "Этот формат пока не поддерживается. Пришли PDF или текстовый файл.",
                         "en": "This format isn't supported yet. Send a PDF or a text file."},
    "file_read_fail": {"uz": "⚠️ Faylni o'qib bo'lmadi: {e}", "ru": "⚠️ Не удалось прочитать файл: {e}",
                       "en": "⚠️ Couldn't read the file: {e}"},
    "file_no_text": {"uz": "Faylda matn topilmadi.", "ru": "В файле не нашлось текста.",
                     "en": "No text found in the file."},
    "file_added": {
        "uz": "📄 «{name}» «{project}» loyihasiga qo'shildi.\nFaqat savol berish uchun — faylni izoh bilan yuboring.",
        "ru": "📄 «{name}» добавлен в проект «{project}».\nЧтобы просто спросить про файл — пришли его с подписью.",
        "en": "📄 «{name}» added to project «{project}».\nTo just ask about a file — send it with a caption."},
    "files_none": {"uz": "Loyihada fayllar yo'q. PDF yoki matnli fayl yuboring.",
                   "ru": "В проекте нет файлов. Пришли PDF или текстовый файл.",
                   "en": "No files in this project. Send a PDF or a text file."},
    "files_title": {"uz": "Loyiha fayllari (o'chirish uchun bosing):",
                    "ru": "Файлы проекта (нажми, чтобы удалить):",
                    "en": "Project files (tap to delete):"},
    "file_deleted": {"uz": "🗑 Fayl o'chirildi.", "ru": "🗑 Файл удалён.", "en": "🗑 File deleted."},
    # --- проекты
    "projects_title": {"uz": "Loyihalar:", "ru": "Проекты:", "en": "Projects:"},
    "ask_project_name": {"uz": "Loyiha nomini yozing (yoki /cancel).", "ru": "Как назвать проект? Напиши название (или /cancel).",
                         "en": "What should the project be called? (or /cancel)"},
    "project_created": {
        "uz": "✅ «{name}» loyihasi yaratildi va tanlandi.\nKo'rsatmalar: 📝 tugmasi · Fayllar: hujjat yuboring.",
        "ru": "✅ Проект «{name}» создан и выбран.\nИнструкции: кнопка 📝 · Файлы: просто пришли документ.",
        "en": "✅ Project «{name}» created and selected.\nInstructions: 📝 button · Files: just send a document."},
    "project_selected": {"uz": "📁 «{name}» loyihasi tanlandi.", "ru": "📁 Выбран проект «{name}».",
                         "en": "📁 Project «{name}» selected."},
    "default_project": {"uz": "Umumiy", "ru": "Общий", "en": "General"},
    "renamed": {"uz": "✏️ Nomi o'zgartirildi.", "ru": "✏️ Переименовано.", "en": "✏️ Renamed."},
    "rename_usage": {"uz": "Foydalanish: /rename Yangi nom", "ru": "Использование: /rename Новое название",
                     "en": "Usage: /rename New name"},
    "delete_confirm": {"uz": "«{name}» loyihasi tarixi va fayllari bilan o'chirilsinmi?",
                       "ru": "Удалить проект «{name}» вместе с историей и файлами?",
                       "en": "Delete project «{name}» with its history and files?"},
    "project_deleted": {"uz": "🗑 O'chirildi. Joriy loyiha: «{name}».", "ru": "🗑 Удалено. Текущий проект: «{name}».",
                        "en": "🗑 Deleted. Current project: «{name}»."},
    "new_chat": {"uz": "🆕 «{name}» loyihasida yangi chat.", "ru": "🆕 Новый чат в проекте «{name}».",
                 "en": "🆕 New chat in project «{name}»."},
    "prompt_show": {
        "uz": "«{name}» loyihasi ko'rsatmalari:\n\n{prompt}\n\nYangi matn yuboring (ovozli ham mumkin 🎤) yoki /cancel.",
        "ru": "Инструкции проекта «{name}»:\n\n{prompt}\n\nПришли новый текст (можно голосом 🎤) или /cancel.",
        "en": "Instructions for project «{name}»:\n\n{prompt}\n\nSend new text (voice works too 🎤) or /cancel."},
    "prompt_empty": {"uz": "(bo'sh)", "ru": "(пусто)", "en": "(empty)"},
    "prompt_saved": {"uz": "📝 «{name}» loyihasi ko'rsatmalari saqlandi.",
                     "ru": "📝 Инструкции проекта «{name}» сохранены.",
                     "en": "📝 Instructions for «{name}» saved."},
    "prompt_cleared": {"uz": "🧹 Ko'rsatmalar tozalandi.", "ru": "🧹 Инструкции очищены.",
                       "en": "🧹 Instructions cleared."},
    # --- модель / статус
    "choose_model": {"uz": "Modelni tanlang:", "ru": "Выбери модель:", "en": "Choose a model:"},
    "model_set": {"uz": "🧠 Model: {m}", "ru": "🧠 Модель: {m}", "en": "🧠 Model: {m}"},
    "status": {
        "uz": ("📁 Loyiha: {project}\n🧠 Model: {model}\n📄 Fayllar: {files} · 📝 Ko'rsatmalar: {prompt}\n\n"
               "Bugun:\n🖼 Rasmlar: {img} / {img_lim}\n💬 Xabarlar: {msg} / {msg_lim}\n🔊 Ovoz: {vo} / {vo_lim}"),
        "ru": ("📁 Проект: {project}\n🧠 Модель: {model}\n📄 Файлов: {files} · 📝 Инструкции: {prompt}\n\n"
               "Сегодня:\n🖼 Картинок: {img} из {img_lim}\n💬 Сообщений: {msg} из {msg_lim}\n🔊 Озвучек: {vo} из {vo_lim}"),
        "en": ("📁 Project: {project}\n🧠 Model: {model}\n📄 Files: {files} · 📝 Instructions: {prompt}\n\n"
               "Today:\n🖼 Images: {img} of {img_lim}\n💬 Messages: {msg} of {msg_lim}\n🔊 Voice: {vo} of {vo_lim}"),
    },
    "yes": {"uz": "bor", "ru": "есть", "en": "yes"},
    "no": {"uz": "yo'q", "ru": "нет", "en": "no"},
    # --- клиенты
    "clients_none": {"uz": "Hozircha mijozlar yo'q. «➕ Mijoz qo'shish» tugmasini bosing.",
                     "ru": "Клиентов пока нет. Нажмите «➕ Добавить клиента».",
                     "en": "No clients yet. Tap «➕ Add client»."},
    "clients_title": {"uz": "👥 <b>Mijozlar</b> (bugun: xabarlar / rasmlar)\n",
                      "ru": "👥 <b>Клиенты</b> (сегодня: сообщений / картинок)\n",
                      "en": "👥 <b>Clients</b> (today: messages / images)\n"},
    "client_remove_btn": {"uz": "❌ Olib tashlash: {n}", "ru": "❌ Убрать: {n}", "en": "❌ Remove: {n}"},
    "client_removed": {"uz": "🚫 {id} uchun kirish yopildi.", "ru": "🚫 Доступ закрыт для {id}.",
                       "en": "🚫 Access removed for {id}."},
    "no_name": {"uz": "ismsiz", "ru": "без имени", "en": "no name"},
    "add_client_help": {
        "uz": ("Mijozni qanday qo'shish:\n\n📇 «Kontaktlardan tanlash» tugmasini bosing\n— yoki —\n"
               "🔢 Uning ID raqamini yuboring (mijoz botga /myid yozib bilib oladi).\n"
               "ID va ismni birga yuborish mumkin: <code>123456789 Sin</code>"),
        "ru": ("Как добавить клиента:\n\n📇 Нажмите «Выбрать из контактов»\n— или —\n"
               "🔢 Пришлите его ID цифрами (человек узнает ID, написав боту /myid).\n"
               "Можно сразу ID и имя: <code>123456789 Син</code>"),
        "en": ("How to add a client:\n\n📇 Tap «Pick from contacts»\n— or —\n"
               "🔢 Send their ID as digits (they can get it by sending /myid to the bot).\n"
               "You can add a name too: <code>123456789 Sin</code>"),
    },
    "need_digits": {"uz": "ID ni raqamlarda yuboring (masalan 123456789) yoki «❌ Bekor qilish» ni bosing.",
                    "ru": "Пришлите ID цифрами (например 123456789) или нажмите «❌ Отмена».",
                    "en": "Send the ID as digits (e.g. 123456789) or tap «❌ Cancel»."},
    "clients_added": {"uz": "✅ Kirish ochildi: {names}", "ru": "✅ Доступ открыт: {names}",
                      "en": "✅ Access granted: {names}"},
    # --- озвучка
    "btn_voice_on": {"uz": "🔊 Ovoz: yoq", "ru": "🔊 Голос: вкл", "en": "🔊 Voice: on"},
    "btn_voice_off": {"uz": "🔇 Ovoz: o'chiq", "ru": "🔇 Голос: выкл", "en": "🔇 Voice: off"},
    "voice_mode_on": {"uz": "🔊 Endi barcha javoblarni ovoz bilan ham yuboraman.",
                      "ru": "🔊 Теперь буду присылать все ответы ещё и голосом.",
                      "en": "🔊 I'll now send every answer as voice too."},
    "voice_mode_off": {"uz": "🔇 Ovoz o'chirildi. Javob ostidagi 🔊 tugmasi bilan tinglash mumkin.",
                       "ru": "🔇 Голос выключен. Послушать ответ можно кнопкой 🔊 под ним.",
                       "en": "🔇 Voice off. You can still listen with the 🔊 button under an answer."},
    "btn_listen": {"uz": "🔊 Tinglash", "ru": "🔊 Прослушать", "en": "🔊 Listen"},
    "tts_fail": {"uz": "⚠️ Ovozga aylantirib bo'lmadi: {e}", "ru": "⚠️ Не удалось озвучить: {e}",
                 "en": "⚠️ Couldn't voice it: {e}"},
    "limit_voice": {"uz": "🔊 Bugungi ovoz limiti tugadi ({n}).", "ru": "🔊 На сегодня лимит озвучки исчерпан ({n}).",
                    "en": "🔊 Today's voice limit is reached ({n})."},
    "tts_expired": {"uz": "Bu javob endi mavjud emas.", "ru": "Этот ответ уже недоступен.",
                    "en": "This answer is no longer available."},
}

MODEL_DESC = {
    "gpt-6.2-sol": {"uz": "GPT-6.2 Sol — aqlli, optimal", "ru": "GPT-6.2 Sol — умный, оптимальный",
                    "en": "GPT-6.2 Sol — smart, balanced"},
    "gpt-6-luna": {"uz": "GPT-6 Luna — tez va arzon", "ru": "GPT-6 Luna — быстрый и дешёвый",
                   "en": "GPT-6 Luna — fast and cheap"},
    "gpt-6.2-astra": {"uz": "GPT-6.2 Astra — eng aqlli, qimmatroq", "ru": "GPT-6.2 Astra — самый умный, дороже",
                      "en": "GPT-6.2 Astra — smartest, pricier"},
}

# Тексты кнопок меню → действие (на всех языках)
MENU_ACTIONS = {}
for _key in ("btn_english", "btn_new", "btn_projects", "btn_prompt", "btn_files", "btn_model", "btn_status", "btn_lang",
             "btn_clients", "btn_add", "btn_cancel", "btn_voice_on", "btn_voice_off"):
    for _txt in T[_key].values():
        MENU_ACTIONS[_txt] = _key
