"""Uch til: o'zbekcha matn yuborish oldidan rus yoki ingliz tiliga o'giriladi.

Bot hamma matnni o'zbekcha tuzadi. MATN dagi har qator: o'zbekcha | ruscha | inglizcha. {} o'zgaruvchi joyi,
tarjimada tartib o'zgarsa {0}, {1} yoziladi. Yangi matn qo'shilsa, shu yerga ham qator qo'shing (test tekshiradi).
"""
from __future__ import annotations

import re
from contextvars import ContextVar
from functools import lru_cache

LANGS = {"uz": "🇺🇿 O'zbekcha", "ru": "🇷🇺 Русский", "en": "🇬🇧 English"}
LANG: ContextVar[str] = ContextVar("til", default="uz")

MATN = r"""
<b>Tahlil</b> | <b>Анализ</b> | <b>Analysis</b>
/tahlil TEVA: 7 darvoza, ball, qiymat, kirish/stop/TP | /tahlil TEVA: 7 критериев, балл, оценка, вход/стоп/TP | /tahlil TEVA: 7 gates, score, value, entry/stop/TP
/qiymat TEVA 8 9 2200: o'sish 8%, WACC 9%, FCF $2200 mln (oxirgi ikkitasi ixtiyoriy) | /qiymat TEVA 8 9 2200: рост 8%, WACC 9%, FCF $2200 млн (последние два по желанию) | /qiymat TEVA 8 9 2200: growth 8%, WACC 9%, FCF $2200M (last two optional)
/hisobot TEVA: AI bilan 3000+ so'zli tahlil (Gemini kaliti kerak) | /hisobot TEVA: отчёт ИИ на 3000+ слов (нужен ключ Gemini) | /hisobot TEVA: 3000+ word AI report (needs a Gemini key)
/ai savolingiz | /ai ваш вопрос | /ai your question
<b>Ro'yxatlar va skaner</b> | <b>Списки и сканер</b> | <b>Watchlists and scanner</b>
/qosh 1 TEVA AMZN: birinchi ro'yxatga | /qosh 1 TEVA AMZN: в первый список | /qosh 1 TEVA AMZN: add to list 1
/qosh 2 NVDA LLY: ikkinchi ro'yxatga | /qosh 2 NVDA LLY: во второй список | /qosh 2 NVDA LLY: add to list 2
/skaner: hozir tekshirish (har ish kuni 18:00 da o'zi ishlaydi) | /skaner: проверить сейчас (сам работает каждый торговый день в 18:00) | /skaner: scan now (runs itself every trading day at 18:00)
/kuch 5: faqat kamida 5 ta darvozasi yashillar bo'yicha kirish xabari | /kuch 5: сигналы входа только при 5 и более зелёных критериях | /kuch 5: entry alerts only with 5 or more green gates
<b>Ogohlantirish</b> | <b>Оповещения</b> | <b>Price alerts</b>
/ogoh TEVA 39.4: narx shu darajaga yetganda xabar | /ogoh TEVA 39.4: сообщить, когда цена дойдёт до уровня | /ogoh TEVA 39.4: message me when the price gets there
/ogoh: ro'yxat · /ogoh ochir 3 | /ogoh: список · /ogoh ochir 3: удалить | /ogoh: list · /ogoh ochir 3: delete
<b>Pozitsiyalar</b> | <b>Позиции</b> | <b>Positions</b>
/pozitsiya TEVA 10 39.4 37.8 41.1: soni, kirish, stop, TP | /pozitsiya TEVA 10 39.4 37.8 41.1: количество, вход, стоп, TP | /pozitsiya TEVA 10 39.4 37.8 41.1: quantity, entry, stop, TP
/pozitsiyalar · /yop TEVA 41 5 (narx, soni) · /jurnal | /pozitsiyalar · /yop TEVA 41 5 (цена, количество) · /jurnal | /pozitsiyalar · /yop TEVA 41 5 (price, quantity) · /jurnal
<b>Risk</b> | <b>Риск</b> | <b>Risk</b>
/portfel 5000 1: kapital $5000, bitta bitimda 1% risk | /portfel 5000 1: капитал $5000, риск 1% на сделку | /portfel 5000 1: capital $5000, 1% risk per trade
/hajm TEVA 39.4 37.8: nechta aksiya olish mumkin | /hajm TEVA 39.4 37.8: сколько акций можно купить | /hajm TEVA 39.4 37.8: how many shares to buy
<b>Yangiliklar va kanal</b> | <b>Новости и канал</b> | <b>News and channel</b>
/yangiliklar: hozirgi xabarnoma (har kuni 08:30 da o'zi keladi) | /yangiliklar: сводка сейчас (сама приходит каждый день в 08:30) | /yangiliklar: digest now (arrives by itself daily at 08:30)
/yangiliklar 9:00: vaqtini o'zgartirish · /yangiliklar ochir | /yangiliklar 9:00: изменить время · /yangiliklar ochir: выключить | /yangiliklar 9:00: change the time · /yangiliklar ochir: turn off
/post: kanal uchun tayyor post, siz tasdiqlagach chiqadi | /post: готовый пост для канала, выходит после вашего подтверждения | /post: a ready channel post, published after you approve it
/kanal @kanalingiz: kanalni ulash · /kanal avto: kunlik post o'zi chiqadi | /kanal @kanalingiz: подключить канал · /kanal avto: публиковать пост дня автоматически | /kanal @kanalingiz: connect your channel · /kanal avto: publish the daily post automatically
/ilova: portfel, ro'yxat, tahlil va yangiliklar bitta oynada | /ilova: портфель, списки, анализ и новости в одном окне | /ilova: portfolio, watchlists, analysis and news in one window
Fed qarori va muhim iqtisodiy ma'lumot chiqqanda darhol xabar beraman. | О решениях ФРС и важных данных сообщаю сразу. | I message you at once on Fed decisions and key economic data.
<b>Boshqa</b> | <b>Другое</b> | <b>Other</b>
/ruxsat: boshqa akkauntingizga ruxsat berish | /ruxsat: доступ для другого вашего аккаунта | /ruxsat: give your other account access
/til: tilni almashtirish | /til: сменить язык | /til: change language
Ticker yozsangiz ham tahlil qilaman. Bot buyurtma bermaydi, bitimni IBKR'da o'zingiz qilasiz. | Можно просто написать тикер. Бот не выставляет заявки, сделки вы делаете сами в IBKR. | You can also just type a ticker. The bot places no orders; you trade in IBKR yourself.
Aksiyaning to'liq tahlili | Полный анализ акции | Full stock analysis
O'z farazingiz bilan DCF | DCF с вашими допущениями | DCF with your own assumptions
AI: 3000+ so'zli hisobot | ИИ: отчёт на 3000+ слов | AI: 3000+ word report
AI ga savol | Вопрос к ИИ | Ask the AI
Kuzatuv ro'yxati | Список наблюдения | Watchlist
Ro'yxatga qo'shish | Добавить в список | Add to a list
Ro'yxatdan o'chirish | Удалить из списка | Remove from a list
Ikkala ro'yxatni hozir tekshirish | Проверить оба списка сейчас | Scan both lists now
Kirish xabari uchun kuch chegarasi | Порог силы для сигнала входа | Strength threshold for entry alerts
Narx ogohlantirishlari | Оповещения о цене | Price alerts
Ochiq pozitsiyalar | Открытые позиции | Open positions
Pozitsiya qo'shish | Добавить позицию | Add a position
Pozitsiyani yopish | Закрыть позицию | Close a position
Bitimlar statistikasi | Статистика сделок | Trade statistics
Kapital va riskni sozlash | Настроить капитал и риск | Set capital and risk
Nechta aksiya olish | Сколько акций купить | How many shares to buy
Zakot hisobi (2.5%) | Расчёт закята (2.5%) | Zakat calculation (2.5%)
Darslik: 9 ta dars | Учебник: 9 уроков | Course: 9 lessons
Dars matnlari o'zbek tilida. | Тексты уроков на узбекском языке. | The lesson texts are in Uzbek.
📚 <b>Darslik</b> | 📚 <b>Учебник</b> | 📚 <b>Course</b>
Darsni tanlang. | Выберите урок. | Choose a lesson.
💡 Qisqa maslahat | 💡 Короткий совет | 💡 Quick tip
◀️ Oldingi | ◀️ Назад | ◀️ Previous
Keyingi ▶️ | Далее ▶️ | Next ▶️
📄 Slaydlar | 📄 Слайды | 📄 Slides
📚 Ro'yxat | 📚 Список | 📚 List
Bu darsning slaydlari hali yuklanmagan. darslar.zip faylini shu yerga yuboring. | Слайды этого урока ещё не загружены. Отправьте сюда файл darslar.zip. | The slides for this lesson are not loaded yet. Send the file darslar.zip here.
Fayl 20 MB dan katta, Telegram uni botga bermaydi. Darslarni bittalab yuboring. | Файл больше 20 МБ, Telegram не передаёт его боту. Отправьте уроки по одному. | The file is over 20 MB, so Telegram will not pass it to the bot. Send the lessons one by one.
✅ Slaydlar saqlandi. Darslar: {}. Ochish: /dars | ✅ Слайды сохранены. Уроки: {}. Открыть: /dars | ✅ Slides saved. Lessons: {}. Open: /dars
Bu fayl darslardan biriga o'xshamadi. darslar.zip yoki dars nomi yozilgan PDF, PPTX yuboring. | Этот файл не похож ни на один урок. Отправьте darslar.zip либо PDF, PPTX с названием урока. | This file does not look like any lesson. Send darslar.zip, or a PDF or PPTX named after the lesson.
Kunlik skanerni yoqish yoki o'chirish | Включить или выключить дневной сканер | Turn the daily scanner on or off
Kunlik yangilik va hisobotlar taqvimi | Новости дня и календарь отчётов | Daily news and calendar
Kanal uchun post tayyorlash | Подготовить пост для канала | Prepare a channel post
Kanalni ulash | Подключить канал | Connect the channel
Ilovani ochish | Открыть приложение | Open the app
📱 Ilovani ochish | 📱 Открыть приложение | 📱 Open the app
Ilova | Приложение | App
Ilovani yopib, botdan qayta oching. | Закройте приложение и откройте его снова из бота. | Close the app and open it again from the bot.
Bu shaxsiy ilova. Kirish uchun botga /start yuborib, ruxsat so'rang. | Это личное приложение. Для доступа отправьте боту /start и запросите разрешение. | This is a private app. Send the bot /start to ask for access.
Kiritilgan qiymat noto'g'ri, tekshirib qayta yozing. | Значение введено неверно, проверьте и введите снова. | That value is not valid. Check it and try again.
{} hali botga ulanmagan. Manzil to'g'riligini tekshiring va 2-3 daqiqadan keyin qayta yuboring. | {} ещё не подключён к боту. Проверьте адрес и отправьте снова через 2-3 минуты. | {} is not connected to the bot yet. Check the address and send it again in 2-3 minutes.
Ilova uchun bir marta internet manzili ochish kerak: | Для приложения нужно один раз открыть адрес в интернете: | The app needs a public address, set up once:
1. Railway'da bot xizmatini oching: Settings > Networking > Public Networking. | 1. Откройте сервис бота в Railway: Settings > Networking > Public Networking. | 1. Open the bot service in Railway: Settings > Networking > Public Networking.
2. Generate Domain tugmasini bosing. Port so'ralsa, taklif qilinganini qoldiring. | 2. Нажмите Generate Domain. Если спросит порт, оставьте предложенный. | 2. Press Generate Domain. If it asks for a port, keep the suggested one.
3. Chiqqan manzilni nusxalab, shu yerga yuboring. | 3. Скопируйте полученный адрес и отправьте сюда. | 3. Copy the address you get and send it here.
Portfel, ro'yxat, tahlil, yangiliklar va AI bitta oynada. Tugma yozish joyi yonida ham turadi. | Портфель, списки, анализ, новости и ИИ в одном окне. Кнопка есть и рядом с полем ввода. | Portfolio, lists, analysis, news and AI in one window. The button is also next to the message field.
Boshqa akkauntimga ruxsat berish | Доступ для другого моего аккаунта | Give my other account access
Tilni almashtirish | Сменить язык | Change language
Joriy sozlamalar | Текущие настройки | Current settings
Barcha buyruqlar | Все команды | All commands
Til: {} | Язык: {} | Language: {}
Tilni tanlang: | Выберите язык: | Choose a language:
Kutilmagan xato, tafsiloti jurnalda (bot.log yoki Deploy Logs). | Непредвиденная ошибка, подробности в журнале (bot.log или Deploy Logs). | Unexpected error, details are in the log (bot.log or Deploy Logs).
Bunday yozing: | Напишите так: | Write it like this:
yo'q (qarz qiymatdan katta) | нет (долг больше стоимости) | none (debt exceeds value)
Bepul kalitda Google qidiruvi yo'q, manbalar Yahoo'dan olindi. | В бесплатном ключе нет поиска Google, источники взяты из Yahoo. | The free key has no Google Search, sources come from Yahoo.
⚠️ Stop belgilanmadi. | ⚠️ Стоп не указан. | ⚠️ No stop set.
{} kapitalning {} qismi. Dars qoidasi: 10% dan oshmasin. | {} занимает {} капитала. Правило курса: не больше 10%. | {} is {} of capital. Course rule: no more than 10%.
<b>Jurnal: {} ta bitim</b> | <b>Журнал: сделок {}</b> | <b>Journal: {} trades</b>
Jami foyda/zarar: | Итого прибыль/убыток: | Total profit/loss:
Jami: | Итого: | Total:
Foydali bitimlar: | Прибыльных сделок: | Winning trades:
O'rtacha foyda ${}, o'rtacha zarar ${} | Средняя прибыль ${}, средний убыток ${} | Average win ${}, average loss ${}
Bitta bitimdan o'rtacha: | В среднем на сделку: | Average per trade:
Foyda/zarar nisbati: | Соотношение прибыль/убыток: | Win/loss ratio:
zararlar foydadan katta, stopni erta qo'ying | убытки больше прибыли, ставьте стоп ближе | losses exceed wins, set stops tighter
abadiy 2.5% | бессрочно 2.5% | terminal 2.5%
o'sish {}, WACC {}, abadiy | рост {}, WACC {}, бессрочно | growth {}, WACC {}, terminal
Yomon (-5 p.p.): | Плохой (-5 п.п.): | Bear (-5 pp):
O'rta: | Средний: | Base:
Yaxshi (+5 p.p.): | Хороший (+5 п.п.): | Bull (+5 pp):
Narx {}, xavfsizlik chegarasi | Цена {}, запас прочности | Price {}, margin of safety
hisobot yozilyapti, bir necha daqiqa kuting. | отчёт пишется, подождите несколько минут. | writing the report, give it a few minutes.
to'liq tahlil, {} so'z. | полный анализ, слов: {}. | full analysis, {} words.
AI xato qilishi mumkin, muhim raqamni manbadan tekshiring. | ИИ может ошибаться, важные цифры сверяйте с источником. | AI can be wrong; check key figures at the source.
Endi kamida {} ta darvozasi yashil aksiyalar bo'yicha kirish xabari beraman. | Теперь сигналы входа приходят при {} и более зелёных критериях. | Entry alerts now need at least {} green gates.
{} ta aksiya tekshirilyapti, odatda 1-3 daqiqa ketadi. Yangi qo'shilganlariga uzoqroq. | Проверяю акции ({}), обычно 1-3 минуты. Новые занимают больше времени. | Scanning {} stocks, usually 1-3 minutes. Newly added ones take longer.
Skaner allaqachon ishlayapti, natijasini kuting. | Сканер уже работает, дождитесь результата. | The scanner is already running, wait for the result.
, narx olinmadi | , цена не получена | , no price
narx olinmadi | цена не получена | no price available
(narxi olinmaganlarsiz) | (без позиций, где нет цены) | (excluding positions with no price)
stop ⚠️ yo'q | стоп ⚠️ нет | stop ⚠️ none
stop {}, TP1 | стоп {}, TP1 | stop {}, TP1
stop {} · TP | стоп {} · TP | stop {} · TP
{} ta, {} | {} шт., {} | {} pcs, {}
Qo'shildi: | Добавлено: | Added:
Yopildi: | Закрыто: | Closed:
Natija <b>{}</b> (komissiyasiz). | Результат <b>{}</b> (без комиссии). | Result <b>{}</b> (before fees).
Kapital ${}, bitta bitimda risk {}% (${}). | Капитал ${}, риск на сделку {}% (${}). | Capital ${}, risk per trade {}% (${}).
xavf baliga ko'ra | по баллу риска | by risk score
umumiy qoida, tahlil olinmadi | общее правило, анализ не получен | general rule, no analysis available
Stop ishlasa zarar: | Убыток при срабатывании стопа: | Loss if stopped out:
Chegara: bitim riski | Ограничение: риск на сделку | Limit: risk per trade
Chegara: eng katta ulush {} | Ограничение: максимальная доля {} | Limit: maximum weight {}
{} ta</b>, | {} шт.</b>, | {} shares</b>,
bu risk chegarasida 1 ta ham aksiya sig'maydi. | при таком риске не помещается ни одной акции. | not even 1 share fits this risk limit.
{} dan zakot (2.5%): | Закят (2.5%) с {}: | Zakat (2.5%) on {}:
Nisob, muddat va aksiyaning qaysi qismi hisobga kirishini ulamodan aniqlang: bu faqat arifmetika. | Нисаб, срок и облагаемую часть акций уточните у учёного: это только арифметика. | Check nisab, timing and which part of a stock counts with a scholar: this is arithmetic only.
Kapital: kiritilmagan | Капитал: не указан | Capital: not set
Kapital: | Капитал: | Capital:
Bitim riski: | Риск на сделку: | Risk per trade:
Kunlik skaner (18:00): | Дневной сканер (18:00): | Daily scanner (18:00):
Kirish xabari: kamida {}/7 yashil | Сигнал входа: от {}/7 зелёных | Entry alert: at least {}/7 green
AI kaliti: bor | Ключ ИИ: есть | AI key: set
AI kaliti: yo'q | Ключ ИИ: нет | AI key: missing
Xabarnoma: | Сводка: | Digest:
Kanal: ulanmagan | Канал: не подключён | Channel: not connected
Kanal: | Канал: | Channel:
yoqilgan | включён | on
o'chirilgan | выключен | off
Ma'lumot manbai: Yahoo Finance, Fed, CNBC | Источники данных: Yahoo Finance, ФРС, CNBC | Data sources: Yahoo Finance, Fed, CNBC
botga qo'shildi. Ro'yxat va o'chirish: /ruxsat | добавлен(а) в бот. Список и удаление: /ruxsat | now has access to the bot. List and remove: /ruxsat
Ruxsatni faqat botga birinchi ulangan akkaunt beradi. | Доступ выдаёт только первый подключённый аккаунт. | Only the first connected account can give access.
Boshqa akkauntingizda shu havolani ochib, START bosing: | Откройте эту ссылку в другом аккаунте и нажмите START: | Open this link in your other account and press START:
Havola ochilmasa, o'sha akkauntdan botga shuni yuboring: | Если ссылка не открывается, отправьте боту с того аккаунта: | If the link does not open, send this to the bot from that account:
Havola 1 soat ishlaydi va bitta akkauntga yaraydi. Uni ochgan odam ro'yxat va pozitsiyalaringizni ko'radi, shuning uchun boshqaga bermang. | Ссылка действует 1 час и для одного аккаунта. Открывший увидит ваши списки и позиции, поэтому никому её не передавайте. | The link works for 1 hour and one account. Whoever opens it sees your lists and positions, so do not share it.
<b>Ruxsati bor akkauntlar</b> | <b>Аккаунты с доступом</b> | <b>Accounts with access</b>
: o'chirish <code> | : удалить <code> | : remove <code>
endi botdan foydalana olmaydi. | больше не имеет доступа к боту. | no longer has access.
Bunday akkaunt yo'q. Ro'yxat: /ruxsat | Такого аккаунта нет. Список: /ruxsat | No such account. List: /ruxsat
🤖 TrendIQ AI: savol bering | 🤖 TrendIQ AI: задать вопрос | 🤖 TrendIQ AI: ask a question
📈 Tahlil | 📈 Анализ | 📈 Analysis
🔍 Skaner | 🔍 Сканер | 🔍 Scanner
⭐ Kuzatuv | ⭐ Списки | ⭐ Watchlist
📓 Jurnal | 📓 Журнал | 📓 Journal
💼 Pozitsiyalar | 💼 Позиции | 💼 Positions
⚙️ Sozlama | ⚙️ Настройки | ⚙️ Settings
📊 Demo savdo | 📊 Демо-торговля | 📊 Demo trading
📊 Demo xarid | 📊 Демо-покупка | 📊 Demo buy
📊 <b>Demo savdo</b> | 📊 <b>Демо-торговля</b> | 📊 <b>Demo trading</b>
📅 Taqvim | 📅 Календарь | 📅 Calendar
📅 <b>Taqvim (Toshkent vaqti)</b> | 📅 <b>Календарь (время Ташкента)</b> | 📅 <b>Calendar (Tashkent time)</b>
📚 Darslik | 📚 Учебник | 📚 Course
📰 Yangiliklar | 📰 Новости | 📰 News
❓ Yordam | ❓ Помощь | ❓ Help
📱 Ilova | 📱 Приложение | 📱 App
👋 Salom! Men TrendIQ, aksiyani kurs darslaridagi 7 darvoza bo'yicha tekshiraman. | 👋 Здравствуйте! Я TrendIQ, проверяю акции по 7 критериям из уроков курса. | 👋 Hello! I'm TrendIQ. I check stocks against the 7 gates from the course.
Pastdagi tugmalardan birini bosing yoki ticker yozing, masalan: | Нажмите одну из кнопок внизу или напишите тикер, например: | Press a button below or type a ticker, for example:
Bot yordamchi vosita. Har bir qarorni o'zingiz tekshiring. | Бот только помогает. Каждое решение проверяйте сами. | The bot is only a helper. Check every decision yourself.
🎯 <b>Portfelingiz hajmi</b> | 🎯 <b>Размер вашего портфеля</b> | 🎯 <b>Your portfolio size</b>
Nechta aksiya olish va risk shu raqamga qarab hisoblanadi (bitta bitimda risk {}%). | По этой сумме считаются количество акций и риск (риск на сделку {}%). | Share counts and risk are worked out from this number (risk per trade {}%).
Taxminiy summani tanlang, keyin Sozlama orqali o'zgartirasiz. | Выберите примерную сумму, потом её можно изменить в настройках. | Pick a rough amount. You can change it later in Settings.
✏️ Boshqa summa | ✏️ Другая сумма | ✏️ Other amount
Portfelingiz hajmini dollarda yozing, masalan: 5000 | Напишите размер портфеля в долларах, например: 5000 | Type your portfolio size in dollars, for example: 5000
🤖 Savolingizni yozing. Masalan: P/E nima va qachon aldaydi? | 🤖 Напишите вопрос. Например: что такое P/E и когда он обманывает? | 🤖 Type your question. For example: what is P/E and when does it mislead?
📈 Ticker yozing yoki tanlang: | 📈 Напишите тикер или выберите: | 📈 Type a ticker or choose one:
🔍 <b>Oxirgi skaner: {}</b> | 🔍 <b>Последний сканер: {}</b> | 🔍 <b>Last scan: {}</b>
 · kirish {} · stop {} · {}/7 yashil |  · вход {} · стоп {} · {}/7 зелёных |  · entry {} · stop {} · {}/7 green
Hozir mos kirish yo'q. Kutish ham qaror. | Сейчас подходящих входов нет. Ждать тоже решение. | No good entries right now. Waiting is a decision too.
🔄 Hozir tekshirish | 🔄 Проверить сейчас | 🔄 Scan now
💰 Portfel hajmi | 💰 Размер портфеля | 💰 Portfolio size
🌐 Til | 🌐 Язык | 🌐 Language
🔔 Kunlik skaner: yoqish/o'chirish | 🔔 Ежедневный сканер: вкл/выкл | 🔔 Daily scan: on/off
Iqtisodiy taqvim hozir olinmadi, birozdan keyin qayta bosing. | Экономический календарь сейчас недоступен, нажмите ещё раз чуть позже. | The economic calendar is unavailable right now, press again a little later.
<b>Kuzatuvdagi hisobotlar, 14 kun</b> | <b>Отчёты компаний из списков, 14 дней</b> | <b>Earnings on your watchlists, 14 days</b>
Birja yopiq kunlar: | Биржа закрыта: | Market closed on:
O'yin puli bilan mashq, haqiqiy buyurtma berilmaydi. | Тренировка на виртуальные деньги, реальные заявки не отправляются. | Practice with play money. No real orders are placed.
Hisob: | Счёт: | Account:
Bo'sh pul: | Свободно: | Cash:
Yopilgan: {} ta, foydali {}, natija {} $ | Закрыто: {}, прибыльных {}, результат {} $ | Closed: {}, winners {}, result {} $
➕ Sotib olish | ➕ Купить | ➕ Buy
Sotish: | Продать: | Sell:
🔄 Qaytadan boshlash | 🔄 Начать заново | 🔄 Start over
Qaysi aksiyani olamiz? Ticker yozing, masalan: AAPL | Какую акцию покупаем? Напишите тикер, например: AAPL | Which stock do we buy? Type a ticker, for example: AAPL
Qancha olamiz? Dars qoidasi: bitta aksiya 10% dan oshmasin. | На сколько покупаем? Правило курса: одна акция не больше 10%. | How much? Course rule: one stock stays under 10%.
Demo hisobda bo'sh pul yetmaydi: {}. Avval biror aksiyani soting. | На демо-счёте не хватает денег: {}. Сначала продайте что-нибудь. | Not enough cash in the demo account: {}. Sell something first.
✅ Demo: {} {} ta, {} dan olindi. | ✅ Демо: куплено {}, {} шт по {}. | ✅ Demo: bought {}, {} shares at {}.
✅ Demo: {} {} dan sotildi. Natija | ✅ Демо: {} продано по {}. Результат | ✅ Demo: sold {} at {}. Result
Demo hisobdagi hamma bitim o'chadi. Haqiqiy pozitsiyalaringizga tegilmaydi. | Все сделки демо-счёта удалятся. Реальные позиции не затрагиваются. | All demo trades will be deleted. Your real positions are not touched.
Ha, qaytadan | Да, заново | Yes, start over
Yo'q | Нет | No
✅ Bot yangilandi. Tugmalar endi yozish joyi ostida turadi. | ✅ Бот обновлён. Кнопки теперь под полем ввода. | ✅ The bot is updated. The buttons now sit below the message box.
DCF qo'llab bo'lmaydi (FCF manfiy yoki moliya kompaniyasi). | DCF неприменим (FCF отрицательный или финансовая компания). | DCF does not apply (negative FCF or a financial company).
{}-ro'yxat ({}) | Список {} ({}) | List {} ({})
bo'sh, qo'shish: | пусто, добавить: | empty, add with:
Skaner har ish kuni 18:00 da o'zi ishlaydi. Hozir tekshirish: /skaner | Сканер работает каждый торговый день в 18:00. Проверить сейчас: /skaner | The scanner runs every trading day at 18:00. Scan now: /skaner
Ogohlantirish yo'q. Misol: | Оповещений нет. Пример: | No alerts. Example:
<b>Ogohlantirishlar</b> | <b>Оповещения</b> | <b>Alerts</b>
O'chirish: <code> | Удалить: <code> | Delete: <code>
Kanal hali ulanmagan. Avval botni kanalga administrator qiling, keyin <code>/kanal @kanalingiz</code> yuboring. | Канал ещё не подключён. Сначала сделайте бота администратором канала, затем отправьте <code>/kanal @kanalingiz</code>. | No channel connected. Make the bot a channel administrator, then send <code>/kanal @kanalingiz</code>.
Bu post allaqachon chiqarilgan yoki yangisi bilan almashtirilgan. | Этот пост уже опубликован или заменён новым. | This post is already published or replaced by a newer one.
kanaliga chiqdi. | : опубликовано в канале. | : published to the channel.
Post tayyorlanyapti, 1-2 daqiqa kuting. | Пост готовится, подождите 1-2 минуты. | Preparing the post, 1-2 minutes.
Post tayyorlanmadi. | Пост не подготовлен. | The post was not prepared.
Post sarlavhalar asosida yozildi, chiqarishdan oldin havolalarni ko'rib chiqing. | Пост написан по заголовкам, перед публикацией просмотрите ссылки. | The post is based on headlines; check the links before publishing.
Matnni o'zgartirish uchun postga javob (reply) qilib yangi matnni yuboring. | Чтобы изменить текст, ответьте (reply) на пост новым текстом. | To change the text, reply to the post with the new text.
⚠️ Manbada topilmagan raqamlar, tekshiring: | ⚠️ Цифры, которых нет в источниках, проверьте: | ⚠️ Figures not found in the sources, check them:
Kanal uzildi, endi post chiqarib bo'lmaydi. | Канал отключён, публиковать больше нельзя. | Channel disconnected; posts can no longer go out.
Bot bu kanalga yoza olmaydi. Unga "Xabar joylash" huquqini bering: | Бот не может писать в этот канал. Дайте ему право «Публикация сообщений»: | The bot cannot post to this channel. Give it the "Post messages" right:
topilmadi yoki bot u yerda administrator emas. Qo'shish: | не найден или бот там не администратор. Добавить: | not found, or the bot is not an administrator there. Add it:
ulandi. Sinash: /post | подключён. Проверить: /post | connected. Try it: /post
Avtomatik rejimni o'chirish: /kanal tasdiq | Выключить автоматический режим: /kanal tasdiq | Turn automatic mode off: /kanal tasdiq
Kanal hali ulanmagan: /kanal | Канал ещё не подключён: /kanal | No channel connected yet: /kanal
Rejim: avtomatik. Kunlik post har kuni {} da kanalga o'zi chiqadi. | Режим: автоматический. Пост дня сам выходит в канале каждый день в {}. | Mode: automatic. The daily post goes to the channel by itself every day at {}.
Manbada topilmagan raqam bo'lsa, sizdan tasdiq kutadi. Tasdiqli rejimga qaytish: /kanal tasdiq | Если в посте есть число, которого нет в источнике, он ждёт вашего подтверждения. Вернуть подтверждение: /kanal tasdiq | If the post has a number missing from the sources, it waits for your approval. Back to approval: /kanal tasdiq
Rejim: tasdiqli. | Режим: с подтверждением. | Mode: approval.
O'zi chiqishi uchun: /kanal avto | Чтобы выходил сам: /kanal avto | To publish automatically: /kanal avto
Post faqat siz tugmani bosganda chiqadi. | Пост выходит, только когда вы нажмёте кнопку. | Posts go out only when you press the button.
Telegram javob bermadi. Kanalni tekshiring: post chiqqan bo'lishi mumkin. | Telegram не ответил. Проверьте канал: пост мог выйти. | Telegram did not answer. Check the channel: the post may be out.
Kanalga chiqmadi. Bot kanalda administrator ekanini va "Xabar joylash" huquqi borligini tekshiring: /kanal | Не опубликовано. Проверьте, что бот администратор канала с правом «Публикация сообщений»: /kanal | Not published. Check that the bot is a channel administrator with the "Post messages" right: /kanal
Kunlik xabarnoma yoqildi, vaqti {}. | Ежедневная сводка включена, время {}. | Daily digest is on, at {}.
Kunlik xabarnoma o'chirildi. Yoqish: /yangiliklar yoq | Ежедневная сводка выключена. Включить: /yangiliklar yoq | Daily digest is off. Turn on: /yangiliklar yoq
Kunlik xabarnoma endi har kuni {} da keladi (Toshkent vaqti). | Сводка теперь приходит каждый день в {} (время Ташкента). | The digest now arrives daily at {} (Tashkent time).
Ulangan kanal: <b>{}</b>. Uzish: | Подключённый канал: <b>{}</b>. Отключить: | Connected channel: <b>{}</b>. Disconnect:
1. Shu havolada kanalingizni tanlab, botga faqat "Xabar joylash" huquqini bering: | 1. По этой ссылке выберите канал и дайте боту только право «Публикация сообщений»: | 1. Open this link, choose your channel and give the bot only the "Post messages" right:
2. Menga yuboring: | 2. Отправьте мне: | 2. Send me:
✅ Kanalga chiqarish | ✅ В канал | ✅ Publish
🔄 Boshqacha yoz | 🔄 Переписать | 🔄 Rewrite
Stop kirishdan past, TP esa yuqori bo'lishi kerak. | Стоп должен быть ниже входа, а TP выше. | The stop must be below the entry and the TP above it.
Ochiq pozitsiya yo'q. Misol: | Открытых позиций нет. Пример: | No open positions. Example:
Jurnal bo'sh. Pozitsiya yopilganda bu yerda ko'rinadi. | Журнал пуст. Здесь появятся закрытые позиции. | The journal is empty. Closed positions appear here.
Avval kapitalni kiriting: | Сначала укажите капитал: | Set your capital first:
Kunlik skaner yoqildi: birja ish kunlari 18:00, Toshkent vaqti. | Дневной сканер включён: торговые дни, 18:00 по Ташкенту. | Daily scanner on: trading days at 18:00 Tashkent time.
Kunlik skaner o'chirildi. Avval topilgan kirish rejalari bo'yicha xabarlar kelaveradi. | Дневной сканер выключен. Сигналы по уже найденным планам продолжат приходить. | Daily scanner off. Alerts for plans already found will keep coming.
Bitta bitimda 5% dan ortiq risk juda xavfli. 0.5 dan 2 gacha yozing. | Риск больше 5% на сделку слишком опасен. Укажите от 0.5 до 2. | More than 5% risk per trade is too dangerous. Use 0.5 to 2.
⚠️ Stop belgilanmagan pozitsiyalar: | ⚠️ Позиции без стопа: | ⚠️ Positions without a stop:
Bot egasi bu akkauntga ruxsat bermagan. | Владелец бота не дал доступ этому аккаунту. | The bot owner declined access for this account.
So'rov bot egasiga yuborilgan, javobini kuting. | Запрос уже отправлен владельцу бота, ждите ответа. | The request is already with the bot owner, wait for the answer.
Bu shaxsiy bot. Ruxsat uchun egasiga murojaat qiling. | Это личный бот. За доступом обратитесь к владельцу. | This is a private bot. Ask the owner for access.
Bot egasiga so'rov yubordim. U "Ruxsat berish" tugmasini bossa, shu yerga xabar keladi. | Я отправил запрос владельцу бота. Когда он нажмёт «Разрешить», сюда придёт сообщение. | I sent a request to the bot owner. When they press "Allow", you will get a message here.
🔐 <b>Botga kirish so'rovi</b> | 🔐 <b>Запрос доступа к боту</b> | 🔐 <b>Bot access request</b>
Ruxsat bersangiz, u ro'yxat va pozitsiyalaringizni ko'radi va o'zgartira oladi. Tanimasangiz, rad eting. | Если разрешите, он увидит и сможет менять ваши списки и позиции. Не знаете человека, отклоните. | If you allow it, they can see and change your lists and positions. If you do not know them, decline.
✅ Ruxsat berish | ✅ Разрешить | ✅ Allow
❌ Rad etish | ❌ Отклонить | ❌ Deny
✅ Ruxsat berildi. Boshlash: /start | ✅ Доступ открыт. Начать: /start | ✅ Access granted. Begin: /start
rad etildi, undan boshqa so'rov kelmaydi. Fikringiz o'zgarsa: /ruxsat | отклонён, новых запросов от него не будет. Если передумаете: /ruxsat | declined, no more requests from them. If you change your mind: /ruxsat
Bu shaxsiy bot. Ishga tushgan oynadagi (serverda: Deploy Logs) 6 xonali raqamni yuboring, masalan: /start 123456 | Это личный бот. Отправьте 6-значный код из окна запуска (на сервере: Deploy Logs), например: /start 123456 | This is a private bot. Send the 6-digit code from the start window (on a server: Deploy Logs), e.g. /start 123456
➕ Ro'yxatga | ➕ В список | ➕ Watch
📄 AI hisobot | 📄 Отчёт ИИ | 📄 AI report
ro'yxatga qo'shildi. /royxat | добавлен в список. /royxat | added to the list. /royxat
Ticker emas, o'tkazib yuborildi: | Не тикер, пропущено: | Not a ticker, skipped:
Qo'yildi: {} {} ga ko'tarilsa xabar beraman (hozir {}). | Готово: сообщу, когда {} поднимется до {} (сейчас {}). | Set: I will message you if {} rises to {} (now {}).
Qo'yildi: {} {} ga tushsa xabar beraman (hozir {}). | Готово: сообщу, когда {} опустится до {} (сейчас {}). | Set: I will message you if {} falls to {} (now {}).
{} darajaga yetdi. Hozir {}. | достиг уровня {}. Сейчас {}. | reached {}. Now {}.
(daraja {}). Bot sotmaydi, IBKR'da tekshiring. Yopgach: /yop {} narx | (уровень {}). Бот не продаёт, проверьте в IBKR. После закрытия: /yop {} цена | (level {}). The bot does not sell, check IBKR. After closing: /yop {} price
ochiq {} ta bor, shundan ko'pini yopib bo'lmaydi. | открыто {} шт., больше закрыть нельзя. | {} open, you cannot close more than that.
Bu dars qoidalari bo'yicha avtomatik hisob, moliyaviy maslahat emas. | Автоматический расчёт по правилам курса, не финансовый совет. | Automatic calculation by course rules, not financial advice.
SOTIB OLSA BO'LADI | МОЖНО ПОКУПАТЬ | CAN BUY
KUTING | ЖДИТЕ | WAIT
CHETLANG | ИЗБЕГАЙТЕ | AVOID
Sog'lik | Здоровье | Health
Rentabellik | Рентабельность | Profitability
O'sish | Рост | Growth
o'sish | рост | growth
Narx | Цена | Price
narx | цена | price
Xavf | Риск | Risk
xavf | риск | risk
Aqlli pul va moat | Умные деньги и ров | Smart money and moat
Aqlli pul | Умные деньги | Smart money
Texnik vaqt | Техника | Timing
⏱ Texnik | ⏱ Техника | ⏱ Technical
foyda/risk | прибыль/риск | reward/risk
Kirish vaqti keldi | Время входа | Time to enter
Kirish | Вход | Entry
kirish | вход | entry
Kirish {} · Stop | Вход {} · Стоп | Entry {} · Stop
f/r | п/р | r/r
🛑 Stop | 🛑 Стоп | 🛑 Stop
Texnik reja: yaqin qo'llab-quvvatlash darajasi topilmadi | Технический план: близкая поддержка не найдена | Technical plan: no nearby support found
Foyda/risk 1.5 dan past: kirish qulay emas | Прибыль/риск ниже 1.5: вход невыгоден | Reward/risk below 1.5: not a good entry
Aksiya sifat darvozasidan o'tmagan, reja faqat ma'lumot uchun | Акция не прошла проверку качества, план только для сведения | The stock failed the quality gates, the plan is for information only
Narx kirishdan yuqorida: qaytishini kuting | Цена выше входа: ждите отката | Price is above the entry: wait for a pullback
Kapitalizatsiya | Капитализация | Market cap
7 darvoza | 7 критериев | 7 gates
Adolatli qiymat | Справедливая стоимость | Fair value
Texnik reja | Технический план | Technical plan
Portfeldagi eng katta ulush: | Максимальная доля в портфеле: | Maximum portfolio weight:
GAAP foyda ({}) kutilgan foydadan ({}) ancha past: bir martalik xarajatlar bo'lishi mumkin. Forward P/E {}. Modellar GAAP bo'yicha, ya'ni juda ehtiyotkor chiqadi | Прибыль по GAAP ({}) намного ниже ожидаемой ({}): возможны разовые расходы. Forward P/E {}. Модели считают по GAAP, то есть очень осторожно | GAAP earnings ({}) are far below expected ({}): one-off costs are likely. Forward P/E {}. The models use GAAP, so they come out very conservative
Ball {} ma'lumot asosida hisoblandi | Балл рассчитан по {} данных | Score based on {} of the data
Keyingi hisobot: | Следующий отчёт: | Next report:
Umumiy ball: hisoblanmadi | Общий балл: не рассчитан | Total score: not calculated
Umumiy ball: | Общий балл: | Total score:
DCF: yomon {} / o'rta {} / yaxshi | DCF: плохой {} / средний {} / хороший | DCF: bear {} / base {} / bull
{} ta analitik | аналитиков: {} | {} analysts
Analitiklar maqsadi | Цель аналитиков | Analyst target
Manba: | Источник: | Source:
Tavsiya etilgan eng katta ulush: <b>{}</b> (dars qoidasi: 10% dan oshmasin) | Рекомендуемая максимальная доля: <b>{}</b> (правило курса: не больше 10%) | Suggested maximum weight: <b>{}</b> (course rule: no more than 10%)
Bozor narxi FCF yiliga {} o'sishini kutyapti (5 yil) | Рынок закладывает рост FCF на {} в год (5 лет) | The market price implies FCF growth of {} a year (5 years)
E'tibor bering | Обратите внимание | Please note
Tengdoshlar bilan</b> (mediana, o'rin, ball) | Сравнение с аналогами</b> (медиана, место, балл) | Versus peers</b> (median, rank, points)
DCF farazlari: FCF {}, o'sish {} ({}), WACC {}, abadiy o'sish 2.5% | Допущения DCF: FCF {}, рост {} ({}), WACC {}, бессрочный рост 2.5% | DCF assumptions: FCF {}, growth {} ({}), WACC {}, terminal growth 2.5%
O'z farazingiz bilan: | Со своими допущениями: | With your own assumptions:
Graham IV (o'sish bilan): {}, qiymatga qo'shilmagan | Graham IV (с ростом): {}, в оценку не включён | Graham IV (with growth): {}, not included in the value
Qo'llab-quvvatlash: | Поддержка: | Support:
Qarshilik: | Сопротивление: | Resistance:
Tengdoshlar: | Аналоги: | Peers:
moliya kompaniyasiga bu mezon mos emas | для финансовой компании критерий не подходит | does not apply to a financial company
moliya kompaniyasiga mos emas | не подходит для финансовой компании | does not apply to a financial company
Qiymat modellari, bir aksiyaga $ | Модели оценки, $ на акцию | Value models, $ per share
Qiymat | Стоимость | Value
Fundamental | Фундамент | Fundamentals
Analitiklar | Аналитики | Analysts
shart: ROIC > 10% va FCF/foyda > 0.8 | условие: ROIC > 10% и FCF/прибыль > 0.8 | condition: ROIC > 10% and FCF/earnings > 0.8
shart: ROIC &gt; 10% va FCF/foyda &gt; 0.8 | условие: ROIC &gt; 10% и FCF/прибыль &gt; 0.8 | condition: ROIC &gt; 10% and FCF/earnings &gt; 0.8
shart: tushum va EPS o'sib, marja qisqarmasin | условие: выручка и EPS растут, маржа не сжимается | condition: revenue and EPS grow, margin does not shrink
modellar qiymatni nol deb chiqardi (qarz katta) | модели дали нулевую стоимость (большой долг) | the models give zero value (heavy debt)
{}/{} model arzon deydi | дёшево по {} из {} моделей | cheap by {} of {} models
Aksiya soni (yiliga) | Число акций (в год) | Share count (per year)
Buxgalteriya bayroqlari | Бухгалтерские флаги | Accounting flags
{} ta mezon qizil. Dars qoidasi: bir nechtasidan o'tmasa, chetlab o'ting | красных показателей: {}. Правило курса: если не пройдено несколько, избегайте | {} red checks. Course rule: if several fail, stay away
1 ta mezon qizil | 1 показатель красный | 1 red check
qizil mezon yo'q | красных показателей нет | no red checks
ma'lumot yetarli emas, hisobotni qo'lda tekshiring | данных мало, проверьте отчёт вручную | not enough data, check the report by hand
Yalpi marja | Валовая маржа | Gross margin
yalpi marja | валовая маржа | gross margin
Operatsion marja | Операционная маржа | Operating margin
Sof marja | Чистая маржа | Net margin
qarz orqali shishirilgan bo'lishi mumkin (DuPont) | может быть раздут долгом (DuPont) | may be inflated by debt (DuPont)
moliya kompaniyasi: ROE bo'yicha baholandi | финансовая компания: оценка по ROE | financial company: judged by ROE
oxirgi 12 oy zarar bilan yopilgan | последние 12 месяцев убыточны | the last 12 months closed at a loss
ROIC yoki FCF ma'lumoti yo'q | нет данных ROIC или FCF | no ROIC or FCF data
Tushum o'sishi (CAGR, {} yil) | Рост выручки (CAGR, лет: {}) | Revenue growth (CAGR, {} years)
Tushum o'sishi | Рост выручки | Revenue growth
EPS o'sishi | Рост EPS | EPS growth
FCF o'sishi | Рост FCF | FCF growth
Kitob qiymati/aksiya o'sishi | Рост балансовой стоимости на акцию | Book value per share growth
EPS sur'ati | Темп EPS | EPS pace
kamida 3 yillik tarix kerak | нужна история минимум за 3 года | needs at least 3 years of history
FCF daromadliligi | Доходность FCF | FCF yield
modellarni hisoblab bo'lmadi | модели рассчитать не удалось | the models could not be calculated
xavfsizlik chegarasi {}, kerak: 25%+ | запас прочности {}, нужно 25%+ | margin of safety {}, needed: 25%+
narx qiymatdan {} yuqori | цена выше стоимости на {} | price is {} above value
Foyda o'zgaruvchanligi | Волатильность прибыли | Earnings volatility
o'rtacha foyda manfiy | средняя прибыль отрицательна | average earnings are negative
bashorat qilib bo'lmaydi | непредсказуемо | unpredictable
Sharpe-simon sifat | Качество (аналог Шарпа) | Sharpe-like quality
Yirik mijoz ulushi | Доля крупного клиента | Largest customer share
10-K dan qo'lda | вручную из 10-K | by hand from the 10-K
bitta mijoz 40% dan oshsa, juda xavfli | больше 40% у одного клиента очень опасно | above 40% from one customer is very risky
Institutsional ulush | Доля институционалов | Institutional ownership
Yirik fondlar o'zgarishi | Изменение у крупных фондов | Change at large funds
Insayderlar sof xaridi (6 oy) | Чистые покупки инсайдеров (6 мес.) | Net insider buying (6 months)
Short ulushi | Доля шорта | Short interest
Moat izlari (raqamlarda) | Признаки рва (в цифрах) | Moat signs (in the numbers)
barqaror op. marja | стабильная опер. маржа | steady op. margin
moat raqamlardan taxmin qilingan, sababini o'zingiz tekshiring | ров оценён по цифрам, причину проверьте сами | moat is inferred from numbers, check the reason yourself
narx tarixi yetarli emas | истории цен недостаточно | not enough price history
Hajm (5 kun / 50 kun) | Объём (5 дней / 50 дней) | Volume (5 days / 50 days)
200 kunlik trend uchun tarix qisqa | история коротка для 200-дневного тренда | history too short for a 200-day trend
kapitalizatsiya $500 mln dan kichik | капитализация меньше $500 млн | market cap below $500M
tushum yo'q | нет выручки | no revenue
kunlik hajm 100 ming aksiyadan kam | дневной объём меньше 100 тыс. акций | daily volume below 100K shares
3 yillik moliyaviy tarix yo'q | нет финансовой истории за 3 года | no 3-year financial history
D/E (qarz/kapital) | D/E (долг/капитал) | D/E (debt/equity)
Foiz qoplash (ICR) | Покрытие процентов (ICR) | Interest coverage (ICR)
Erkin pul oqimi (FCF) | Свободный денежный поток (FCF) | Free cash flow (FCF)
{} yil ketma-ket ijobiy | лет подряд в плюсе: {} | positive {} years in a row
Naqd pul trendi | Тренд денежных средств | Cash trend
({} yil) | (лет: {}) | ({} years)
bu soha uchun yaratilmagan | не предназначен для этой отрасли | not designed for this industry
FCF / Sof foyda | FCF / Чистая прибыль | FCF / Net income
zarar yillari bor, CAGR hisoblanmaydi | есть убыточные годы, CAGR не считается | some loss years, CAGR not calculated
hisoblanmadi | не рассчитано | not calculated
Op. marja trendi | Тренд опер. маржи | Op. margin trend
Op. marja | Опер. маржа | Op. margin
yiliga {} p.p. | {} п.п. в год | {} pp a year
SGR (o'z kuchi bilan o'sish) | SGR (рост за свой счёт) | SGR (self-funded growth)
Tengdoshlar reytingi | Рейтинг среди аналогов | Peer ranking
{}/{} ball | баллы: {}/{} | {}/{} points
ma'lumot yo'q | нет данных | no data
ma'lumot yetarli emas | недостаточно данных | not enough data
ma'lumot to'liq emas | данные неполные | data incomplete
xavf bali {}/100 (yuqori = xavfsizroq) | балл риска {}/100 (выше = безопаснее) | risk score {}/100 (higher = safer)
top fondlar, 13F: 45 kungacha kechikadi | топ-фонды, 13F: задержка до 45 дней | top funds, 13F: up to 45 days late
tarix qisqa | короткая история | short history
haddan ortiq sotib olingan | перекуплено | overbought
haddan ortiq sotilgan | перепродано | oversold
signaldan yuqori | выше сигнальной | above signal
signaldan past | ниже сигнальной | below signal
Ichimoku buluti | Облако Ишимоку | Ichimoku cloud
tushuvchi trend | нисходящий тренд | downtrend
ko'tariluvchi trend | восходящий тренд | uptrend
signal aralash | смешанный сигнал | mixed signal
dastlabki filtrdan o'tmadi: | не пройден первичный фильтр: | failed the first filter:
 darvozasidan o'tmadi | : критерий не пройден | : gate not passed
kapital manfiy | капитал отрицательный | negative equity
REIT uchun mos emas | не подходит для REIT | does not apply to REITs
qarz yo'q | нет долга | no debt
sof foyda manfiy | чистая прибыль отрицательна | net income is negative
tushumdan sekinroq | медленнее выручки | slower than revenue
tezlashmoqda | ускоряется | accelerating
sekinlashmoqda | замедляется | slowing
qo'llab bo'lmaydi | неприменимо | does not apply
barqaror | стабильно | stable
buyback | обратный выкуп | buyback
suyultirish | размытие | dilution
narx yuqorida | цена выше | price above
narx pastda | цена ниже | price below
narxdan yuqori | выше цены | above price
narxdan past | ниже цены | below price
yuqorida | выше | above
ichida | внутри | inside
pastda | ниже | below
7 ta darvozaning hammasi yashil | все 7 критериев зелёные | all 7 gates are green
hali yashil emas: | пока не зелёные: | not green yet:
qarz yiliga | долг в год | debt per year
qiymat yaratmoqda | создаёт стоимость | creating value
zarar | убыток | loss
{} ta | {} шт. | {}
halol: dastlab mos | халяль: предварительно подходит | halal: passes pre-screen
halol: tekshirish kerak | халяль: нужно проверить | halal: needs checking
halol: mos emas | халяль: не подходит | halal: does not pass
fond yoki boshqa qog'oz: faqat texnik signal | фонд или другая бумага: только технический сигнал | fund or other security: technical signal only
{}/7 darvoza yashil | {}/7 критериев зелёные | {}/7 gates green
Kunlik skaner, | Дневной сканер, | Daily scan,
{} ta tekshirildi: kirishga yaqin va kuchli {}, yaqin lekin kuchsiz {}, kuting {}, chetlang {}. | Проверено {}: сильные рядом со входом {}, слабые рядом {}, ждать {}, избегать {}. | {} checked: strong and near entry {}, near but weak {}, wait {}, avoid {}.
Narx kirish darajasiga tushsa, birja vaqtida alohida xabar beraman. Batafsil: ticker yozing. | Когда цена опустится до входа, сообщу отдельно в часы торгов. Подробнее: напишите тикер. | When the price drops to the entry I will message you in market hours. For details, type the ticker.
Nechta olish: | Сколько купить: | How many to buy:
modellar bo'yicha qimmat | дорого по моделям | expensive by the models
hisobot {} kundan keyin | отчёт через {} дн. | report in {} days
hozir | сейчас | now
<b>Yana:</b> | <b>Ещё:</b> | <b>More:</b>
Yana kuchli va yaqin: | Ещё сильные и близкие: | More strong and near:
Yaqin, lekin {} tadan kam yashil: | Близко, но зелёных меньше {}: | Near, but fewer than {} green:
Bugun chetlanganlarga o'tdi: | Сегодня перешли в «избегать»: | Moved to avoid today:
Ma'lumot yo'q yoki savdosi to'xtagan: | Нет данных или торги остановлены: | No data or trading halted:
{} narxi, $ | Цена {}, $ | {} price, $
Moliyaviy natijalar, mlrd $ | Финансовые результаты, млрд $ | Financial results, $B
Moliyaviy natijalar, mln $ | Финансовые результаты, млн $ | Financial results, $M
Tushum | Выручка | Revenue
Sof foyda | Чистая прибыль | Net income
 trln | трлн | T
 mlrd | млрд | B
 mln | млн | M
 ming | тыс. | K
"{}" ticker emas. Masalan: TEVA, AAPL, BRK-B | «{}» не тикер. Например: TEVA, AAPL, BRK-B | "{}" is not a ticker. For example: TEVA, AAPL, BRK-B
Yahoo'da 12 oylik FCF (${}) choraklar yig'indisiga mos emas, yig'indi olindi (${}) | FCF за 12 месяцев в Yahoo (${}) не совпадает с суммой кварталов, взята сумма (${}) | Yahoo's 12-month FCF (${}) does not match the sum of quarters; the sum is used (${})
Yahoo Finance'dan ma'lumot kelmadi. Tickerni tekshiring yoki bir ozdan keyin urinib ko'ring | Yahoo Finance не дал данных. Проверьте тикер или попробуйте позже | No data from Yahoo Finance. Check the ticker or try again later
aksiya emas ({}). Bu tahlil faqat kompaniya aksiyalari uchun | не акция ({}). Анализ только для акций компаний | is not a stock ({}). This analysis is for company shares only
narx {} da. Hozircha faqat AQSH birjasidagi (USD) aksiyalar | цена в {}. Пока только акции бирж США (USD) | priced in {}. US-listed (USD) stocks only for now
Hisobot {} da, bugungi kurs bilan dollarga o'girildi | Отчётность в {}, пересчитана в доллары по сегодняшнему курсу | Reports in {}, converted to dollars at today's rate
Yahoo kompaniya sohasini bermadi, sohaga bog'liq mezonlar taxminiy | Yahoo не указал отрасль, отраслевые критерии приблизительны | Yahoo gave no industry, industry-based checks are approximate
Yahoo hozir soha, analitik, insayder va tengdoshlar ma'lumotini bermadi: tahlil to'liq emas, keyinroq qaytaring. REIT bo'lsa, sog'lik mezonlari mos kelmaydi | Yahoo сейчас не дал отрасль, аналитиков, инсайдеров и аналоги: анализ неполный, повторите позже. Для REIT критерии здоровья не подходят | Yahoo gave no industry, analyst, insider or peer data just now: the analysis is incomplete, retry later. If this is a REIT, the health checks do not apply
Yahoo hozir kompaniya sohasini bermadi (bank yoki REIT bo'lishi mumkin), bir ozdan keyin urinib ko'ring | Yahoo сейчас не указал отрасль (возможно, банк или REIT), попробуйте позже | Yahoo gave no industry just now (it may be a bank or REIT), try again later
hisobot {} da, valyuta kursi olinmadi | отчётность в {}, курс валюты не получен | reports in {}, no exchange rate available
Yahoo'da hisoboti yo'q (obligatsiya yoki imtiyozli qog'oz bo'lishi mumkin) | в Yahoo нет отчётности (возможно, облигация или привилегированная бумага) | no financials on Yahoo (it may be a bond or preferred share)
Narx tarixi olinmadi, texnik tahlil yo'q | История цен не получена, технического анализа нет | No price history, so no technical analysis
siz bergan o'sish | ваш рост | your growth rate
ma'lumot yo'q, 3% olindi | нет данных, взято 3% | no data, 3% assumed
tarixiy tushum {}% va analitik EPS prognozi | исторический рост выручки {}% и прогноз EPS аналитиков | historical revenue {}% and analyst EPS forecast
tarixiy tushum | исторический рост выручки | historical revenue
analitik EPS prognozi | прогноз EPS аналитиков | analyst EPS forecast
Debitorlik qarzi ({}) tushumdan ({}) tez o'sgan | Дебиторка ({}) росла быстрее выручки ({}) | Receivables ({}) grew faster than revenue ({})
Inventar ({}) tannarxdan ({}) tez o'sgan | Запасы ({}) росли быстрее себестоимости ({}) | Inventory ({}) grew faster than cost of sales ({})
Operatsion pul oqimi sof foydadan sezilarli past | Операционный поток заметно ниже чистой прибыли | Operating cash flow is well below net income
"Bir martalik" xarajatlar {} yil takrorlangan | «Разовые» расходы повторялись лет: {} | "One-off" costs repeated for {} years
 va {} | и {} | and {}
Yangilik manbalari javob bermadi, birozdan keyin urinib ko'ring | Источники новостей не ответили, попробуйте позже | The news sources did not answer, try again later
AI manbali post yoza olmadi, /post bilan qayta urinib ko'ring | ИИ не смог написать пост с источниками, повторите /post | The AI could not write a sourced post, try /post again
Kun xabarnomasi, | Сводка дня, | Daily digest,
Oltin | Золото | Gold
Neft (WTI) | Нефть (WTI) | Oil (WTI)
Bugun chiqadi (Toshkent vaqti) | Выйдет сегодня (время Ташкента) | Due today (Tashkent time)
AQSH birjasi bugun yopiq. | Биржа США сегодня закрыта. | US markets are closed today.
Muhim iqtisodiy ma'lumot yo'q. | Важных данных нет. | No major economic data.
Taqvim hozir olinmadi, /yangiliklar bilan qayta so'rang. | Календарь сейчас недоступен, повторите /yangiliklar. | The calendar is unavailable right now, try /yangiliklar again.
Yaqin kunlarda | В ближайшие дни | Coming days
Keyingi Fed qarori: {}, kechasi | Следующее решение ФРС: {}, ночью | Next Fed decision: {}, at night
Kompaniya hisobotlari (bugun va ertaga) | Отчёты компаний (сегодня и завтра) | Company earnings (today and tomorrow)
Kompaniya hisobotlari taqvimi hozir olinmadi. | Календарь отчётов компаний сейчас недоступен. | The earnings calendar is unavailable right now.
va yana {} ta | и ещё {} | and {} more
Asosiy yangiliklar | Главные новости | Top news
Fed foiz stavkasi qarori | Решение ФРС по ставке | Fed rate decision
Fed yig'ilishi bayonnomasi | Протокол заседания ФРС | Fed meeting minutes
Inflyatsiya (CPI), yillik | Инфляция (CPI), год | Inflation (CPI), yearly
Inflyatsiya (CPI), oylik | Инфляция (CPI), месяц | Inflation (CPI), monthly
Asosiy inflyatsiya (Core CPI), yillik | Базовая инфляция (Core CPI), год | Core inflation (Core CPI), yearly
Asosiy inflyatsiya (Core CPI), oylik | Базовая инфляция (Core CPI), месяц | Core inflation (Core CPI), monthly
PCE narx indeksi, yillik | Индекс цен PCE, год | PCE price index, yearly
Asosiy PCE, yillik | Базовый PCE, год | Core PCE, yearly
Ishlab chiqaruvchi narxlari (PPI), yillik | Цены производителей (PPI), год | Producer prices (PPI), yearly
Yangi ish o'rinlari (NFP) | Новые рабочие места (NFP) | New jobs (NFP)
Ishsizlik darajasi | Уровень безработицы | Unemployment rate
Ishsizlik nafaqasiga yangi arizalar | Новые заявки на пособие по безработице | Initial jobless claims
YaIM o'sishi (yillik sur'at) | Рост ВВП (годовой темп) | GDP growth (annual rate)
Chakana savdo, oylik | Розничные продажи, месяц | Retail sales, monthly
ISM sanoat indeksi | Индекс ISM, промышленность | ISM manufacturing index
ISM xizmatlar indeksi | Индекс ISM, услуги | ISM services index
Bo'sh ish o'rinlari (JOLTS) | Открытые вакансии (JOLTS) | Job openings (JOLTS)
Iste'molchi kayfiyati (Michigan) | Настроения потребителей (Мичиган) | Consumer sentiment (Michigan)
oldingi | ранее | previous
kutilgan | прогноз | expected
Yangi iqtisodiy ma'lumot chiqdi (AQSH) | Вышли новые данные (США) | New economic data (US)
Manba: Yahoo Finance taqvimi | Источник: календарь Yahoo Finance | Source: Yahoo Finance calendar
Fed yangi hujjat e'lon qildi | ФРС опубликовала новый документ | The Fed published a new document
Fed sayti | Сайт ФРС | Fed website
Nega muhim: | Почему это важно: | Why it matters:
Bu ma'lumot, moliyaviy maslahat emas. | Это информация, не финансовый совет. | Information only, not financial advice.
Gemini so'rovni qabul qilmadi ({}): | Gemini отклонил запрос ({}): | Gemini rejected the request ({}):
AI javobi to'liq kelmadi, qayta urinib ko'ring | Ответ ИИ пришёл не полностью, попробуйте ещё раз | The AI answer was incomplete, try again
AI yoqilmagan. Railway'da Variables bo'limiga GEMINI_API_KEY nomi bilan Gemini kalitini qo'shing | ИИ не включён. Добавьте ключ Gemini в Railway, раздел Variables, под именем GEMINI_API_KEY | AI is off. Add your Gemini key in Railway under Variables as GEMINI_API_KEY
Gemini limiti tugadi. Daqiqalik limit bo'lsa, 1-2 daqiqadan keyin ishlaydi, kunlik limit bo'lsa, ertaga. Limitingiz: | Лимит Gemini исчерпан. Минутный снимется через 1-2 минуты, дневной завтра. Ваш лимит: | The Gemini limit is used up. A per-minute limit clears in 1-2 minutes, a daily one tomorrow. Your limit:
Gemini serveri hozir band, bir necha daqiqadan keyin urinib ko'ring | Сервер Gemini занят, попробуйте через несколько минут | The Gemini server is busy, try again in a few minutes
Gemini'ga ulanib bo'lmadi yoki javob juda kechikdi, birozdan keyin urinib ko'ring | Нет связи с Gemini или ответ слишком долгий, попробуйте позже | Could not reach Gemini or it took too long, try again later
Gemini bu savolga javob bermadi, boshqacharoq so'rab ko'ring | Gemini не ответил на этот вопрос, спросите иначе | Gemini did not answer this question, try rephrasing it
Gemini kaliti noto'g'ri. aistudio.google.com/apikey sahifasidan kalitni qayta nusxalab, Railway'da GEMINI_API_KEY ga qo'ying | Ключ Gemini неверный. Скопируйте его заново на aistudio.google.com/apikey и вставьте в GEMINI_API_KEY в Railway | The Gemini key is wrong. Copy it again from aistudio.google.com/apikey into GEMINI_API_KEY in Railway
## Manbalar | ## Источники | ## Sources
Google qidiruvlari: | Поиск Google: | Google searches:
(Javob uzunlik chegarasida to'xtadi, oxiri to'liq emas.) | (Ответ оборвался на пределе длины, конец неполный.) | (The answer hit the length limit, the end is missing.)
(Internet qidiruvisiz javob, yangi raqamlarni tekshiring.) | (Ответ без поиска в интернете, свежие цифры проверьте.) | (Answered without web search, check recent figures.)
moliyaviy hisobotlari (bot raqamlari shundan) | финансовая отчётность (источник цифр бота) | financials (source of the bot's figures)
Aksiya bu biznes | Акция это бизнес | A stock is a business
Siz ekrandagi raqamni emas, kompaniya ulushini olasiz. Qisqa muddatda narxni his-tuyg'u, uzoq muddatda foyda belgilaydi. | Вы покупаете не цифру на экране, а долю в компании. В коротком сроке цену ведут эмоции, в долгом прибыль. | You buy a share of a company, not a number on a screen. Emotion drives the price short term, earnings long term.
Bitta metrikaga ishonmang | Не верьте одному показателю | Never trust a single metric
Past P/E arzon degani emas: foyda tushayotgan yoki qarz ko'payayotgan bo'lishi mumkin. Kamida 5-6 metrikani birga ko'ring. | Низкий P/E не значит дёшево: прибыль может падать, а долг расти. Смотрите минимум 5-6 показателей вместе. | A low P/E does not mean cheap: earnings may be falling or debt rising. Look at 5-6 metrics together.
Avval sog'lik | Сначала здоровье | Health first
D/E 2 dan past, Current Ratio 1 dan yuqori, foiz qoplash 3x dan yuqori, FCF 3 yil ijobiy. Bir nechtasidan o'tmasa, chetlab o'ting. | D/E ниже 2, Current Ratio выше 1, покрытие процентов выше 3x, FCF в плюсе 3 года. Не прошла несколько, избегайте. | D/E below 2, Current Ratio above 1, interest coverage above 3x, FCF positive for 3 years. If several fail, stay away.
Foyda fikr, naqd pul fakt | Прибыль это мнение, деньги это факт | Profit is an opinion, cash is a fact
FCF = operatsion pul oqimi - CapEx. Uni doim sof foyda bilan solishtiring: nisbat 0.8 dan yuqori bo'lsa sog'lom, 0.5 dan past bo'lsa qizil bayroq. | FCF = операционный поток - CapEx. Всегда сравнивайте с чистой прибылью: выше 0.8 здорово, ниже 0.5 красный флаг. | FCF = operating cash flow - CapEx. Always compare it with net income: above 0.8 is healthy, below 0.5 is a red flag.
ROIC nima deydi | О чём говорит ROIC | What ROIC tells you
Har bir investitsiya qilingan dollardan necha sent qaytadi. 15% dan yuqori a'lo, WACC dan past bo'lsa qiymat yo'qolmoqda. | Сколько центов возвращает каждый вложенный доллар. Выше 15% отлично, ниже WACC стоимость теряется. | How many cents each invested dollar returns. Above 15% is excellent; below WACC, value is being lost.
ROE tuzog'i | Ловушка ROE | The ROE trap
Qarz kapitalni kamaytirib ROE ni shishiradi. DuPont: sof marja x aktiv aylanmasi x kapital ko'paytuvchi. Uchinchisi katta bo'lsa, ehtiyot bo'ling. | Долг уменьшает капитал и раздувает ROE. DuPont: чистая маржа x оборот активов x мультипликатор капитала. Если третий велик, осторожно. | Debt shrinks equity and inflates ROE. DuPont: net margin x asset turnover x equity multiplier. If the third is large, be careful.
Trend suratdan muhim | Тренд важнее снимка | The trend beats the snapshot
14% ga o'sib kelayotgan marja 18% ga tushib kelayotgan marjadan yaxshiroq. 3-5 yilga qarang. | Маржа, выросшая до 14%, лучше маржи, упавшей до 18%. Смотрите на 3-5 лет. | A margin rising to 14% beats one falling to 18%. Look at 3-5 years.
Buyback tuzog'i | Ловушка обратного выкупа | The buyback trap
EPS 17% o'sib, tushum 2% o'sgan bo'lsa, o'sish aksiya soni kamayganidan. EPS ni doim tushum bilan tekshiring. | Если EPS вырос на 17%, а выручка на 2%, рост от сокращения числа акций. Всегда сверяйте EPS с выручкой. | If EPS grew 17% but revenue 2%, the growth came from fewer shares. Always check EPS against revenue.
Boylik mashinasi | Машина богатства | The wealth machine
Tushum 10%+ o'sadi, marja kengayadi, FCF o'sadi, ROIC 15% dan yuqori. To'rttasi birga kamdan-kam uchraydi. | Выручка растёт на 10%+, маржа расширяется, FCF растёт, ROIC выше 15%. Все четыре вместе редкость. | Revenue grows 10%+, margins widen, FCF grows, ROIC is above 15%. All four together are rare.
Xavfsizlik chegarasi | Запас прочности | Margin of safety
(Qiymat - narx) / qiymat. Kamida 25-30% chegirma kuting: hisobingiz ham, bozor ham xato qilishi mumkin. | (Стоимость - цена) / стоимость. Ждите скидку минимум 25-30%: ошибиться могут и ваш расчёт, и рынок. | (Value - price) / value. Wait for a 25-30% discount: both your estimate and the market can be wrong.
Modellar kelishsin | Модели должны сходиться | Let the models agree
DCF, Graham, Lynch va RIM bir tomonni ko'rsatsa ishonch yuqori. Kelishmasa, ehtiyot bo'ling. | Если DCF, Graham, Lynch и RIM указывают в одну сторону, уверенность выше. Если нет, осторожно. | When DCF, Graham, Lynch and RIM point the same way, confidence is higher. If not, be careful.
P/E ni yillik EPS o'sishiga bo'ling. 1 dan past arzon, 2 dan yuqori qimmat. Prognoz noto'g'ri bo'lsa, PEG ham noto'g'ri. | Разделите P/E на годовой рост EPS. Ниже 1 дёшево, выше 2 дорого. Если прогноз неверен, неверен и PEG. | Divide P/E by yearly EPS growth. Below 1 is cheap, above 2 expensive. If the forecast is wrong, so is PEG.
Faqat o'z sohasi bilan | Только со своей отраслью | Only within its industry
Bankning P/E si 10, dasturiy ta'minotniki 30 bo'lishi tabiiy. Aksiyani o'z sohasi medianasi bilan solishtiring. | P/E банка 10, а софта 30, это нормально. Сравнивайте акцию с медианой её отрасли. | A bank at P/E 10 and software at 30 is normal. Compare a stock with its industry median.
10% qoidasi | Правило 10% | The 10% rule
Bitta aksiya portfelning 10% dan oshmasin. Xavf qancha yuqori bo'lsa, ulush shuncha kichik. | Одна акция не больше 10% портфеля. Чем выше риск, тем меньше доля. | No single stock above 10% of the portfolio. The higher the risk, the smaller the weight.
Qizil bayroqlar | Красные флаги | Red flags
Debitorlik tushumdan tez o'ssa, inventar tannarxdan tez o'ssa yoki "bir martalik" xarajat har yili takrorlansa, hisobotni chuqur o'qing. | Если дебиторка растёт быстрее выручки, запасы быстрее себестоимости или «разовые» расходы повторяются каждый год, читайте отчёт внимательно. | If receivables outgrow revenue, inventory outgrows cost of sales, or "one-off" costs repeat every year, read the report closely.
Nima va qachon | Что и когда | What and when
Fundamental tahlil nimani olishni, texnik tahlil qachon olishni aytadi. Avval sifat, keyin vaqt. | Фундаментальный анализ говорит, что покупать, технический когда. Сначала качество, потом время. | Fundamentals say what to buy, technicals say when. Quality first, then timing.
Yo'q deyish ham strategiya | Сказать «нет» тоже стратегия | Saying no is a strategy too
Ko'p qizil belgi bo'lsa, o'tkazib yuborish eng yaxshi qaror. Bitta darvoza yopiq bo'lsa, kuting. | Если красных знаков много, лучше пропустить. Если не пройден один критерий, ждите. | With many red marks, passing is the best decision. If one gate is closed, wait.
Sabr | Терпение | Patience
10% yillik bilan $10 000 30 yilda $174 000 bo'ladi. Compounding faqat vaqt bilan ishlaydi. | При 10% годовых $10 000 за 30 лет станут $174 000. Сложный процент работает только со временем. | At 10% a year, $10,000 becomes $174,000 in 30 years. Compounding only works with time.
yo'q | нет | n/a
"""
HOLE = re.compile(r"\{(\d?)\}")


@lru_cache(maxsize=None)
def rules(lang: str) -> list[tuple[str, re.Pattern, str]]:
    """(tez tekshirish uchun bo'lak, andoza, tarjima), uzuni oldin."""
    out, col = [], {"ru": 1, "en": 2}[lang]
    for line in MATN.strip("\n").split("\n"):
        cells = line.split(" | ")
        uz, to = cells[0], cells[col]
        parts = [re.escape(p) for p in uz.split("{}")]
        left, right = re.match(r"\w", uz), re.search(r"\w$", uz)
        pat = "([^\n]*?)".join(parts)
        if uz[0].islower():         # gap boshida katta harf bilan kelishi mumkin
            pat = f"(?i:{re.escape(uz[0])})" + pat[len(re.escape(uz[0])):]
        pat = ("(?<![\\w'])" if left else "") + pat + ("(?![\\w'])" if right else "")
        if uz.startswith("{}") and uz != "{}":
            pat = r"([^\s<>(]*?)" + pat[len("([^\n]*?)"):]
        out.append((len(uz.replace("{}", "")), max(uz.split("{}"), key=len)[1:], re.compile(pat), to if to.startswith((":", ",")) or uz[0] != " " or lang == "en" and len(to) == 1 else " " + to))
    return [r[1:] for r in sorted(out, key=lambda r: -r[0])]


def tr(text: str, lang: str | None = None) -> str:
    """O'zbekcha matnni kerakli tilga o'giradi. Topilmagan bo'lagi o'zgarmaydi."""
    lang = lang or LANG.get()
    if lang == "uz" or not text:
        return text
    done: list[str] = []
    text = re.sub("[‘’]|&#x27;", "'", text).replace("&quot;", '"')

    def swap(m: re.Match, to: str) -> str:
        n = iter(range(99))
        s = HOLE.sub(lambda h: m[int(h[1]) + 1 if h[1] else next(n) + 1], to)
        if m[0][:1].isupper() and s[:1].islower():
            s = s[0].upper() + s[1:]
        # o'zgaruvchi qismlari ham o'giriladi, tayyor tarjima esa qayta tegilmaydi
        out, last = [], 0
        vals = [g for g in m.groups() if g]
        for g in vals:
            i = s.find(g, last)
            if i >= 0:
                out += [keep(s[last:i]), g]
                last = i + len(g)
        return "".join(out) + keep(s[last:])

    def keep(s: str) -> str:
        if not s:
            return ""
        done.append(s)
        return f"\x00{len(done) - 1}\x01"

    for piece, pat, to in rules(lang):
        if piece in text:
            text = pat.sub(lambda m, to=to: swap(m, to), text)
    return re.sub("\x00(\\d+)\x01", lambda m: done[int(m[1])], text)
