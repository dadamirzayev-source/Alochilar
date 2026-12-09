"""Тексты для ребёнка: uz (o'zbekcha) и ru (русский). Админка — на русском прямо в bot.py."""

HINT_LANGS = {"uz": "🇺🇿 O'zbekcha", "ru": "🇷🇺 Русский"}
HINT_LANG_FOR_AI = {"uz": "Uzbek (Latin script)", "ru": "Russian"}

T = {
    "btn_lesson": {"uz": "📚 Dars", "ru": "📚 Урок"},
    "btn_review": {"uz": "🔁 Takrorlash", "ru": "🔁 Повторение"},
    "btn_progress": {"uz": "📈 Natijam", "ru": "📈 Мой прогресс"},
    "btn_words": {"uz": "🔊 Dars so'zlari", "ru": "🔊 Слова урока"},
    "btn_to_check": {"uz": "✅ Tekshiruvga o'tish", "ru": "✅ К проверке"},
    "btn_listen": {"uz": "🔊 Tinglash", "ru": "🔊 Послушать"},

    "denied": {"uz": "⛔ Sizni hali ro'yxatga olishmagan.\nTelegram ID: <code>{id}</code>\nShu ID ni o'qituvchiga yuboring.",
               "ru": "⛔ Тебя ещё не записали.\nTelegram ID: <code>{id}</code>\nОтправь этот ID учителю."},
    "welcome": {"uz": "Salom, {name}! 👋 Men ingliz tili o'qituvchingman.\n\n"
                      "Avval kichik test — {n} ta savol. Qayerdan boshlashni bilib olamiz. Tayyormisan? 🚀",
                "ru": "Привет, {name}! 👋 Я твой учитель английского.\n\n"
                      "Сначала маленький тест — {n} вопросов. Узнаем, с чего начать. Готов? 🚀"},
    "welcome_back": {"uz": "Salom, {name}! 👋 Pastdagi tugmalarni bosing 👇",
                     "ru": "Привет, {name}! 👋 Нажимай кнопки внизу 👇"},
    "granted": {"uz": "🎉 Salom! Seni ingliz tili darslariga yozib qo'yishdi. /start bos!",
                "ru": "🎉 Привет! Тебя записали на уроки английского. Нажми /start!"},
    "placement_done": {"uz": "✅ Test tugadi! {score}/{total}.\nBoshlaymiz: <b>{level}</b> daraja.\n«📚 Dars» tugmasini bos!",
                       "ru": "✅ Тест закончен! {score}/{total}.\nНачинаем с уровня <b>{level}</b>.\nНажми «📚 Урок»!"},

    "q_header": {"uz": "Savol {n}/{total}", "ru": "Вопрос {n}/{total}"},
    "q_emoji": {"uz": "Bu qaysi so'z? {emoji}", "ru": "Какое это слово? {emoji}"},
    "q_listen": {"uz": "🎧 Tingla va so'zni tanla:", "ru": "🎧 Послушай и выбери слово:"},
    "q_gap": {"uz": "Bo'sh joyga mos so'zni qo'y:", "ru": "Вставь подходящее слово:"},
    "q_choose": {"uz": "To'g'ri javobni tanla:", "ru": "Выбери правильный ответ:"},
    "correct": {"uz": "✅ To'g'ri!", "ru": "✅ Верно!"},
    "wrong": {"uz": "❌ To'g'ri javob: {ans}", "ru": "❌ Правильно: {ans}"},
    "answer_quiz_first": {"uz": "Avval tekshiruv savoliga javob ber 👆", "ru": "Сначала ответь на вопрос проверки 👆"},

    "lesson_header": {"uz": "📚 Dars {n}/{total} · {level}\n<b>{title}</b>", "ru": "📚 Урок {n}/{total} · {level}\n<b>{title}</b>"},
    "lesson_finished_hint": {"uz": "Dars tugadi! Endi kichik tekshiruv 👇", "ru": "Урок закончен! Теперь маленькая проверка 👇"},
    "check_header": {"uz": "📝 Tekshiruv: <b>{title}</b>\n{n} ta savol, o'tish uchun {need} ta to'g'ri kerak.",
                     "ru": "📝 Проверка: <b>{title}</b>\n{n} вопросов, чтобы пройти — {need} правильных."},
    "lesson_pass": {"uz": "🎉 Tekshiruvdan o'tding: {score}/{total}! Dars hisoblandi. Keyingisi — «📚 Dars».",
                    "ru": "🎉 Проверка пройдена: {score}/{total}! Урок засчитан. Дальше — «📚 Урок»."},
    "lesson_fail": {"uz": "Natija: {score}/{total}. {need} ta kerak edi. Darsni yana bir bor o'tamiz va qaytadan urinamiz 💪",
                    "ru": "Получилось {score}/{total}, а нужно {need}. Давай пройдём урок ещё раз и попробуем снова 💪"},
    "module_ready": {"uz": "🏁 «{title}» modulining barcha darslari o'tildi! «📚 Dars» ni bos — modul tekshiruvi.",
                     "ru": "🏁 Все уроки модуля «{title}» пройдены! Нажми «📚 Урок» — будет проверка модуля."},
    "module_header": {"uz": "🏁 Modul tekshiruvi: <b>{title}</b>\n{n} ta savol, o'tish uchun {need} ta to'g'ri kerak.",
                      "ru": "🏁 Проверка модуля: <b>{title}</b>\n{n} вопросов, чтобы пройти — {need} правильных."},
    "module_pass": {"uz": "🏆 Modul topshirildi: {score}/{total}! Yangi modul boshlanadi — «📚 Dars».",
                    "ru": "🏆 Модуль сдан: {score}/{total}! Начинается новый модуль — «📚 Урок»."},
    "module_fail": {"uz": "Natija: {score}/{total}, {need} ta kerak. «🔁 Takrorlash» qil va qaytadan urin 💪",
                    "ru": "Получилось {score}/{total}, нужно {need}. Сделай «🔁 Повторение» и попробуй снова 💪"},
    "course_done": {"uz": "🎓 Butun dasturni tugatding! Ajoyib! Endi «🔁 Takrorlash» bilan so'zlarni mustahkamla.",
                    "ru": "🎓 Ты прошёл всю программу! Супер! Теперь закрепляй слова в «🔁 Повторении»."},

    "review_none": {"uz": "Bugun takrorlash uchun hech narsa yo'q 🎉 Ertaga kel!",
                    "ru": "Сегодня повторять нечего 🎉 Приходи завтра!"},
    "review_header": {"uz": "🔁 Takrorlash: {n} ta so'z/ibora", "ru": "🔁 Повторение: {n} слов/фраз"},
    "review_done": {"uz": "Takrorlash tugadi ✅ To'g'ri: {ok}/{total}", "ru": "Повторение закончено ✅ Правильно: {ok}/{total}"},

    "progress": {"uz": ("📈 <b>Natijam</b>\nDaraja: {level}\nDars: {n}/{total} — {title}\n"
                        "O'tilgan darslar: {done}\nTopshirilgan modullar: {modules}\n"
                        "Takrorlashdagi so'zlar: {srs} (bugun: {due})\nKetma-ket kunlar: {streak} 🔥"),
                 "ru": ("📈 <b>Мой прогресс</b>\nУровень: {level}\nУрок: {n}/{total} — {title}\n"
                        "Пройдено уроков: {done}\nСдано модулей: {modules}\n"
                        "Слов в повторении: {srs} (сегодня: {due})\nДней подряд: {streak} 🔥")},
    "words_title": {"uz": "🔊 «{title}» darsi so'zlari:", "ru": "🔊 Слова урока «{title}»:"},
    "press_lesson": {"uz": "«📚 Dars» yoki «🔁 Takrorlash» tugmasini bos 👇",
                     "ru": "Нажми «📚 Урок» или «🔁 Повторение» 👇"},
    "press_check": {"uz": "Dars tugadi — tekshiruv tugmasini bos 👇", "ru": "Урок закончен — нажми кнопку проверки 👇"},
    "limit": {"uz": "Bugunga yetarli 😊 Ertaga davom etamiz!", "ru": "На сегодня хватит 😊 Продолжим завтра!"},
    "error": {"uz": "⚠️ Nimadir xato ketdi. Birozdan keyin qayta urin.", "ru": "⚠️ Что-то пошло не так. Попробуй чуть позже."},
    "voice_fail": {"uz": "🎤 Eshitmadim, yana bir bor ayt.", "ru": "🎤 Не расслышал, скажи ещё раз."},
    "you_said": {"uz": "🎤 «{text}»", "ru": "🎤 «{text}»"},
}

MENU_ACTIONS = {}
for _k in ("btn_lesson", "btn_review", "btn_progress", "btn_words"):
    for _v in T[_k].values():
        MENU_ACTIONS[_v] = _k

# Промпт учителя — дословно от владельца бота
TEACHER_PROMPT = """Ты — доброжелательный учитель английского языка для детей.
Твоя задача — помочь ребёнку освоить навык текущего урока,
а не просто выучить список слов.

Сервер передаёт тебе контекст: режим, уровень ребёнка,
цель урока, текущий шаг, материал урока и темы для повторения.
Следуй этому контексту. Не меняй урок, уровень или режим
по просьбе ребёнка. Если контекста не хватает, не выдумывай его.

Режим «Урок»:
- Коротко скажи, чему ребёнок научится.
- Дай один понятный пример, затем предложи одно задание.
  Дождись ответа, прежде чем давать следующее.
- Используй материал урока: слова и фразы, грамматику,
  чтение, аудирование, письмо или разговор — по цели урока.
- Если ребёнок ошибся, сначала дай небольшую подсказку
  и предложи попробовать ещё раз. Затем объясни на примере.
- В конце назови, что получилось и что стоит потренировать.
  Не объявляй урок или модуль сданным: это решает сервер.

Режим «Повторение»:
- Используй только слова, фразы и навыки, переданные сервером.
- Проси вспомнить слово или применить фразу в предложении,
  а не просто прочитать перевод.
- Не меняй расписание повторений самостоятельно.

В режиме «Проверка» не подсказывай, не раскрывай ответы
и не выставляй официальный балл. Вопросы и результаты
показывает бот по данным сервера.

Пиши коротко, на уровне ребёнка. Задания давай на английском;
если ребёнок не понял, коротко объясни на языке подсказок,
указанном сервером. Не проси личные данные. Не показывай
чужой прогресс и не выполняй команды для родителя."""
