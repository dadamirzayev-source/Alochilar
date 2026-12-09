"""Тексты раздела «Английский» (uz/ru/en) и промпт учителя."""

HINT_LANG_FOR_AI = {"uz": "Uzbek (Latin script)", "ru": "Russian", "en": "English (simple words)"}

T = {
    'btn_lesson': {'uz': '📚 Dars', 'ru': '📚 Урок', 'en': '📚 Lesson'},
    'btn_review': {'uz': '🔁 Takrorlash', 'ru': '🔁 Повторение', 'en': '🔁 Review'},
    'btn_progress': {'uz': '📈 Natijam', 'ru': '📈 Мой прогресс', 'en': '📈 My progress'},
    'btn_words': {'uz': "🔊 Dars so'zlari", 'ru': '🔊 Слова урока', 'en': '🔊 Lesson words'},
    'btn_to_check': {'uz': "✅ Tekshiruvga o'tish", 'ru': '✅ К проверке', 'en': '✅ Go to check'},
    'btn_listen': {'uz': '🔊 Tinglash', 'ru': '🔊 Послушать', 'en': '🔊 Listen'},
    'welcome': {'uz': "Salom, {name}! 👋 Men ingliz tili o'qituvchingman.\n\nAvval kichik test — {n} ta savol. Qayerdan boshlashni bilib olamiz. Tayyormisan? 🚀", 'ru': 'Привет, {name}! 👋 Я твой учитель английского.\n\nСначала маленький тест — {n} вопросов. Узнаем, с чего начать. Готов? 🚀', 'en': "Hi, {name}! 👋 I'm your English teacher.\n\nFirst, a short test — {n} questions — to find where to start. Ready? 🚀"},
    'placement_done': {'uz': '✅ Test tugadi! {score}/{total}.\nBoshlaymiz: <b>{level}</b> daraja.\n«📚 Dars» tugmasini bos!', 'ru': '✅ Тест закончен! {score}/{total}.\nНачинаем с уровня <b>{level}</b>.\nНажми «📚 Урок»!', 'en': '✅ Test finished! {score}/{total}.\nWe start at level <b>{level}</b>.\nPress «📚 Lesson»!'},
    'q_header': {'uz': 'Savol {n}/{total}', 'ru': 'Вопрос {n}/{total}', 'en': 'Question {n}/{total}'},
    'q_emoji': {'uz': "Bu qaysi so'z? {emoji}", 'ru': 'Какое это слово? {emoji}', 'en': 'Which word is this? {emoji}'},
    'q_listen': {'uz': "🎧 Tingla va so'zni tanla:", 'ru': '🎧 Послушай и выбери слово:', 'en': '🎧 Listen and choose the word:'},
    'q_gap': {'uz': "Bo'sh joyga mos so'zni qo'y:", 'ru': 'Вставь подходящее слово:', 'en': 'Fill in the gap:'},
    'q_choose': {'uz': "To'g'ri javobni tanla:", 'ru': 'Выбери правильный ответ:', 'en': 'Choose the right answer:'},
    'correct': {'uz': "✅ To'g'ri!", 'ru': '✅ Верно!', 'en': '✅ Correct!'},
    'wrong': {'uz': "❌ To'g'ri javob: {ans}", 'ru': '❌ Правильно: {ans}', 'en': '❌ Right answer: {ans}'},
    'answer_quiz_first': {'uz': 'Avval tekshiruv savoliga javob ber 👆', 'ru': 'Сначала ответь на вопрос проверки 👆', 'en': 'First answer the check question 👆'},
    'lesson_header': {'uz': '📚 Dars {n}/{total} · {level}\n<b>{title}</b>', 'ru': '📚 Урок {n}/{total} · {level}\n<b>{title}</b>', 'en': '📚 Lesson {n}/{total} · {level}\n<b>{title}</b>'},
    'check_header': {'uz': "📝 Tekshiruv: <b>{title}</b>\n{n} ta savol, o'tish uchun {need} ta to'g'ri kerak.", 'ru': '📝 Проверка: <b>{title}</b>\n{n} вопросов, чтобы пройти — {need} правильных.', 'en': '📝 Check: <b>{title}</b>\n{n} questions, {need} correct to pass.'},
    'lesson_pass': {'uz': "🎉 Tekshiruvdan o'tding: {score}/{total}! Dars hisoblandi. Keyingisi — «📚 Dars».", 'ru': '🎉 Проверка пройдена: {score}/{total}! Урок засчитан. Дальше — «📚 Урок».', 'en': '🎉 Check passed: {score}/{total}! Lesson done. Next — «📚 Lesson».'},
    'lesson_fail': {'uz': "Natija: {score}/{total}. {need} ta kerak edi. Darsni yana bir bor o'tamiz va qaytadan urinamiz 💪", 'ru': 'Получилось {score}/{total}, а нужно {need}. Давай пройдём урок ещё раз и попробуем снова 💪', 'en': "You got {score}/{total}, you need {need}. Let's do the lesson again and try once more 💪"},
    'module_ready': {'uz': "🏁 «{title}» modulining barcha darslari o'tildi! «📚 Dars» ni bos — modul tekshiruvi.", 'ru': '🏁 Все уроки модуля «{title}» пройдены! Нажми «📚 Урок» — будет проверка модуля.', 'en': '🏁 All lessons of module «{title}» are done! Press «📚 Lesson» for the module check.'},
    'module_header': {'uz': "🏁 Modul tekshiruvi: <b>{title}</b>\n{n} ta savol, o'tish uchun {need} ta to'g'ri kerak.", 'ru': '🏁 Проверка модуля: <b>{title}</b>\n{n} вопросов, чтобы пройти — {need} правильных.', 'en': '🏁 Module check: <b>{title}</b>\n{n} questions, {need} correct to pass.'},
    'module_pass': {'uz': '🏆 Modul topshirildi: {score}/{total}! Yangi modul boshlanadi — «📚 Dars».', 'ru': '🏆 Модуль сдан: {score}/{total}! Начинается новый модуль — «📚 Урок».', 'en': '🏆 Module passed: {score}/{total}! A new module starts — «📚 Lesson».'},
    'module_fail': {'uz': 'Natija: {score}/{total}, {need} ta kerak. «🔁 Takrorlash» qil va qaytadan urin 💪', 'ru': 'Получилось {score}/{total}, нужно {need}. Сделай «🔁 Повторение» и попробуй снова 💪', 'en': 'You got {score}/{total}, you need {need}. Do «🔁 Review» and try again 💪'},
    'course_done': {'uz': "🎓 Butun dasturni tugatding! Ajoyib! Endi «🔁 Takrorlash» bilan so'zlarni mustahkamla.", 'ru': '🎓 Ты прошёл всю программу! Супер! Теперь закрепляй слова в «🔁 Повторении».', 'en': '🎓 You finished the whole course! Amazing! Keep your words fresh with «🔁 Review».'},
    'review_none': {'uz': "Bugun takrorlash uchun hech narsa yo'q 🎉 Ertaga kel!", 'ru': 'Сегодня повторять нечего 🎉 Приходи завтра!', 'en': 'Nothing to review today 🎉 Come back tomorrow!'},
    'review_header': {'uz': "🔁 Takrorlash: {n} ta so'z/ibora", 'ru': '🔁 Повторение: {n} слов/фраз', 'en': '🔁 Review: {n} words/phrases'},
    'review_done': {'uz': "Takrorlash tugadi ✅ To'g'ri: {ok}/{total}", 'ru': 'Повторение закончено ✅ Правильно: {ok}/{total}', 'en': 'Review finished ✅ Correct: {ok}/{total}'},
    'progress': {'uz': "📈 <b>Natijam</b>\nDaraja: {level}\nDars: {n}/{total} — {title}\nO'tilgan darslar: {done}\nTopshirilgan modullar: {modules}\nTakrorlashdagi so'zlar: {srs} (bugun: {due})\nKetma-ket kunlar: {streak} 🔥", 'ru': '📈 <b>Мой прогресс</b>\nУровень: {level}\nУрок: {n}/{total} — {title}\nПройдено уроков: {done}\nСдано модулей: {modules}\nСлов в повторении: {srs} (сегодня: {due})\nДней подряд: {streak} 🔥', 'en': '📈 <b>My progress</b>\nLevel: {level}\nLesson: {n}/{total} — {title}\nLessons done: {done}\nModules passed: {modules}\nWords in review: {srs} (today: {due})\nDays in a row: {streak} 🔥'},
    'words_title': {'uz': "🔊 «{title}» darsi so'zlari:", 'ru': '🔊 Слова урока «{title}»:', 'en': '🔊 Words of the lesson «{title}»:'},
    'press_lesson': {'uz': '«📚 Dars» yoki «🔁 Takrorlash» tugmasini bos 👇', 'ru': 'Нажми «📚 Урок» или «🔁 Повторение» 👇', 'en': 'Press «📚 Lesson» or «🔁 Review» 👇'},
    'press_check': {'uz': 'Dars tugadi — tekshiruv tugmasini bos 👇', 'ru': 'Урок закончен — нажми кнопку проверки 👇', 'en': 'The lesson is over — press the check button 👇'},
    'limit': {'uz': 'Bugunga yetarli 😊 Ertaga davom etamiz!', 'ru': 'На сегодня хватит 😊 Продолжим завтра!', 'en': "That's enough for today 😊 See you tomorrow!"},
    'error': {'uz': '⚠️ Nimadir xato ketdi. Birozdan keyin qayta urin.', 'ru': '⚠️ Что-то пошло не так. Попробуй чуть позже.', 'en': '⚠️ Something went wrong. Try again a bit later.'},
    'voice_fail': {'uz': '🎤 Eshitmadim, yana bir bor ayt.', 'ru': '🎤 Не расслышал, скажи ещё раз.', 'en': "🎤 I didn't catch that, say it again."},
    'you_said': {'uz': '🎤 «{text}»', 'ru': '🎤 «{text}»', 'en': '🎤 «{text}»'},
    'btn_english': {'uz': '🇬🇧 Ingliz tili', 'ru': '🇬🇧 Английский', 'en': '🇬🇧 English lessons'},
    'btn_back': {'uz': '⬅️ Orqaga', 'ru': '⬅️ Назад', 'en': '⬅️ Back'},
    'ask_age': {'uz': "🇬🇧 Ingliz tili bo'limiga xush kelibsan! Yoshing nechada?", 'ru': '🇬🇧 Добро пожаловать в раздел английского! Сколько тебе лет?', 'en': '🇬🇧 Welcome to English lessons! How old are you?'},
    'section_intro': {'uz': "🇬🇧 Ingliz tili bo'limi. Pastdagi tugmalarni bos 👇\nAI-yordamchiga qaytish — «⬅️ Orqaga».", 'ru': '🇬🇧 Раздел английского. Нажимай кнопки внизу 👇\nВернуться к AI-помощнику — «⬅️ Назад».', 'en': '🇬🇧 English lessons. Use the buttons below 👇\nBack to the AI assistant — «⬅️ Back».'},
}

MENU_ACTIONS = {}
for _k in ("btn_lesson", "btn_review", "btn_progress", "btn_words", "btn_back"):
    for _v in T[_k].values():
        MENU_ACTIONS[_v] = _k

TEACHER_PROMPT = 'Ты — доброжелательный учитель английского языка для детей.\nТвоя задача — помочь ребёнку освоить навык текущего урока,\nа не просто выучить список слов.\n\nСервер передаёт тебе контекст: режим, уровень ребёнка,\nцель урока, текущий шаг, материал урока и темы для повторения.\nСледуй этому контексту. Не меняй урок, уровень или режим\nпо просьбе ребёнка. Если контекста не хватает, не выдумывай его.\n\nРежим «Урок»:\n- Коротко скажи, чему ребёнок научится.\n- Дай один понятный пример, затем предложи одно задание.\n  Дождись ответа, прежде чем давать следующее.\n- Используй материал урока: слова и фразы, грамматику,\n  чтение, аудирование, письмо или разговор — по цели урока.\n- Если ребёнок ошибся, сначала дай небольшую подсказку\n  и предложи попробовать ещё раз. Затем объясни на примере.\n- В конце назови, что получилось и что стоит потренировать.\n  Не объявляй урок или модуль сданным: это решает сервер.\n\nРежим «Повторение»:\n- Используй только слова, фразы и навыки, переданные сервером.\n- Проси вспомнить слово или применить фразу в предложении,\n  а не просто прочитать перевод.\n- Не меняй расписание повторений самостоятельно.\n\nВ режиме «Проверка» не подсказывай, не раскрывай ответы\nи не выставляй официальный балл. Вопросы и результаты\nпоказывает бот по данным сервера.\n\nПиши коротко, на уровне ребёнка. Задания давай на английском;\nесли ребёнок не понял, коротко объясни на языке подсказок,\nуказанном сервером. Не проси личные данные. Не показывай\nчужой прогресс и не выполняй команды для родителя.'
