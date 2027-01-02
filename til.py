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

# START bosishdan oldin ko'rinadigan matn, Telegram chegarasi 512 belgi. O'zgartirsangiz, bot qayta ishga tushganda o'zi qo'yadi
ABOUT = {
    "uz": """Men TrendIQ, aksiya tahlilida yordamchingizman:
✅ aksiyani 7 mezon bo'yicha tekshiraman
✅ kirish, stop va TP narxlarini hisoblayman
✅ halollikka dastlabki tekshiruv qilaman (AAOIFI)
✅ siz aytgan narxga yetganda xabar beraman
✅ yangiliklar va hisobot kunlarini ko'rsataman
✅ demo hisobda pulsiz mashq qildiraman
✅ 9 ta darsda asoslarni o'rgataman

«Start»ni bosing: birinchi aksiyangizni birga tekshiramiz.

Foyda va'da qilmayman, qaror doim sizniki.""",
    "ru": """Я TrendIQ, ваш помощник в анализе акций:
✅ проверяю акцию по 7 критериям
✅ считаю цены входа, стопа и TP
✅ провожу первичную проверку на халяль (AAOIFI)
✅ сообщаю, когда цена дошла до вашего уровня
✅ показываю новости и даты отчётов
✅ даю потренироваться на демо-счёте без денег
✅ учу основам в 9 уроках

Нажмите «Старт»: вместе проверим вашу первую акцию.

Прибыль не обещаю, решение всегда за вами.""",
    "en": """I'm TrendIQ, your stock analysis assistant:
✅ I check a stock against 7 criteria
✅ I work out entry, stop and TP prices
✅ I run a preliminary halal screen (AAOIFI)
✅ I tell you when a price reaches your level
✅ I show news and earnings dates
✅ I let you practise on a demo account, no money needed
✅ I teach the basics in 9 lessons

Press Start and we'll check your first stock together.

I promise no profit, and the decision is always yours.""",
}

MATN = r"""
Demo savdo | Демо-торговля | Demo trading
{} so'm | {} сум | {} UZS
Haftalik reja | План недели | Weekly plan
Jurnal | Журнал | Journal
Pozitsiyalar | Позиции | Positions
Signallar | Сигналы | Signals
Skaner | Сканер | Scanner
Taqvim | Календарь | Calendar
Yangiliklar | Новости | News
Zakot | Закят | Zakat
Maqsad: oyiga qancha qo'yish kerak | Цель: сколько откладывать в месяц | Goal: how much to save a month
Diversifikatsiya: sohalar bo'yicha ulushlar | Диверсификация: доли по секторам | Diversification: shares by sector
Kanalda so'rovnoma va viktorina | Опрос и викторина в канале | Channel poll and quiz
Zaxira nusxa olish va tiklash | Резервная копия и восстановление | Backup and restore
/soha: portfel qaysi sohalarga yig'ilgani | /soha: в каких секторах сосредоточен портфель | /soha: which sectors the portfolio is concentrated in
/sorov: kanalda haftalik so'rovnoma va viktorina | /sorov: еженедельный опрос и викторина в канале | /sorov: weekly poll and quiz in the channel
/maqsad 50000 10: 10 yilda $50 000 uchun oyiga qancha kerak | /maqsad 50000 10: сколько откладывать в месяц ради $50 000 за 10 лет | /maqsad 50000 10: monthly saving needed for $50 000 in 10 years
/mehmonlar: botga kim qancha kirgani | /mehmonlar: кто и как часто пользуется ботом | /mehmonlar: how many people use the bot
/zaxira: ma'lumotlaringiz nusxasi, tiklash uchun o'sha faylni botga yuboring | /zaxira: копия ваших данных, для восстановления отправьте этот файл боту | /zaxira: a copy of your data; to restore, send that file to the bot
🎯 Maqsad | 🎯 Цель | 🎯 Goal
🧩 Diversifikatsiya | 🧩 Диверсификация | 🧩 Diversification
📈 Mehmonlar | 📈 Гости | 📈 Guests
💾 Zaxira nusxa | 💾 Резервная копия | 💾 Backup
🗳 So'rovnoma va viktorina | 🗳 Опрос и викторина | 🗳 Poll and quiz
🗳 Har yakshanba 17:00 da so'rovnoma yoki viktorina chiqadi. | 🗳 Каждое воскресенье в 17:00 выходит опрос или викторина. | 🗳 A poll or quiz goes out every Sunday at 17:00.
💾 <b>Haftalik zaxira nusxa</b> | 💾 <b>Еженедельная резервная копия</b> | 💾 <b>Weekly backup</b>
💾 <b>Zaxira nusxa</b> | 💾 <b>Резервная копия</b> | 💾 <b>Backup</b>
💾 <b>Tiklashdan oldingi holat</b> | 💾 <b>Состояние до восстановления</b> | 💾 <b>State before the restore</b>
Ro'yxatlar: {} va {} ta aksiya | Списки: {} и {} акций | Lists: {} and {} stocks
Pozitsiyalar: {} · Jurnal: | Позиции: {} · Журнал: | Positions: {} · Journal:
Ogohlantirishlar: {} · Kanal signallari: | Оповещения: {} · Сигналы канала: | Alerts: {} · Channel signals:
Kripto xaridlar: | Покупки крипты: | Crypto buys:
Ruxsatli akkauntlar: | Аккаунты с доступом: | Allowed accounts:
Tiklash uchun shu faylni botga qaytarib yuboring. Unda shaxsiy ma'lumotlaringiz bor, boshqaga bermang. Token va kalitlar faylga kirmaydi. | Для восстановления отправьте этот файл обратно боту. В нём ваши личные данные, не передавайте его другим. Токены и ключи в файл не входят. | To restore, send this file back to the bot. It holds your private data, do not share it. Tokens and keys are not in the file.
Nusxa har yakshanba 10:00 da o'zi keladi. | Копия приходит сама каждое воскресенье в 10:00. | The copy arrives by itself every Sunday at 10:00.
Haftalik nusxa o'chirilgan, faqat /zaxira yozganingizda keladi. | Еженедельная копия выключена, приходит только по команде /zaxira. | The weekly copy is off; it comes only when you send /zaxira.
💾 Haftalik nusxa: o'chirish | 💾 Еженедельная копия: выключить | 💾 Weekly copy: turn off
💾 Haftalik nusxa: yoqish | 💾 Еженедельная копия: включить | 💾 Weekly copy: turn on
💾 Haftalik nusxa yoqildi: har yakshanba 10:00 da keladi. | 💾 Еженедельная копия включена: приходит каждое воскресенье в 10:00. | 💾 Weekly copy is on: it arrives every Sunday at 10:00.
💾 Haftalik nusxa o'chirildi. Qo'lda olish: /zaxira | 💾 Еженедельная копия выключена. Получить вручную: /zaxira | 💾 Weekly copy is off. Get one by hand: /zaxira
Bu fayl botning zaxira nusxasi emas yoki buzilgan. | Это не резервная копия бота, или файл повреждён. | This is not a backup of the bot, or the file is damaged.
♻️ <b>Zaxira nusxadan tiklash</b> | ♻️ <b>Восстановление из копии</b> | ♻️ <b>Restore from backup</b>
Nusxa vaqti: | Время копии: | Copy made at:
Hozirgi ro'yxat, pozitsiya, jurnal, ogohlantirish va sozlamalar shu nusxadagisiga almashadi. | Текущие списки, позиции, журнал, оповещения и настройки заменятся на данные из копии. | Your current lists, positions, journal, alerts and settings will be replaced with those in the copy.
Avval hozirgi holatning nusxasini yuboraman, fikringizdan qaytsangiz, o'shani tiklaysiz. | Сначала пришлю копию текущего состояния: если передумаете, восстановите её. | I will first send a copy of the current state, so you can go back to it.
♻️ Ha, tiklash | ♻️ Да, восстановить | ♻️ Yes, restore
Tiklanmadi, hammasi avvalgidek. | Не восстановлено, всё как прежде. | Nothing was restored, all is as before.
Fayl topilmadi. Zaxira faylini qayta yuboring. | Файл не найден. Отправьте резервную копию ещё раз. | File not found. Send the backup file again.
Hozirgi holat nusxasini yubora olmadim, shuning uchun tiklamadim. Faylni qayta yuborib ko'ring. | Не удалось отправить копию текущего состояния, поэтому восстановления не было. Отправьте файл ещё раз. | I could not send a copy of the current state, so nothing was restored. Try sending the file again.
❌ Fayl buzilgan, tiklanmadi. Ma'lumotlaringiz o'zgarmadi. | ❌ Файл повреждён, восстановления не было. Ваши данные не изменились. | ❌ The file is damaged, nothing was restored. Your data did not change.
✅ Tiklandi. | ✅ Восстановлено. | ✅ Restored.
Signallar keyingi skanerda yangilanadi yoki hozir: /skaner | Сигналы обновятся при следующем сканировании или сейчас: /skaner | Signals update at the next scan, or now: /skaner
🧩 <b>Diversifikatsiya: sohalar bo'yicha</b> | 🧩 <b>Диверсификация по секторам</b> | 🧩 <b>Diversification by sector</b>
Texnologiya | Технологии | Technology
Sog'liqni saqlash | Здравоохранение | Healthcare
Moliya | Финансы | Financials
Nozarur iste'mol | Товары не первой необходимости | Consumer discretionary
Kundalik iste'mol | Товары первой необходимости | Consumer staples
Aloqa va media | Связь и медиа | Communication and media
Sanoat | Промышленность | Industrials
Energetika | Энергетика | Energy
Xomashyo | Сырьё | Materials
Ko'chmas mulk | Недвижимость | Real estate
Kommunal xizmatlar | Коммунальные услуги | Utilities
Fondlar | Фонды | Funds
Sohasi noma'lum | Сектор неизвестен | Sector unknown
Pozitsiyalar kam, shuning uchun ulushlar katta ko'rinadi. | Позиций мало, поэтому доли выглядят большими. | There are few positions, so the shares look large.
⚠️ Portfelning {} qismi bitta sohada: | ⚠️ В одном секторе {} портфеля: | ⚠️ {} of the portfolio is in one sector:
Batafsil: /soha | Подробнее: /soha | Details: /soha
Bu soha tushsa, portfelning katta qismi birga tushadi. Keyingi xaridni boshqa sohadan tanlash ulushni kamaytiradi. | Если сектор упадёт, большая часть портфеля упадёт вместе с ним. Следующая покупка в другом секторе снизит долю. | If this sector falls, a large part of the portfolio falls with it. Choosing the next purchase from another sector lowers the share.
✅ Hech bir soha {} dan oshmagan. | ✅ Ни один сектор не превышает {}. | ✅ No sector is above {}.
Narxi olinmadi, tannarxda hisoblandi: | Цена не получена, посчитано по цене покупки: | No price, counted at cost:
Ulushlar faqat ochiq pozitsiyalardan, naqd pul va kriptosiz. {} chegara qat'iy qoida emas, ehtiyot chorasi. | Доли только по открытым позициям, без наличных и крипты. Порог {} не строгое правило, а мера осторожности. | Shares cover open positions only, without cash or crypto. The {} limit is a precaution, not a strict rule.
📈 <b>Mehmonlar statistikasi</b> | 📈 <b>Статистика гостей</b> | 📈 <b>Guest statistics</b>
Mehmonlar statistikasi | Статистика гостей | Guest statistics
Hisob {} dan beri. Siz va ruxsatli akkauntlar kirmaydi. | Учёт с {}. Вы и аккаунты с доступом не считаются. | Counted since {}. You and allowed accounts are not included.
Jami mehmonlar: | Всего гостей: | Guests in total:
Bugun: {} · 7 kunda: {} · 30 kunda: | Сегодня: {} · за 7 дней: {} · за 30 дней: | Today: {} · 7 days: {} · 30 days:
7 kunda birinchi marta kelganlar: | Впервые за 7 дней: | First visit in the last 7 days:
30 kunda bir necha kun qaytganlar: | Возвращались в разные дни за 30 дней: | Came back on several days in 30 days:
30 kunda kanaldagi havoladan kelganlar: | Пришли по ссылке из канала за 30 дней: | Came from a channel link in 30 days:
<b>Bo'limlar, 30 kun</b> | <b>Разделы, 30 дней</b> | <b>Sections, 30 days</b>
: {} kishi, {} marta | : {} чел., {} раз | : {} people, {} times
Hali mehmon kirmagan. | Гостей ещё не было. | No guests yet.
Hech kim ochmagan: | Никто не открывал: | Opened by no one:
Tartib odam soni bo'yicha. Mehmon nima yozgani saqlanmaydi. | Порядок по числу людей. То, что гость писал, не сохраняется. | Ordered by number of people. What a guest writes is not stored.
Aksiya tahlili | Анализ акции | Stock analysis
Texnik tahlil | Технический анализ | Technical analysis
Solishtirish | Сравнение | Comparison
AI hisobot | ИИ-отчёт | AI report
AI savol-javob | Вопросы к ИИ | AI questions
Narx ogohlantirishi | Оповещение о цене | Price alert
Diversifikatsiya | Диверсификация | Diversification
Kapital va hajm | Капитал и объём | Capital and size
Darslik va testlar | Уроки и тесты | Lessons and quizzes
Signallar natijasi | Результаты сигналов | Signal results
Maqsad hisoblagichi | Калькулятор цели | Goal calculator
Grafik skrinshoti | Скриншот графика | Chart screenshot
🗳 <b>Kanal so'rovnomasi yakunlandi</b> | 🗳 <b>Опрос в канале завершён</b> | 🗳 <b>The channel poll has ended</b>
Ovozlar: | Голосов: | Votes:
🧠 <b>Navbatdagi viktorina</b> | 🧠 <b>Следующая викторина</b> | 🧠 <b>Next quiz</b>
🗳 <b>Navbatdagi so'rovnoma</b> | 🗳 <b>Следующий опрос</b> | 🗳 <b>Next poll</b>
Har yakshanba 17:00 da navbat bilan so'rovnoma yoki viktorina chiqadi. 6 kundan keyin yopiladi, natijasi sizga keladi. | Каждое воскресенье в 17:00 по очереди выходит опрос или викторина. Через 6 дней закрывается, результат придёт вам. | Every Sunday at 17:00 a poll or a quiz goes out in turn. It closes after 6 days and the result comes to you.
Haftalik so'rovnoma o'chirilgan. | Еженедельный опрос выключен. | The weekly poll is off.
<b>Oxirgi natijalar</b> | <b>Последние результаты</b> | <b>Latest results</b>
🗳 So'rovnoma chiqarish | 🗳 Выпустить опрос | 🗳 Post a poll
🧠 Viktorina chiqarish | 🧠 Выпустить викторину | 🧠 Post a quiz
🗳 Haftalik so'rovnoma: o'chirish | 🗳 Еженедельный опрос: выключить | 🗳 Weekly poll: turn off
🗳 Haftalik so'rovnoma: yoqish | 🗳 Еженедельный опрос: включить | 🗳 Weekly poll: turn on
🗳 Haftalik so'rovnoma yoqildi: har yakshanba 17:00 da kanalga chiqadi. | 🗳 Еженедельный опрос включён: каждое воскресенье в 17:00 в канале. | 🗳 Weekly poll is on: every Sunday at 17:00 in the channel.
🗳 Haftalik so'rovnoma o'chirildi. | 🗳 Еженедельный опрос выключен. | 🗳 Weekly poll is off.
Bu savol allaqachon chiqqan. Navbatdagisi: /sorov | Этот вопрос уже вышел. Следующий: /sorov | This question is already out. Next one: /sorov
Bugun kanalga so'rovnoma chiqqan. Yana chiqaraymi? Avvalgisi yopiladi. | Сегодня в канале уже был опрос. Выпустить ещё один? Предыдущий закроется. | A poll already went out today. Post another? The previous one will close.
✅ Viktorina kanalga chiqdi. | ✅ Викторина опубликована в канале. | ✅ The quiz was posted to the channel.
✅ So'rovnoma kanalga chiqdi. | ✅ Опрос опубликован в канале. | ✅ The poll was posted to the channel.
Telegram vaqtida javob bermadi, kanalni tekshiring | Telegram не ответил вовремя, проверьте канал | Telegram did not answer in time, check the channel
🎯 <b>Maqsad hisoblagichi</b> | 🎯 <b>Калькулятор цели</b> | 🎯 <b>Goal calculator</b>
Qancha va necha yilda yig'moqchisiz? Masalan: | Сколько и за сколько лет хотите накопить? Например: | How much do you want to save, and in how many years? For example:
yoki "10 yilda 50 000$, hozir 5000 bor". | или «50000$ за 10 лет». | or "save 50000$ in 10 years".
🎯 <b>Maqsad: {}</b> | 🎯 <b>Цель: {}</b> | 🎯 <b>Goal: {}</b>
Muddat: {} yil {} oy | Срок: {} г. {} мес. | Term: {} years {} months
Muddat: {} yil | Срок: {} г. | Term: {} years
Muddat: {} oy | Срок: {} мес. | Term: {} months
{} yil | {} лет | {} years
Hozir bor: | Уже есть: | You have now:
<b>Oyiga qancha qo'yish kerak</b> | <b>Сколько откладывать в месяц</b> | <b>How much to put in each month</b>
Pulingiz maqsadga yetarli ekan. | Ваших денег уже хватает на цель. | You already have enough for the goal.
Yiliga {} o'ssa | При росте {} в год | If it grows {} a year
O'sishsiz, faqat yig'ib borsangiz | Без роста, просто откладывая | With no growth, saving only
Foizlar misol, va'da emas: bozor ayrim yillari tushadi, zarar ham bo'lishi mumkin. Rejani o'sishsiz raqamga yaqin tutsangiz, ishonchliroq. | Проценты для примера, это не обещание: в некоторые годы рынок падает, возможен и убыток. Надёжнее держать план ближе к цифре без роста. | The rates are examples, not a promise: markets fall in some years and losses are possible. A plan close to the no-growth figure is safer.
⚠️ {} juda umidli: yillar davomida bunday o'sishga tayanib reja tuzmang. | ⚠️ {} слишком оптимистично: не стройте план на таком росте многие годы. | ⚠️ {} is very optimistic: do not plan on such growth for years.
⚠️ Muddat 3 yildan qisqa: aksiya shu vaqt ichida tushib, tiklanishga ulgurmasligi mumkin. | ⚠️ Срок меньше 3 лет: акции могут упасть и не успеть восстановиться. | ⚠️ The term is under 3 years: stocks may fall and not recover in time.
So'mda narxlar oshishini ham hisobga oling: maqsad summasini vaqti-vaqti bilan yangilang. | Учитывайте рост цен в сумах: время от времени обновляйте сумму цели. | Allow for rising prices: update the goal amount from time to time.
Narxlar yiliga {} oshsa, {} o'sha paytda bugungi {} ga teng bo'ladi. | Если цены растут на {} в год, {} тогда будут равны сегодняшним {}. | If prices rise {} a year, {} will then be worth {} in today's money.
<i>Bu hisob-kitob, moliyaviy maslahat emas.</i> | <i>Это расчёт, не финансовый совет.</i> | <i>This is a calculation, not financial advice.</i>
Ikki aksiyani solishtirish | Сравнить две акции | Compare two stocks
Kanal signallari natijasi | Результаты сигналов канала | Channel signal results
Darslik: 9 ta dars va test | Учебник: 9 уроков и тесты | Course: 9 lessons and quizzes
/solishtir KO PEP: ikki aksiya yonma-yon | /solishtir KO PEP: две акции рядом | /solishtir KO PEP: two stocks side by side
/natija: kanalga chiqqan hamma signal, foydasi va zarari bilan | /natija: все сигналы канала, с прибылью и убытками | /natija: every channel signal, wins and losses
👋 Assalomu alaykum! Men TrendIQ. | 👋 Здравствуйте! Я TrendIQ. | 👋 Hello! I'm TrendIQ.
💡 Har kuni 13:00 da bitta bilim posti chiqadi. | 💡 Каждый день в 13:00 выходит один обучающий пост. | 💡 One learning post goes out every day at 13:00.
💡 Kunlik bilim: o'chirish | 💡 Знание дня: выключить | 💡 Daily lesson: turn off
💡 Kunlik bilim: yoqish | 💡 Знание дня: включить | 💡 Daily lesson: turn on
💡 Kunlik bilim yoqildi: har kuni 13:00 da kanalga bitta qisqa post chiqadi. | 💡 Знание дня включено: каждый день в 13:00 в канал выходит один короткий пост. | 💡 Daily lesson is on: one short post goes to the channel every day at 13:00.
💡 Kunlik bilim o'chirildi. | 💡 Знание дня выключено. | 💡 Daily lesson is off.
✅ Kunlik bilim posti kanalga chiqdi. | ✅ Обучающий пост опубликован в канале. | ✅ The daily lesson was posted to the channel.
❌ Post kanalga chiqmadi: {}. Tuzatish: /kanal | ❌ Пост не вышел в канал: {}. Исправить: /kanal | ❌ The post did not reach the channel: {}. Fix: /kanal
📊 <b>Kanal signallari natijasi</b> | 📊 <b>Результаты сигналов канала</b> | 📊 <b>Channel signal results</b>
🌐 To'liq sahifa | 🌐 Полная страница | 🌐 Full page
Hali signal chiqmagan. Birinchisi chiqqach, foydasi ham, zarari ham shu yerda ko'rinadi. | Сигналов ещё не было. После первого здесь будут видны и прибыль, и убытки. | No signals yet. After the first one, both wins and losses appear here.
{} dan beri, jami {} ta signal | С {}, всего сигналов: {} | Since {}, {} signals in total
<b>Ochiq signallar: {}</b> | <b>Открытые сигналы: {}</b> | <b>Open signals: {}</b>
<b>Oxirgi yakunlar</b> | <b>Последние завершённые</b> | <b>Latest closed</b>
☪️ <b>Halollik holati o'zgardi (AAOIFI)</b> | ☪️ <b>Изменился статус халяльности (AAOIFI)</b> | ☪️ <b>Halal status changed (AAOIFI)</b>
💼 sizda bor | 💼 есть у вас | 💼 you hold it
📢 Kanalda bu aksiyaning ochiq signali bor. | 📢 В канале есть открытый сигнал по этой акции. | 📢 The channel has an open signal on this stock.
<b>Yaxshilandi</b> | <b>Улучшилось</b> | <b>Improved</b>
Bu avtomatik saralash, fatvo emas. Sizda bor aksiya bo'yicha qarorni ulamo bilan maslahatlashib qiling. | Это автоматический отбор, не фетва. По акции, которая у вас есть, решайте после совета с учёным. | This is an automatic screen, not a fatwa. For a stock you hold, decide after asking a scholar.
Ikkita aksiya yozing, masalan: | Напишите две акции, например: | Write two stocks, for example:
KO bilan PEP ni solishtir | сравни KO и PEP | compare KO and PEP
● yaxshirog'i | ● лучше | ● better
<b>Xulosa</b> | <b>Вывод</b> | <b>Summary</b>
{}: {} yaxshiroq ({}) | {}: лучше {} ({}) | {}: {} is better ({})
Model farqi | По моделям | vs models
Tushum/yil | Выручка/год | Revenue/yr
EPS/yil | EPS/год | EPS/yr
Op. marja | Опер. маржа | Op. margin
Qarz/kap. | Долг/кап. | Debt/cap
Umumiy ball | Общий балл | Total score
Baholash | Оценка | Valuation
Sifat | Качество | Quality
Yashil | Зелёные | Green
Bozor qiymati | Капитализация | Market cap
Qarz | Долг | Debt
⚠️ Sohalari har xil: P/E, marja va qarzni to'g'ridan-to'g'ri solishtirish aldashi mumkin. | ⚠️ Секторы разные: прямое сравнение P/E, маржи и долга может обманывать. | ⚠️ Different sectors: comparing P/E, margins and debt directly can mislead.
📝 Test: 5 ta savol | 📝 Тест: 5 вопросов | 📝 Quiz: 5 questions
<b>To'g'ri!</b> | <b>Верно!</b> | <b>Correct!</b>
<b>Noto'g'ri.</b> | <b>Неверно.</b> | <b>Not quite.</b>
🏁 Natijani ko'rish | 🏁 Показать результат | 🏁 See result
Keyingi savol ▶️ | Следующий вопрос ▶️ | Next question ▶️
Keyingi dars ▶️ | Следующий урок ▶️ | Next lesson ▶️
🔄 Qayta topshirish | 🔄 Пройти ещё раз | 🔄 Try again
📖 Darsni o'qish | 📖 Читать урок | 📖 Read the lesson
Ball: <b>{}</b> | Балл: <b>{}</b> | Score: <b>{}</b>
A'lo, hammasi to'g'ri! | Отлично, всё верно! | Excellent, all correct!
Yaxshi, dars o'zlashtirilgan. | Хорошо, урок усвоен. | Good, you know this lesson.
Darsni yana bir o'qib, qayta urinib ko'ring. | Прочитайте урок ещё раз и попробуйте снова. | Read the lesson once more and try again.
Xato savollar: | Ошибки в вопросах: | Missed questions:
📢 Kanalga chiqarish | 📢 Опубликовать в канал | 📢 Post to channel
📢 Yana chiqarish | 📢 Опубликовать ещё раз | 📢 Post again
📢 Kanalni tanlash | 📢 Выбрать канал | 📢 Choose channel
👀 Postni ko'rish | 👀 Открыть пост | 👀 View post
🗑 Kanaldan o'chirish | 🗑 Удалить из канала | 🗑 Delete from channel
🗑 Post kanaldan o'chirildi. | 🗑 Пост удалён из канала. | 🗑 The post was deleted from the channel.
Post o'chmadi. Telegram botga faqat 48 soat ichidagi postni o'chirishga ruxsat beradi, uni kanalning o'zida o'chiring. | Пост не удалён. Telegram позволяет боту удалять посты только в течение 48 часов, удалите его в самом канале. | The post was not deleted. Telegram lets a bot delete posts only within 48 hours, so delete it in the channel itself.
1. Pastdagi "📢 Kanalni tanlash" tugmasini bosing. | 1. Нажмите кнопку «📢 Выбрать канал» внизу. | 1. Tap the "📢 Choose channel" button below.
2. Kanalingizni tanlang va botga ruxsat bering. Kanal o'zi ulanadi. | 2. Выберите свой канал и дайте боту разрешение. Канал подключится сам. | 2. Pick your channel and allow the bot. It connects by itself.
Tugma ko'rinmasa: botni kanalga administrator qiling, keyin kanaldagi istalgan postni shu yerga yuboring (forward). | Если кнопки нет: сделайте бота администратором канала и перешлите сюда любой пост из канала. | If there is no button: make the bot a channel administrator, then forward any channel post here.
📢 <b>Kanal ulanmagan</b> | 📢 <b>Канал не подключён</b> | 📢 <b>No channel connected</b>
Shuning uchun yangilik va signallar kanalga chiqmayapti. | Поэтому новости и сигналы не выходят в канал. | That is why news and signals are not reaching the channel.
Kanal hali ulanmagan, shuning uchun post chiqmadi. Ulash: /kanal | Канал ещё не подключён, поэтому пост не вышел. Подключить: /kanal | No channel is connected yet, so the post did not go out. Connect: /kanal
Kanal hali ulanmagan, shuning uchun post chiqmadi. Ulagach, shu postning tugmasini qayta bosing. | Канал ещё не подключён, поэтому пост не вышел. После подключения снова нажмите кнопку под этим постом. | No channel is connected yet, so the post did not go out. After connecting, tap the button under this post again.
Kanal hali ulanmagan, shuning uchun yangilik chiqara olmayman. Ulangach, bugungi post o'zi chiqadi. | Канал ещё не подключён, поэтому я не могу опубликовать новости. После подключения сегодняшний пост выйдет сам. | No channel is connected yet, so I cannot post news. Once connected, today's post goes out by itself.
📢 Kanal ulanmagan, shuning uchun bu post kanalga o'zi chiqmadi. Ulash: pastdagi "📢 Kanalni tanlash" tugmasi. | 📢 Канал не подключён, поэтому этот пост не вышел в канал сам. Подключить: кнопка «📢 Выбрать канал» внизу. | 📢 No channel is connected, so this post did not go out by itself. Connect: the "📢 Choose channel" button below.
Kanal ulanmadi: {}. | Канал не подключён: {}. | The channel was not connected: {}.
{} ulanmadi: {}. | {} не подключён: {}. | {} was not connected: {}.
botda "Xabar joylash" huquqi yo'q | у бота нет права «Публикация сообщений» | the bot lacks the "Post messages" right
bot kanaldan chiqarilgan | бот удалён из канала | the bot was removed from the channel
kanal topilmadi yoki bot unda administrator emas | канал не найден или бот в нём не администратор | channel not found, or the bot is not an administrator there
bu kanal emas | это не канал | this is not a channel
Telegram javobi: {} | ответ Telegram: {} | Telegram says: {}
❌ Hozir yoza olmayman: {}. Botni kanalda administrator qilib, "Xabar joylash" huquqini bering. | ❌ Сейчас не могу писать: {}. Сделайте бота администратором канала с правом «Публикация сообщений». | ❌ I cannot post right now: {}. Make the bot a channel administrator with the "Post messages" right.
✅ Kanalga yoza olaman. | ✅ Могу писать в канал. | ✅ I can post to the channel.
Oxirgi post: hali yo'q | Последний пост: ещё не было | Last post: none yet
Oxirgi post: {} | Последний пост: {} | Last post: {}
Oxirgi xato: {} | Последняя ошибка: {} | Last error: {}
Bugungi yangilik: post chiqdi | Новости сегодня: пост вышел | Today's news: posted
Bugungi yangilik: post chiqmadi, sababi yuqorida | Новости сегодня: пост не вышел, причина выше | Today's news: not posted, see the reason above
Bugungi yangilik: post tayyor bo'lmadi: {} | Новости сегодня: пост не готов: {} | Today's news: the post was not ready: {}
Bugungi yangilik: hali tayyor emas: {} | Новости сегодня: ещё не готово: {} | Today's news: not ready yet: {}
Bugungi yangilik: post tasdig'ingizni kutyapti: mos bo'lmagan kompaniya {} | Новости сегодня: пост ждёт вашего подтверждения: неподходящая компания {} | Today's news: the post awaits your approval: non-compliant company {}
Bugungi yangilik: post tasdig'ingizni kutyapti: manbada yo'q raqam {} | Новости сегодня: пост ждёт вашего подтверждения: числа нет в источнике {} | Today's news: the post awaits your approval: number missing from the source {}
Bugungi yangilik: tasdiqli rejim, tugmani bosganingizda chiqadi | Новости сегодня: режим с подтверждением, выйдет по вашей кнопке | Today's news: approval mode, it goes out when you tap the button
Bugungi yangilik: {} dan keyin chiqadi | Новости сегодня: выйдут после {} | Today's news: goes out after {}
Bugungi yangilik: 5-10 daqiqada chiqadi | Новости сегодня: выйдут через 5-10 минут | Today's news: goes out in 5-10 minutes
Bugungi yangilik: bugun chiqmadi, ertaga chiqadi | Новости сегодня: не вышли, выйдут завтра | Today's news: not posted, it goes out tomorrow
Bugun birja yopiq: signal chiqmaydi, faqat yangilik. | Сегодня биржа закрыта: сигналов нет, только новости. | The market is closed today: no signals, only news.
⚠️ Railway'da Volume ulanmagan: har yangilanishda kanal va boshqa sozlamalar o'chib ketadi. | ⚠️ В Railway не подключён Volume: при каждом обновлении канал и другие настройки стираются. | ⚠️ No Volume is attached in Railway: the channel and other settings are erased on every update.
{} tahlilini chiqarish uchun avval kanalni ulaymiz. Ulanishi bilan o'zim chiqaraman. | Чтобы опубликовать анализ {}, сначала подключим канал. После подключения опубликую сам. | To post the {} analysis we first connect the channel. I will post it as soon as it is connected.
{} tahlili kanalga yaqinda chiqqan. Yana chiqaraymi? | Анализ {} недавно уже выходил в канал. Опубликовать ещё раз? | The {} analysis was posted recently. Post it again?
{} tahlili {} kanaliga chiqdi. | Анализ {} опубликован в канале {}. | The {} analysis was posted to {}.
{} tahlili kanalga chiqsinmi? | Опубликовать анализ {} в канале? | Post the {} analysis to the channel?
Bugungi yangilik kanalga chiqsinmi? | Опубликовать сегодняшние новости в канале? | Post today's news to the channel?
❌ {} kanalga chiqmadi. Kanal qoidasi: faqat AAOIFI bo'yicha dastlab mos aksiyalar. | ❌ {} не опубликован. Правило канала: только акции, прошедшие предварительную проверку AAOIFI. | ❌ {} was not posted. Channel rule: only stocks that pass the preliminary AAOIFI screen.
Fondning tarkibini bot tekshira olmaydi. | Состав фонда бот проверить не может. | The bot cannot check what a fund holds.
{} holati: | Статус {}: | {} status:
❌ {} kanalga chiqmadi: {}. Tuzatish: /kanal | ❌ {} не опубликован: {}. Исправить: /kanal | ❌ {} was not posted: {}. Fix: /kanal
❌ Kanalga chiqmadi: {}. Tuzatish: /kanal, keyin post ostidagi tugmani qayta bosing. | ❌ Не опубликовано: {}. Исправить: /kanal, затем снова нажмите кнопку под постом. | ❌ Not posted: {}. Fix: /kanal, then tap the button under the post again.
Kanalga chiqmadi: {}. Tuzatish: /kanal | Не опубликовано: {}. Исправить: /kanal | Not posted: {}. Fix: /kanal
❌ {} kanalga chiqmaydi. Kanal qoidasi: faqat AAOIFI bo'yicha dastlab mos aksiyalar, tangalar esa bu saralashdan o'tkazilmagan. | ❌ {} не публикуется. Правило канала: только акции, прошедшие предварительную проверку AAOIFI, а монеты её не проходили. | ❌ {} is not posted. Channel rule: only stocks that pass the preliminary AAOIFI screen, and coins have not been screened.
Bugungi yangilik posti kanalga chiqqan. Yana bitta kerak bo'lsa, tayyorlab beraman, siz tasdiqlaysiz. | Сегодняшний пост с новостями уже вышел. Если нужен ещё один, подготовлю, а вы подтвердите. | Today's news post is already out. If you want another, I will prepare it for your approval.
Post hozir tayyorlanyapti, 1-2 daqiqa kuting. | Пост сейчас готовится, подождите 1-2 минуты. | The post is being prepared, please wait 1-2 minutes.
Yaxshi, kanalga chiqarmayman. | Хорошо, в канал не публикую. | All right, I will not post it.
Qaysi aksiya? Nomini ham yozing, masalan: TEVA ni kanalga qo'y | Какая акция? Напишите и название, например: опубликуй TEVA в канал | Which stock? Add its name, for example: post TEVA to the channel
Qaysi aksiya? Nomini ham yozing, masalan: TEVA ni tahlil qil | Какая акция? Напишите и название, например: анализ TEVA | Which stock? Add its name, for example: analyse TEVA
Pozitsiyani yozish uchun shuni bosib nusxalang va yuboring: | Чтобы записать позицию, нажмите, скопируйте и отправьте: | To record the position, tap to copy this and send it:
Tartibi: soni, kirish narxi. | Порядок: количество, цена входа. | Order: quantity, entry price.
Nechta va qaysi narxda? Bunday yozing: | Сколько и по какой цене? Напишите так: | How many and at what price? Write it like this:
📈 Kunlik trend: <b>ko'tariluvchi</b> | 📈 Дневной тренд: <b>восходящий</b> | 📈 Daily trend: <b>up</b>
📈 Kunlik trend: <b>yon tomonga</b> | 📈 Дневной тренд: <b>боковой</b> | 📈 Daily trend: <b>sideways</b>
📈 Kunlik trend: <b>tushuvchi</b> | 📈 Дневной тренд: <b>нисходящий</b> | 📈 Daily trend: <b>down</b>
📐 Tayanch chizig'i {} da, {} ta tubdan o'tgan | 📐 Линия поддержки на {}, точек касания: {} | 📐 Support line at {}, touching {} lows
📐 Qarshilik chizig'i {} da, {} ta cho'qqidan o'tgan | 📐 Линия сопротивления на {}, точек касания: {} | 📐 Resistance line at {}, touching {} highs
📐 Tushuvchi trend chizig'i yorib o'tilgan, hozir {} da | 📐 Нисходящая линия тренда пробита, сейчас на {} | 📐 The falling trend line is broken, now at {}
<b>Oddiy so'z bilan ham yozing</b> | <b>Можно писать обычными словами</b> | <b>Plain words work too</b>
"TEVA ni tahlil qil", keyin "shuni kanalga qo'y" | «анализ TEVA», потом «опубликуй это в канал» | "analyse TEVA", then "post it to the channel"
"Kanalga yangilik tashla", "nega kanalga chiqmayapti", "bugun qanday signal bor" | «опубликуй новости в канал», «почему в канал не выходит», «какие сегодня сигналы» | "post the news to the channel", "why is the channel silent", "what signals are there today"
"TEVA 39 ga tushsa xabar ber", "TEVA ni ro'yxatga qo'sh" | «сообщи, если TEVA упадёт до 39», «добавь TEVA в список» | "tell me when TEVA falls to 39", "add TEVA to the watchlist"
Kripto: trend chiziqlari, kirish va sabablari | Крипто: трендовые линии, вход и причины | Crypto: trend lines, entry and reasons
/kripto: 18 ta tanga holati · /kripto BTC: grafik, kirish, stop, TP va sabablari | /kripto: состояние 18 монет · /kripto BTC: график, вход, стоп, TP и причины | /kripto: state of 18 coins · /kripto BTC: chart, entry, stop, TP and reasons
🪙 <b>Kripto: kirishlar trend chizig'i bo'yicha</b> | 🪙 <b>Крипто: входы по трендовым линиям</b> | 🪙 <b>Crypto: entries by trend lines</b>
, kunlik grafik | , дневной график | , daily chart
🟡 <b>KUTING</b> | 🟡 <b>ЖДИТЕ</b> | 🟡 <b>WAIT</b>
🔴 <b>HOZIR KIRMANG</b> | 🔴 <b>СЕЙЧАС НЕ ВХОДИТЬ</b> | 🔴 <b>DO NOT ENTER NOW</b>
⚪️ <b>MOS KIRISH JOYI YO'Q</b> | ⚪️ <b>НЕТ ПОДХОДЯЩЕГО ВХОДА</b> | ⚪️ <b>NO SUITABLE ENTRY</b>
 $, trend pastga |  $, тренд вниз |  $, trend down
 $, kirish {} $ |  $, вход {} $ |  $, entry {} $
: trend chizig'i va gorizontal daraja | : трендовая линия и горизонтальный уровень | : trend line and horizontal level
: trend chizig'i | : трендовая линия | : trend line
: gorizontal daraja | : горизонтальный уровень | : horizontal level
Tangani bosing: grafik, stop, TP va sabablari chiqadi. | Нажмите монету: появятся график, стоп, TP и причины. | Press a coin to see the chart, stop, TP and the reasons.
Xaridni yozish: <code>/olindi BTC 45000</code>, o'chirish: <code>/bekor BTC</code> | Записать покупку: <code>/olindi BTC 45000</code>, удалить: <code>/bekor BTC</code> | Record a purchase: <code>/olindi BTC 45000</code>, delete: <code>/bekor BTC</code>
<i>Tangalar AAOIFI bo'yicha tekshirilmagan. Moliyaviy maslahat emas.</i> | <i>Монеты не проверены по AAOIFI. Не финансовый совет.</i> | <i>The coins are not screened under AAOIFI. Not financial advice.</i>
🔄 Yangilash | 🔄 Обновить | 🔄 Refresh
🪙 Hamma tangalar | 🪙 Все монеты | 🪙 All coins
Trend chizig'i (tayanch) | Линия тренда (поддержка) | Trend line (support)
Trend chizig'i (qarshilik) | Линия тренда (сопротивление) | Trend line (resistance)
Narx kirish zonasida ({} $ gacha) va qaytish hajm bilan tasdiqlangan. | Цена в зоне входа (до {} $), разворот подтверждён объёмом. | The price is in the entry zone (up to {} $) and the turn is confirmed by volume.
Narx kirish zonasida, lekin qaytish hali tasdiqlanmagan. Hozircha olmang. | Цена в зоне входа, но разворот ещё не подтверждён. Пока не покупайте. | The price is in the entry zone, but the turn is not confirmed yet. Do not buy for now.
Kirish zonasi {} $ dan boshlanadi: unga yetishi uchun narx yana {}% tushishi kerak. | Зона входа начинается с {} $: до неё цене нужно упасть ещё на {}%. | The entry zone starts at {} $: the price has to fall another {}% to reach it.
Trend pastga, tushayotgan narxni ushlash xavfli. | Тренд вниз, ловить падающую цену опасно. | The trend is down, catching a falling price is risky.
Kunlik yopilish {} $ dan yuqori bo'lsa, qayta ko'raman. | Если дневное закрытие будет выше {} $, пересмотрю. | If a daily close is above {} $, I will look again.
Yaqin atrofda foyda/riski yetarli tayanch topilmadi. | Рядом нет поддержки с достаточным отношением прибыль/риск. | No nearby support has a good enough reward/risk.
Summa: {} USDT ({}-xarid, jami {} ta) | Сумма: {} USDT (покупка {} из {}) | Amount: {} USDT (purchase {} of {})
⚠️ Summa {} USDT dan kichik, Binance orderni qabul qilmasligi mumkin | ⚠️ Сумма меньше {} USDT, Binance может не принять заявку | ⚠️ The amount is below {} USDT, Binance may not accept the order
<b>Nega aynan shu narx</b> | <b>Почему именно эта цена</b> | <b>Why exactly this price</b>
📐 Ko'tariluvchi trend chizig'i shu yerdan o'tadi: {} ta tub tekkan ({}) | 📐 Здесь проходит восходящая линия тренда: касаний минимумов {} ({}) | 📐 A rising trend line passes here: {} lows touched it ({})
📐 Tushuvchi trend chizig'i shu yerdan o'tadi: {} ta tub tekkan ({}) | 📐 Здесь проходит нисходящая линия тренда: касаний минимумов {} ({}) | 📐 A falling trend line passes here: {} lows touched it ({})
. Tushuvchi chiziq tayanchi kuchsizroq | . Поддержка нисходящей линии слабее | . Support from a falling line is weaker
▫️ Chiziq hozircha 2 nuqtadan o'tgan, uchinchi qaytish bilan sinalmagan | ▫️ Линия пока проходит через 2 точки, третьим касанием не проверена | ▫️ The line has only 2 points so far and is not tested by a third touch
🧱 Gorizontal daraja {} $ | 🧱 Горизонтальный уровень {} $ | 🧱 Horizontal level {} $
: narx shu atrofdan {} marta burilgan | : цена разворачивалась здесь {} раз | : the price turned here {} times
〰️ {} kunlik EMA ham shu yerda ({} $) | 〰️ Здесь же EMA {} дней ({} $) | 〰️ The {}-day EMA is here too ({} $)
🔢 Fibonacci {}% darajasi ham shu yerda | 🔢 Здесь же уровень Fibonacci {}% | 🔢 The Fibonacci {}% level is here too
Pastroqdagi tayanch: | Поддержка ниже: | Lower support:
<b>Kirish foydasiga</b> | <b>За вход</b> | <b>For the entry</b>
Cho'qqi va tublar ko'tarilyapti: kunlik trend yuqoriga | Максимумы и минимумы растут: дневной тренд вверх | Highs and lows are rising: the daily trend is up
Cho'qqi va tublar pasayyapti: kunlik trend pastga | Максимумы и минимумы снижаются: дневной тренд вниз | Highs and lows are falling: the daily trend is down
Aniq trend yo'q, narx yon tomonga yuryapti | Чёткого тренда нет, цена идёт вбок | No clear trend, the price moves sideways
Tushuvchi trend chizig'i yorib o'tilgan (hozir {} $ da) | Нисходящая линия тренда пробита (сейчас на {} $) | The falling trend line is broken (now at {} $)
Tushuvchi trend chizig'i hali buzilmagan: {} $ da qarshilik | Нисходящая линия тренда ещё не пробита: сопротивление на {} $ | The falling trend line is not broken yet: resistance at {} $
Narx 200 kunlik EMA dan yuqori ({} $) | Цена выше EMA 200 дней ({} $) | The price is above the 200-day EMA ({} $)
Narx 200 kunlik EMA dan past ({} $) | Цена ниже EMA 200 дней ({} $) | The price is below the 200-day EMA ({} $)
RSI {}: haddan ortiq sotilgan, qaytish ehtimoli bor | RSI {}: перепродан, возможен отскок | RSI {}: oversold, a bounce is possible
RSI {}: narx qizigan | RSI {}: цена перегрета | RSI {}: the price is overheated
MACD yuqoriga burilgan | MACD повернул вверх | MACD has turned up
MACD pastga qaragan | MACD смотрит вниз | MACD points down
BTC trendi yuqoriga, bozor yordam beradi | Тренд BTC вверх, рынок помогает | The BTC trend is up, the market helps
BTC trendi pastga, boshqa tangalarni ham tortadi | Тренд BTC вниз, он тянет и другие монеты | The BTC trend is down and pulls other coins with it
Yaqinroq tayanch bor ({} $), lekin undan foyda/risk 1.5 ga yetmaydi | Есть поддержка ближе ({} $), но от неё прибыль/риск ниже 1.5 | There is a closer support ({} $), but reward/risk from it is below 1.5
⚠️ Juda xavfli token, savdosi kam | ⚠️ Очень рискованный токен, торгов мало | ⚠️ Very risky token, low trading volume
Yozilgan xaridlar: {}, o'rtacha {} $, hozir {} | Записанные покупки: {}, средняя {} $, сейчас {} | Recorded purchases: {}, average {} $, now {}
<i>Chiziqlarni bot o'zi topadi, xato qilishi mumkin. Moliyaviy maslahat emas.</i> | <i>Линии бот находит сам и может ошибаться. Не финансовый совет.</i> | <i>The bot finds the lines itself and can be wrong. Not financial advice.</i>
✅ Yozib qo'ydim: {}, {}-xarid, {} $. | ✅ Записал: {}, покупка {}, {} $. | ✅ Recorded: {}, purchase {}, {} $.
✅ Oxirgi yozuv o'chirildi. | ✅ Последняя запись удалена. | ✅ The last record was deleted.
🔔 <b>Kripto signal</b> | 🔔 <b>Крипто-сигнал</b> | 🔔 <b>Crypto signal</b>
Zonada, qaytish tasdiqlangan. | В зоне, разворот подтверждён. | In the zone, the turn is confirmed.
Narx kirish zonasiga tushdi, hali olmang: tasdiq kelsa, yana yozaman. | Цена вошла в зону входа, пока не покупайте: напишу, когда придёт подтверждение. | The price fell into the entry zone, do not buy yet: I will write again when it is confirmed.
Kirish {} $ gacha · stop {} $ · TP1 {} $ · {} USDT | Вход до {} $ · стоп {} $ · TP1 {} $ · {} USDT | Entry up to {} $ · stop {} $ · TP1 {} $ · {} USDT
Grafik va to'liq sabablari: tanga tugmasini bosing. Olsangiz, yozib qo'ying: | График и все причины: нажмите кнопку монеты. Если купите, запишите: | Chart and full reasons: press the coin's button. If you buy, record it:
Haftalik reja va saralash | План недели и отбор | Weekly plan and screening
🗓 Haftalik saralash | 🗓 Отбор недели | 🗓 Weekly screening
/haftalik: haftalik reja va saralash (shanba 10:00 da o'zi keladi) | /haftalik: план недели и отбор (приходит сам в субботу в 10:00) | /haftalik: weekly plan and screening (comes by itself on Saturday at 10:00)
Haftalik reja, saralash va xulosa (shanba 10:00) hamda oylik (har oyning 1-kuni 08:00) xulosa yoqildi. | План недели, отбор и итоги (суббота 10:00), а также итоги месяца (1-го числа в 08:00) включены. | The weekly plan, screening and review (Saturday 10:00) and the monthly review (the 1st at 08:00) are on.
🗓 <b>Haftalik tahlil rejasi</b> | 🗓 <b>План анализа на неделю</b> | 🗓 <b>Weekly analysis plan</b>
Raqamlarni oldindan yig'ib qo'ydim, sizga ko'rib chiqish qoldi. | Цифры я уже собрал, вам осталось просмотреть. | I have already gathered the numbers, you only need to look through them.
<b>1. Kelgusi 2 hafta</b> | <b>1. Ближайшие 2 недели</b> | <b>1. The next 2 weeks</b>
Iqtisodiy taqvim hozir olinmadi. | Экономический календарь сейчас недоступен. | The economic calendar is not available now.
Hisobot beradigan aksiyalar: {} ta. | Акций с отчётами: {}. | Stocks reporting: {}.
<b>2. Bozor kayfiyati</b> | <b>2. Настроение рынка</b> | <b>2. Market mood</b>
Indekslar hozir olinmadi. | Индексы сейчас недоступны. | The indexes are not available now.
S&P 500 haftada {} | S&P 500 за неделю {} | S&P 500 this week {}
Nasdaq 100 haftada {} | Nasdaq 100 за неделю {} | Nasdaq 100 this week {}
, bozor xotirjam | , рынок спокоен | , the market is calm
, odatdagi holat | , обычное состояние | , a normal level
, xavotir yuqori | , тревога повышена | , worry is high
, qo'rquv kuchli | , сильный страх | , strong fear
<b>3. Nomzodlar</b> | <b>3. Кандидаты</b> | <b>3. Candidates</b>
Saralangan ro'yxat keyingi xabarda. | Отобранный список в следующем сообщении. | The screened list is in the next message.
<b>4. Chuqurroq ko'rish</b> | <b>4. Посмотреть глубже</b> | <b>4. Look deeper</b>
Ro'yxatdagi tickerni bosing: kirish, stop, TP1 va sababi chiqadi. | Нажмите тикер в списке: появятся вход, стоп, TP1 и причина. | Press a ticker in the list to see entry, stop, TP1 and the reason.
<b>5. Kuzatish</b> | <b>5. Наблюдение</b> | <b>5. Watching</b>
Narx kirish zonasiga tushsa, o'zim xabar beraman. O'z darajangiz uchun: | Если цена войдёт в зону входа, я сообщу сам. Для своего уровня: | If the price falls into the entry zone, I will tell you. For your own level:
O'z darajangizga ogohlantirish qo'ying: | Поставьте оповещение на свой уровень: | Set an alert at your own level:
<b>6. O'tgan hafta</b> | <b>6. Прошедшая неделя</b> | <b>6. The past week</b>
Bitimlaringizni va xatolarni ko'rib chiqing: /jurnal | Просмотрите свои сделки и ошибки: /jurnal | Review your trades and mistakes: /jurnal
🔍 <b>Haftalik saralash</b> | 🔍 <b>Отбор недели</b> | 🔍 <b>Weekly screening</b>
 · narxlar {} yopilishi |  · цены закрытия {} |  · closing prices of {}
⚠️ Yangi narxlar to'liq olinmadi, oxirgi skaner raqamlari ishlatildi. | ⚠️ Новые цены получены не полностью, использованы данные последнего сканера. | ⚠️ Not all new prices were received, the last scan's numbers were used.
🟢 <b>Nomzodlar: {} ta</b> | 🟢 <b>Кандидаты: {}</b> | 🟢 <b>Candidates: {}</b>
Hozir hamma sharti bajarilgan aksiya yo'q. Kutish ham qaror. | Сейчас нет акций, где выполнены все условия. Ждать тоже решение. | No stock meets every condition now. Waiting is a decision too.
🔵 <b>Zonada, tasdiq kutilmoqda: {} ta</b> | 🔵 <b>В зоне, ждём подтверждения: {}</b> | 🔵 <b>In the zone, waiting for confirmation: {}</b>
🟡 <b>Kuzatuvda, kirishga yaqin: {} ta</b> | 🟡 <b>Под наблюдением, близко ко входу: {}</b> | 🟡 <b>Watching, close to entry: {}</b>
: narx {}, kirish {} gacha, stop {}, TP1 {} | : цена {}, вход до {}, стоп {}, TP1 {} | : price {}, entry up to {}, stop {}, TP1 {}
: narx {}, stop {} | : цена {}, стоп {} | : price {}, stop {}
: narx {}, kirish {} | : цена {}, вход {} | : price {}, entry {}
Hammasi: /signal | Все: /signal | All: /signal
Qavsdagi son: kompaniyaning 100 ballik bahosi. Yashil bo'lsa ham darhol olmang: birja ochilganda narx hali zonada bo'lsagina kiring. | Число в скобках: оценка компании из 100. Даже зелёную не покупайте сразу: входите, только если при открытии биржи цена ещё в зоне. | The number in brackets is the company's score out of 100. Even if it is green, do not buy at once: enter only if the price is still in the zone when the market opens.
🪙 Kripto | 🪙 Крипто | 🪙 Crypto
<b>Kripto</b> | <b>Крипто</b> | <b>Crypto</b>
Kripto rejasi: narxlar va kirishlar | Крипто-план: цены и входы | Crypto plan: prices and entries
Kripto xaridini yozish | Записать покупку крипто | Record a crypto purchase
Oxirgi kripto xaridini o'chirish | Удалить последнюю покупку крипто | Delete the last crypto purchase
/kripto: narxlar va keyingi kirishlar · /kripto BTC: 5 ta kirish | /kripto: цены и следующие входы · /kripto BTC: 5 входов | /kripto: prices and next entries · /kripto BTC: 5 entries
/olindi BTC 45000: xaridni yozish · /bekor BTC: oxirgi yozuvni o'chirish | /olindi BTC 45000: записать покупку · /bekor BTC: удалить последнюю запись | /olindi BTC 45000: record a purchase · /bekor BTC: delete the last record
/kripto kapital 2000: kripto uchun ajratilgan summa | /kripto kapital 2000: сумма, выделенная на крипто | /kripto kapital 2000: amount set aside for crypto
crypto_signal.py fayli topilmadi. Uni GitHub'da app.py turgan papkaga yuklang. | Файл crypto_signal.py не найден. Загрузите его на GitHub в папку, где лежит app.py. | The file crypto_signal.py was not found. Upload it on GitHub to the folder with app.py.
✅ Kripto kapitali: {}. Har kirishdagi summa shundan hisoblanadi. | ✅ Капитал для крипто: {}. Сумма каждого входа считается от него. | ✅ Crypto capital: {}. The amount of each entry is based on it.
Kripto buyruqlari: | Команды крипто: | Crypto commands:
/kripto - hozirgi narxlar va keyingi kirishlar | /kripto - текущие цены и следующие входы | /kripto - current prices and next entries
/kripto BTC - bitta aktivning 5 ta kirishi | /kripto BTC - 5 входов одного актива | /kripto BTC - the 5 entries of one asset
/olindi BTC 45000 - shu narxda sotib oldim | /olindi BTC 45000 - купил по этой цене | /olindi BTC 45000 - I bought at this price
/bekor BTC - oxirgi /olindi yozuvini o'chirish | /bekor BTC - удалить последнюю запись /olindi | /bekor BTC - delete the last /olindi record
Binance narxlari hozir olinmadi, birozdan keyin qayta urinib ko'ring. | Сейчас не удалось получить цены Binance, попробуйте чуть позже. | Binance prices are not available now, try again a little later.
Hozirgi narx va keyingi kirish: | Текущая цена и следующий вход: | Current price and next entry:
: narx yo'q | : нет цены | : no price
{} $, 5 ta kirish ham olingan | {} $, все 5 входов сделаны | {} $, all 5 entries taken
 $, {}-kirish {} $ ({}) |  $, вход {}: {} $ ({}) |  $, entry {}: {} $ ({})
yetib keldi | достигнут | reached
, hozir narx olinmadi | , цена сейчас недоступна | , price not available now
, hozir {} $ | , сейчас {} $ | , now {} $
✅ olingan | ✅ куплено | ✅ bought
Har kirishga: | На каждый вход: | Per entry:
{} rejada yo'q. Rejadagilar: {} | {} нет в плане. В плане: {} | {} is not in the plan. In the plan: {}
Aktiv va narxni yozing. Masalan: /olindi BTC 45000 | Напишите актив и цену. Например: /olindi BTC 45000 | Write the asset and the price. Example: /olindi BTC 45000
{} bo'yicha 5 ta kirish ham yozilgan. Xato bo'lsa: /bekor {} | По {} записаны все 5 входов. Если это ошибка: /bekor {} | All 5 entries for {} are recorded. If that is a mistake: /bekor {}
{} hozir {} $. Siz yozgan narx ({} $) juda farq qiladi, tekshirib qayta yozing. | {} сейчас {} $. Ваша цена ({} $) сильно отличается, проверьте и напишите снова. | {} is now {} $. Your price ({} $) is very different, check it and write again.
Bugungi ATR olinmadi, qadam 22-dekabrdagi ATR bilan hisoblandi. | Сегодняшний ATR недоступен, шаг рассчитан по ATR от 22 декабря. | Today's ATR is not available, the step uses the ATR of 22 December.
{} uchun qadam hisoblanmadi, narxni tekshirib qayta yozing. | Шаг для {} не рассчитан, проверьте цену и напишите снова. | The step for {} could not be calculated, check the price and write again.
Yozib qo'ydim: {}, {}-xarid, {} $. | Записал: {}, покупка {}, {} $. | Recorded: {}, purchase {}, {} $.
Keyingi darajalar shu narxdan hisoblandi. | Следующие уровни рассчитаны от этой цены. | The next levels are based on this price.
{} bo'yicha yozilgan xarid yo'q. | По {} нет записанных покупок. | There are no recorded purchases for {}.
Oxirgi yozuv o'chirildi. | Последняя запись удалена. | The last record was deleted.
🔔 Kripto signal | 🔔 Крипто-сигнал | 🔔 Crypto signal
{}: {}-kirish darajasiga tushdi | {}: цена дошла до уровня входа {} | {}: reached entry level {}
Hozir {} $, daraja {} $ | Сейчас {} $, уровень {} $ | Now {} $, level {} $
Rejadagi summa: | Сумма по плану: | Planned amount:
Narx tez tushdi: {}-kirishlar ham o'tib ketdi | Цена упала быстро: входы {} тоже пройдены | The price fell fast: entries {} were passed too
Diqqat: summa {} USDT dan kichik, Binance orderni qabul qilmasligi mumkin | Внимание: сумма меньше {} USDT, Binance может не принять заявку | Note: the amount is below {} USDT, Binance may not accept the order
Diqqat: juda xavfli token, savdosi kam | Внимание: очень рискованный токен, торгов мало | Note: very risky token, low trading volume
Bu reja bo'yicha eslatma, sotib olish qarori sizniki. Olsangiz, yozib qo'ying. Masalan: /olindi | Это напоминание по плану, решение о покупке за вами. Если купите, запишите. Например: /olindi | This is a reminder from the plan, the decision to buy is yours. If you buy, record it. Example: /olindi
{}-kirish: {} $ | вход {}: {} $ | entry {}: {} $
Ticker yoki kompaniya nomini yozsangiz ham tahlil qilaman. Bot buyurtma bermaydi va moliyaviy maslahat emas. | Можно просто написать тикер или название компании, сделаю анализ. Бот не выставляет заявки и не даёт финансовых советов. | You can also just type a ticker or company name. The bot places no orders and gives no financial advice.
Xato haqida xabar berish | Сообщить об ошибке | Report a problem
🐞 Xato haqida yozish | 🐞 Сообщить об ошибке | 🐞 Report a problem
🐞 Nima noto'g'ri ishladi yoki nimani yaxshilash kerak? Bitta xabarda yozing yoki izohi bilan skrinshot yuboring. Xabar bot egasiga boradi. | 🐞 Что сработало неправильно или что улучшить? Напишите одним сообщением или пришлите скриншот с подписью. Сообщение получит владелец бота. | 🐞 What went wrong or what should be better? Write it in one message or send a screenshot with a caption. It goes to the bot owner.
🐞 <b>Xato xabari</b> | 🐞 <b>Сообщение об ошибке</b> | 🐞 <b>Problem report</b>
<i>Javob berish uchun shu xabarga reply qiling.</i> | <i>Чтобы ответить, сделайте reply на это сообщение.</i> | <i>Reply to this message to answer.</i>
🚫 Bloklash | 🚫 Заблокировать | 🚫 Block
✅ Rahmat! Xabaringiz bot egasiga yetdi. | ✅ Спасибо! Сообщение дошло до владельца бота. | ✅ Thank you! Your message reached the bot owner.
Bugun yetarlicha xabar yubordingiz, rahmat. Qolganini ertaga yozing. | Сегодня вы отправили достаточно сообщений, спасибо. Остальное напишите завтра. | You have sent enough messages for today, thank you. Please write the rest tomorrow.
✅ Javobingiz yuborildi. | ✅ Ваш ответ отправлен. | ✅ Your reply was sent.
Javob bormadi: u botni to'xtatgan bo'lishi mumkin. | Ответ не дошёл: возможно, пользователь остановил бота. | The reply was not delivered: they may have stopped the bot.
Ro'yxat, pozitsiya, jurnal, kapital va demo savdoyingiz butunlay o'chadi. Davom etamizmi? | Ваш список, позиции, журнал, капитал и демо-сделки будут удалены полностью. Продолжить? | Your list, positions, journal, capital and demo trades will be deleted for good. Continue?
🗑 Ha, o'chirish | 🗑 Да, удалить | 🗑 Yes, delete
🗑 Ma'lumotlarimni o'chirish | 🗑 Удалить мои данные | 🗑 Delete my data
✅ Hamma ma'lumotingiz o'chirildi. Qaytadan boshlash: /start | ✅ Все ваши данные удалены. Начать заново: /start | ✅ All your data was deleted. Start again: /start
🌐 Bot hammaga ochiq. Mehmon faqat o'z ma'lumotini ko'radi. | 🌐 Бот открыт для всех. Гость видит только свои данные. | 🌐 The bot is open to everyone. A guest sees only their own data.
🔒 Bot yopildi. Endi faqat siz va ruxsat berganlaringiz foydalanadi. | 🔒 Бот закрыт. Теперь им пользуетесь только вы и те, кому вы дали доступ. | 🔒 The bot is closed. Only you and the people you allowed can use it now.
🚫 {} bloklandi. Qaytarish: /ruxsat | 🚫 {} заблокирован. Вернуть: /ruxsat | 🚫 {} is blocked. Undo: /ruxsat
✅ {} blokdan chiqdi. | ✅ {} разблокирован. | ✅ {} is unblocked.
🌐 <b>Bot hammaga ochiq</b> | 🌐 <b>Бот открыт для всех</b> | 🌐 <b>The bot is open to everyone</b>
Mehmonlar: {} ta, eng ko'pi {}. Bugun ular ishlatgan AI: {}/{}. | Гостей: {}, максимум {}. Сегодня они использовали AI: {}/{}. | Guests: {}, at most {}. AI they used today: {}/{}.
Mehmon signal, tahlil va darslarni ko'radi. Sizning pozitsiya, jurnal, kapital, IBKR, kanal va sozlamalaringiz unga ko'rinmaydi. | Гость видит сигналы, анализ и уроки. Ваши позиции, журнал, капитал, IBKR, канал и настройки ему не видны. | A guest sees signals, analysis and lessons. Your positions, journal, capital, IBKR, channel and settings are hidden from them.
🔒 <b>Bot yopiq</b> | 🔒 <b>Бот закрыт</b> | 🔒 <b>The bot is closed</b>
Faqat siz va ruxsat berganlaringiz foydalanadi. | Пользуетесь только вы и те, кому вы дали доступ. | Only you and the people you allowed can use it.
🔒 Botni yopish | 🔒 Закрыть бота | 🔒 Close the bot
🌐 Botni hammaga ochish | 🌐 Открыть бота для всех | 🌐 Open the bot to everyone
👥 Kirish: ochiq yoki yopiq | 👥 Доступ: открыт или закрыт | 👥 Access: open or closed
Blokdan chiqarish: {} | Разблокировать: {} | Unblock: {}
Kutilmagan xato. Bizga yozing: /xato | Неожиданная ошибка. Напишите нам: /xato | Unexpected error. Tell us: /xato
Juda tez yozyapsiz yoki bugungi chegara tugadi. Bir ozdan keyin urinib ko'ring. | Вы пишете слишком часто или сегодняшний лимит исчерпан. Попробуйте чуть позже. | You are writing too fast or today's limit is used up. Try again a little later.
Mehmon uchun chegaraga yetdingiz: 10 ta ogohlantirish, 30 ta pozitsiya, ro'yxatda 60 ta aksiya. Keraksizini o'chiring. | Вы достигли лимита гостя: 10 оповещений, 30 позиций, 60 акций в списке. Удалите лишнее. | You reached the guest limit: 10 alerts, 30 positions, 60 stocks in the list. Remove what you don't need.
Hozir sinov uchun joylar to'lgan. Keyinroq urinib ko'ring. | Сейчас все места для теста заняты. Попробуйте позже. | All test places are taken right now. Try again later.
Bu bo'lim faqat bot egasiga ochiq. | Этот раздел открыт только владельцу бота. | This section is only for the bot owner.
Bugungi AI so'rovlaringiz tugadi (kuniga {} ta, uzun hisobot 3 ta hisoblanadi). Ertaga yana so'rang. | Ваши AI-запросы на сегодня закончились ({} в день, длинный отчёт считается за 3). Спросите завтра. | Your AI requests for today are used up ({} a day, a long report counts as 3). Ask again tomorrow.
Mehmonlar uchun bugungi AI limiti tugadi, ertaga ochiladi. Signal va tahlillar ishlayveradi. | Сегодняшний лимит AI для гостей исчерпан, откроется завтра. Сигналы и анализ работают. | Today's AI limit for guests is used up and reopens tomorrow. Signals and analysis keep working.
AI hozir javob bermayapti, birozdan keyin urinib ko'ring. Signal va tahlillar ishlayveradi. | AI сейчас не отвечает, попробуйте немного позже. Сигналы и анализ работают. | AI is not answering now, try again a little later. Signals and analysis keep working.
⏳ Signallar hisoblanyapti, bir necha daqiqadan keyin qayta bosing. | ⏳ Сигналы рассчитываются, нажмите ещё раз через несколько минут. | ⏳ Signals are being calculated, press again in a few minutes.
Skaner birja kunlari 18:00 da o'zi ishlaydi, natijasi shu yerda chiqadi. | Сканер запускается сам в биржевые дни в 18:00, результат появится здесь. | The scanner runs by itself on trading days at 18:00 and the result appears here.
Ilova hali ochilmagan. Hamma bo'lim shu chatdagi tugmalarda ishlaydi. | Приложение ещё не открыто. Все разделы работают кнопками в этом чате. | The app is not open yet. Every section works through the buttons in this chat.
🧪 Bot sinov rejimida. Ro'yxat va pozitsiyalaringiz boshqalarga ko'rinmaydi. Karta, parol yoki hisob raqamini yozmang. Xato topsangiz, "🐞 Xato haqida yozish" tugmasini bosing. | 🧪 Бот в тестовом режиме. Ваш список и позиции не видны другим. Не пишите номер карты, пароль или номер счёта. Если нашли ошибку, нажмите "🐞 Сообщить об ошибке". | 🧪 The bot is in test mode. Other people cannot see your list and positions. Do not write card, password or account details. If you find a problem, press "🐞 Report a problem".
Ma'lumotlaringiz boshqa foydalanuvchilarga ko'rinmaydi, lekin bot egasining serverida saqlanadi. | Другие пользователи не видят ваши данные, но они хранятся на сервере владельца бота. | Other users cannot see your data, but it is stored on the bot owner's server.
<b>O'z ro'yxatingiz va ogohlantirish</b> | <b>Ваш список и оповещения</b> | <b>Your list and alerts</b>
<b>O'z pozitsiyalaringiz</b> | <b>Ваши позиции</b> | <b>Your positions</b>
/xato: bot xato qilsa yoki taklifingiz bo'lsa, egasiga yozing | /xato: если бот ошибся или есть предложение, напишите владельцу | /xato: if the bot makes a mistake or you have an idea, write to the owner
📊 Kanal natijalari | 📊 Результаты канала | 📊 Channel results
Kanalga hali signal chiqmagan. Birinchisi chiqqach, natijasi shu yerda va har shanba 10:00 da kanalda ko'rinadi. | В канал ещё не выходил ни один сигнал. После первого результат появится здесь и каждую субботу в 10:00 в канале. | No signal has gone to the channel yet. After the first one, results appear here and in the channel every Saturday at 10:00.
📊 <b>TRENDIQ: HAFTALIK HISOBOT</b> | 📊 <b>TRENDIQ: НЕДЕЛЬНЫЙ ОТЧЁТ</b> | 📊 <b>TRENDIQ: WEEKLY REPORT</b>
🆕 Yangi signallar: | 🆕 Новые сигналы: | 🆕 New signals:
📋 Yakunlangan signallar: | 📋 Завершённые сигналы: | 📋 Closed signals:
✅ Foyda bilan: | ✅ С прибылью: | ✅ In profit:
🛑 Stop: | 🛑 Стоп: | 🛑 Stop:
⌛️ Muddati tugagan: | ⌛️ Истёк срок: | ⌛️ Expired:
📈 Natija: | 📈 Результат: | 📈 Result:
⏳ Ochiq signallar: | ⏳ Открытые сигналы: | ⏳ Open signals:
<b>Boshidan beri, {} dan</b> | <b>С самого начала, с {}</b> | <b>Since the start, from {}</b>
1R: kirishdan stopgacha bo'lgan masofa, ya'ni bitta signaldagi rejali xavf. Komissiya va soliq hisobga olinmagan. O'tgan natija kelajakni kafolatlamaydi. | 1R: расстояние от входа до стопа, то есть плановый риск одного сигнала. Комиссии и налоги не учтены. Прошлый результат не гарантирует будущий. | 1R: the distance from entry to stop, the planned risk of one signal. Fees and taxes are not included. Past results do not guarantee future ones.
Hozir tasdiqlangan signal yo'q. Bu odatiy: shartlar qat'iy, signal ko'p kunlarda chiqmaydi. Narx va hajm mos kelganda o'zim xabar beraman. | Сейчас нет подтверждённых сигналов. Это нормально: условия строгие, в большинстве дней сигнала не бывает. Когда цена и объём совпадут, я сообщу. | No confirmed signals right now. That is normal: the rules are strict and most days have none. I will message you when price and volume line up.
f/r: foyda/risk. Kattasi oldinda. | п/р: прибыль/риск. Больший первым. | r/r: reward/risk. Highest first.
f/r: foyda/risk. Kuchlisi oldinda. | п/р: прибыль/риск. Сильные первыми. | r/r: reward/risk. Strongest first.
Ochilganda narx hali zonada bo'lsagina kiring. | Входите, только если при открытии цена ещё в зоне. | Enter only if the price is still in the zone at the open.
⚠️ Qisqa savdo kuni edi: hajm odatdagidan past, belgilar to'liq kunda aniqroq bo'ladi. | ⚠️ Был короткий торговый день: объём ниже обычного, в полный день признаки будут точнее. | ⚠️ It was a short trading day: volume was below normal, the signs will be clearer on a full day.
Kunlik cho'qqi va tublar pasayyapti: trend pastga | Дневные максимумы и минимумы снижаются: тренд вниз | Daily highs and lows are falling: the trend is down
. Farq juda katta: modellar bu kompaniyaga mos kelmasligi mumkin | . Разница очень большая: модели могут не подходить этой компании | . The gap is very large: the models may not suit this company
(hozirgi narxdan) | (от текущей цены) | (from the current price)
(kirish narxidan) | (от цены входа) | (from the entry price)
 · kirish {} · stop {} · TP1 {} · f/r {} |  · вход {} · стоп {} · TP1 {} · п/р {} |  · entry {} · stop {} · TP1 {} · r/r {}
Foyda/risk: | Прибыль/риск: | Reward/risk:
🟢 <b>Narx kirish zonasida, tasdiq bor</b> | 🟢 <b>Цена в зоне входа, есть подтверждение</b> | 🟢 <b>The price is in the entry zone, confirmed</b>
⚠️ Yahoo hozir narx bermayapti, shuning uchun signallar hisoblanmadi. Har 10-15 daqiqada o'zim qayta urinaman. | ⚠️ Yahoo сейчас не отдаёт цены, поэтому сигналы не рассчитаны. Буду пробовать снова каждые 10-15 минут. | ⚠️ Yahoo is not returning prices now, so signals were not calculated. I will retry every 10-15 minutes.
⏳ {} ta kompaniyaning hisoboti hali yuklanmagan, hozir yuklayapman. Signallari 10 tadan qo'shilib boradi, Signallar bo'limida ko'rasiz. | ⏳ Отчёты {} компаний ещё не загружены, загружаю сейчас. Сигналы добавляются по 10, смотрите кнопку 📡 Сигналы. | ⏳ Reports of {} companies are not loaded yet; loading now. Signals are added 10 at a time, see the 📡 Signals button.
✅ Yana {} ta kompaniyaning signali tayyor: /signal | ✅ Готовы сигналы ещё по {} компаниям: /signal | ✅ Signals for {} more companies are ready: /signal
⏳ Signallar tayyorlanyapti: narxlar {}/{}. Boshlanganiga {} daqiqa bo'ldi. Tayyor bo'lgach xabar beraman. | ⏳ Сигналы готовятся: цены {}/{}. Прошло {} мин. Сообщу, когда будет готово. | ⏳ Signals are being prepared: prices {}/{}. {} min so far. I will message you when ready.
⏳ Signallar tayyorlanyapti: narxlar keldi, hisoblanyapti. Boshlanganiga {} daqiqa bo'ldi. Tayyor bo'lgach xabar beraman. | ⏳ Сигналы готовятся: цены получены, идёт расчёт. Прошло {} мин. Сообщу, когда будет готово. | ⏳ Signals are being prepared: prices received, calculating. {} min so far. I will message you when ready.
⏳ Yangi kompaniyalar yuklanyapti: | ⏳ Загружаются новые компании: | ⏳ Loading new companies:
. Birinchi signallar bir necha daqiqada chiqadi. | . Первые сигналы появятся через несколько минут. | . The first signals appear in a few minutes.
Bugun birja yopiq: narx zonaga tushgani haqidagi xabarlar birja ochilgach keladi. | Сегодня биржа закрыта: сообщения о входе цены в зону придут после открытия. | The market is closed today: alerts about prices reaching a zone come once it opens.
✅ Bot yangilandi ({}-versiya). Signallar bir necha daqiqada tayyor bo'ladi. | ✅ Бот обновлён (версия {}). Сигналы будут готовы через несколько минут. | ✅ The bot is updated (version {}). Signals will be ready in a few minutes.
/texnik TEVA: 4 taymfreymli texnik tahlil | /texnik TEVA: технический анализ на 4 таймфреймах | /texnik TEVA: technical analysis on 4 timeframes
4 taymfreymli texnik tahlil | Технический анализ на 4 таймфреймах | Technical analysis on 4 timeframes
Ticker yoki kompaniya nomini yozsangiz ham tahlil qilaman. Grafik skrinshotini yuborsangiz, AI o'qib beradi. Bot buyurtma bermaydi, bitimni IBKR'da o'zingiz qilasiz. | Можно просто написать тикер или название компании. Пришлите скриншот графика, и ИИ его прочитает. Бот не выставляет заявки, сделки вы делаете сами в IBKR. | You can also just type a ticker or a company name. Send a chart screenshot and the AI will read it. The bot places no orders; you trade in IBKR yourself.
Umumiy texnik ball: | Общий технический балл: | Overall technical score:
🗓 Haftalik | 🗓 Недельный | 🗓 Weekly
📅 Kunlik | 📅 Дневной | 📅 Daily
🕓 4 soatlik | 🕓 4-часовой | 🕓 4-hour
🕐 Soatlik | 🕐 Часовой | 🕐 Hourly
<b>Xulosa</b> | <b>Итог</b> | <b>Summary</b>
Narxi kelmadi: | Нет цен: | No prices for:
ko'tariluvchi, ball {}/100 | восходящий, балл {}/100 | uptrend, score {}/100
yon tomonga, ball {}/100 | боковой, балл {}/100 | sideways, score {}/100
tushuvchi, ball {}/100 | нисходящий, балл {}/100 | downtrend, score {}/100
Hajm (oxirgi 5 sham): o'rtachaning {} qismi | Объём (5 последних свечей): {} от среднего | Volume (last 5 candles): {} of average
Bollinger siqilgan: keskin harakat yaqin bo'lishi mumkin | Полосы Боллинджера сжаты: возможно резкое движение | Bollinger squeeze: a sharp move may be near
Shakl: | Фигура: | Pattern:
Sham: | Свеча: | Candle:
yutuvchi yashil sham (bullish engulfing) | бычье поглощение | bullish engulfing
yutuvchi qizil sham (bearish engulfing) | медвежье поглощение | bearish engulfing
to'la yashil sham (marubozu) | зелёный марубозу | green marubozu
to'la qizil sham (marubozu) | красный марубозу | red marubozu
bolg'a (hammer) | молот | hammer
osilgan odam (hanging man) | повешенный | hanging man
yashil harami | зелёная харами | green harami
qizil harami | красная харами | red harami
doji: xaridor va sotuvchi teng | доджи: покупатели и продавцы равны | doji: buyers and sellers are even
teskari bosh va yelka ( | перевёрнутая голова и плечи ( | inverse head and shoulders (
bosh va yelka ( | голова и плечи ( | head and shoulders (
ikki tub ( | двойное дно ( | double bottom (
ikki cho'qqi ( | двойная вершина ( | double top (
tasdiqlangan, {} yorib o'tilgan) | подтверждена, уровень {} пробит) | confirmed, {} broken)
tasdiqlanmagan, hal qiluvchi daraja {}) | не подтверждена, решающий уровень {}) | not confirmed, key level {})
tushuvchi pona, falling wedge (yuqori chizig'i {}) | падающий клин (верхняя линия {}) | falling wedge (upper line {})
ko'tariluvchi pona, rising wedge (pastki chizig'i {}) | восходящий клин (нижняя линия {}) | rising wedge (lower line {})
Hamma taymfreym ko'tariluvchi: trend kuchli, lekin narx tepada bo'lishi mumkin | Все таймфреймы восходящие: тренд сильный, но цена может быть на вершине | All timeframes are up: a strong trend, but the price may be near a top
Hamma taymfreym tushuvchi: xaridga shoshilmang | Все таймфреймы нисходящие: не спешите покупать | All timeframes are down: do not rush to buy
Katta trend yuqoriga, kichigi pastga: bu odatda tuzatish, qo'llab-quvvatlashda kirish izlanadi | Большой тренд вверх, малый вниз: обычно это коррекция, вход ищут у поддержки | Big trend up, small trend down: usually a pullback, look for an entry at support
Katta trend pastga, kichigi yuqoriga: bu vaqtincha qaytish bo'lishi mumkin | Большой тренд вниз, малый вверх: это может быть временный отскок | Big trend down, small trend up: this may be a temporary bounce
Taymfreymlar bir tomonni ko'rsatmayapti: aniq trend yo'q | Таймфреймы расходятся: ясного тренда нет | The timeframes disagree: no clear trend
Kunlik RSI 70 dan yuqori: narx qizigan, tuzatish ehtimoli oshadi | Дневной RSI выше 70: цена перегрета, вероятность коррекции растёт | Daily RSI above 70: overheated, a pullback is more likely
Kunlik RSI 30 dan past: haddan ortiq sotilgan, lekin o'zi kirish signali emas | Дневной RSI ниже 30: перепроданность, но сама по себе это не сигнал входа | Daily RSI below 30: oversold, but not an entry signal by itself
Hajm xaridorlar tomonida: OBV va CMF musbat | Объём на стороне покупателей: OBV и CMF положительны | Volume favours buyers: OBV and CMF are positive
Hajm sotuvchilar tomonida: OBV va CMF manfiy | Объём на стороне продавцов: OBV и CMF отрицательны | Volume favours sellers: OBV and CMF are negative
▲ yaxshi, ▼ yomon tomonda. (3x): narx shu zonadan 3 marta qaytgan. Shakl va shamlarni bot o'zi topadi, xato qilishi mumkin. | ▲ хорошая, ▼ плохая сторона. (3x): цена разворачивалась у зоны 3 раза. Фигуры и свечи бот находит сам и может ошибаться. | ▲ good side, ▼ bad side. (3x): the price turned at this zone 3 times. The bot finds patterns and candles itself and can be wrong.
Yashil qaytish shami | Зелёная свеча разворота | Green reversal candle
RSI pastdan yuqoriga burildi | RSI развернулся вверх | RSI turned up from a low
Xarid hajmi o'rtachadan 20% ko'p | Объём покупок на 20% выше среднего | Buying volume 20% above average
Narx 200 kunlik EMA dan yuqori | Цена выше 200-дневной EMA | Price above the 200-day EMA
Cho'qqi va tublar ko'tarilyapti | Вершины и впадины растут | Highs and lows are rising
Narx qo'llab-quvvatlash yonida (1 ATR ichida) | Цена у поддержки (в пределах 1 ATR) | Price at support (within 1 ATR)
RSI 35-55: sokin tuzatish | RSI 35-55: спокойная коррекция | RSI 35-55: a calm pullback
RSI yaqinda 35 dan past bo'lgan | RSI недавно был ниже 35 | RSI was recently below 35
Narx yangi tub qildi, RSI qilmadi (divergensiya) | Цена обновила минимум, RSI нет (дивергенция) | Price made a new low, RSI did not (divergence)
MACD gistogrammasi o'syapti | Гистограмма MACD растёт | MACD histogram is rising
🟢 Kirish zonasida, tasdiq bor | 🟢 В зоне, подтверждено | 🟢 In the zone, confirmed
🔵 Zonada, tasdiq kutilmoqda | 🔵 В зоне, ждём подтверждения | 🔵 In the zone, awaiting confirmation
🔵 <b>TASDIQ KUTING</b> | 🔵 <b>ЖДИТЕ ПОДТВЕРЖДЕНИЯ</b> | 🔵 <b>WAIT FOR CONFIRMATION</b>
Narx kirish zonasida, lekin qaytish hali tasdiqlanmagan. Kerak: hajm belgisi va yana kamida bittasi. | Цена в зоне входа, но разворот ещё не подтверждён. Нужен признак объёма и ещё хотя бы один. | The price is in the entry zone, but the reversal is not confirmed yet. It needs the volume sign and at least one more.
(zona {}) | (зона {}) | (zone {})
⚠️ AAOIFI bo'yicha dastlab mos deb topilmagan kompaniya bor: {}. Shuning uchun kanalga o'zi chiqmadi. | ⚠️ Есть компания, не прошедшая предварительную проверку AAOIFI: {}. Поэтому пост не вышел в канал сам. | ⚠️ It names a company that did not pass the preliminary AAOIFI screen: {}. So it did not go to the channel by itself.
Bugungi xabarlarda kanal qoidasiga mos (AAOIFI bo'yicha dastlab mos kompaniyalar yoki umumiy bozor) mavzu topilmadi | В новостях дня нет темы, подходящей под правило канала (компании, прошедшие AAOIFI, или рынок в целом) | Today's news has no topic that fits the channel rule (companies passing the AAOIFI screen, or the market in general)
✅ {} ulandi. Birinchi post 5-10 daqiqada o'zi chiqadi. | ✅ {} подключён. Первый пост выйдет сам через 5-10 минут. | ✅ {} is connected. The first post goes out by itself in 5-10 minutes.
✅ {} ulandi. Keyingi post {} da o'zi chiqadi. | ✅ {} подключён. Следующий пост выйдет сам в {}. | ✅ {} is connected. The next post goes out by itself at {}.
🎯 Strategiya: <b>{}</b>, shartlar {}/{} | 🎯 Стратегия: <b>{}</b>, условия {}/{} | 🎯 Strategy: <b>{}</b>, conditions {}/{}
🎯 Strategiya aniq emas ({} shartlari {}) | 🎯 Стратегия неясна (условия {}: {}) | 🎯 No clear strategy ({} conditions {})
Fundamental {}/100 · Texnik {}/100 · Xavf: past | Фундаментал {}/100 · Техника {}/100 · Риск: низкий | Fundamental {}/100 · Technical {}/100 · Risk: low
Fundamental {}/100 · Texnik {}/100 · Xavf: o'rta | Фундаментал {}/100 · Техника {}/100 · Риск: средний | Fundamental {}/100 · Technical {}/100 · Risk: medium
Fundamental {}/100 · Texnik {}/100 · Xavf: yuqori | Фундаментал {}/100 · Техника {}/100 · Риск: высокий | Fundamental {}/100 · Technical {}/100 · Risk: high
Fundamental {}/100 · Texnik {}/100 · Xavf: noma'lum | Фундаментал {}/100 · Техника {}/100 · Риск: неизвестен | Fundamental {}/100 · Technical {}/100 · Risk: unknown
🌤 Bozor xotirjam (VIX {}): odatdagi hajmda ishlash mumkin. | 🌤 Рынок спокоен (VIX {}): можно работать обычным объёмом. | 🌤 The market is calm (VIX {}): normal position sizes are fine.
⛅️ Bozor odatiy holatda (VIX {}). | ⛅️ Рынок в обычном состоянии (VIX {}). | ⛅️ The market is in its usual state (VIX {}).
🌧 Bozor xavotirda (VIX {}): yangi pozitsiyani kichikroq oling. | 🌧 Рынок нервничает (VIX {}): новые позиции берите меньше. | 🌧 The market is nervous (VIX {}): take smaller new positions.
⛈ Bozorda vahima (VIX {}): stoplar tez ishlaydi, shoshilmang. | ⛈ На рынке паника (VIX {}): стопы срабатывают быстро, не спешите. | ⛈ The market is in panic (VIX {}): stops trigger fast, do not rush.
Holat: zonada, tasdiq bor | Статус: в зоне, подтверждено | Status: in the zone, confirmed
Holat: zonada, tasdiq kutilmoqda | Статус: в зоне, ждём подтверждения | Status: in the zone, awaiting confirmation
Holat: kirishga yaqin | Статус: близко ко входу | Status: near entry
Holat: kutish | Статус: ожидание | Status: waiting
<b>Narx kirish zonasiga tushdi</b> | <b>Цена вошла в зону входа</b> | <b>The price reached the entry zone</b>
✅ Tasdiq bor: | ✅ Подтверждение есть: | ✅ Confirmed:
⏳ Hozircha KUTING, tasdiq yo'q ({}). Kelsa, alohida xabar beraman | ⏳ Пока ЖДИТЕ, подтверждения нет ({}). Когда появится, сообщу отдельно | ⏳ WAIT for now, not confirmed ({}). I will message you when it is
✅ <b>Kirish tasdiqlandi</b> | ✅ <b>Вход подтверждён</b> | ✅ <b>Entry confirmed</b>
Bugungi sham yopilguncha o'zgarishi mumkin. Sababi: | До закрытия сегодняшней свечи может измениться. Почему: | It can change before today's candle closes. Why:
Qaysi kompaniya? | Какая компания? | Which company?
📐 4 taymfreym | 📐 4 таймфрейма | 📐 4 timeframes
🧠 Nega shunday? | 🧠 Почему так? | 🧠 Why?
🧾 Savdodan keyingi qadamlar | 🧾 Шаги после сделки | 🧾 After the trade
📡 Signal | 📡 Сигнал | 📡 Signal
📡 Bot hisobi | 📡 Расчёт бота | 📡 Bot's numbers
: nega shunday?</b> | : почему так?</b> | : why?</b>
<b>{} strategiyasi shartlari: {}</b> | <b>Условия стратегии {}: {}</b> | <b>{} strategy conditions: {}</b>
<b>Qaytish tasdig'i</b> (hajm va yana kamida bittasi kerak) | <b>Подтверждение разворота</b> (нужен объём и ещё хотя бы один) | <b>Reversal confirmation</b> (volume and at least one more needed)
: savdodan keyingi qadamlar</b> | : шаги после сделки</b> | : after the trade</b>
<b>1. Hisob-kitob (T+1)</b> | <b>1. Расчёты (T+1)</b> | <b>1. Settlement (T+1)</b>
{} kuni qilingan bitim {} kuni yakunlanadi. | Сделка от {} завершится {}. | A trade made on {} settles on {}.
Naqd hisobda sotuvdan tushgan pul ham shu kuni bo'shaydi. Aksiya to'liq o'tmasdan qayta sotish bo'yicha ulamolar fikri bir xil emas, ehtiyot yo'li: kutish. | На кассовом счёте деньги от продажи освобождаются в тот же день. О перепродаже до завершения расчётов мнения учёных расходятся, осторожнее подождать. | In a cash account, sale proceeds also become free that day. Scholars differ on reselling before settlement; the cautious way is to wait.
<b>2. Himoya</b> | <b>2. Защита</b> | <b>2. Protection</b>
IBKR'da stop va TP buyurtmasini qo'ying, botga ham yozing: | Поставьте стоп и TP в IBKR и запишите их в бота: | Place your stop and TP orders in IBKR and tell the bot too:
stop TP</code> | стоп TP</code> | stop TP</code>
<b>3. Poklash</b> | <b>3. Очищение дохода</b> | <b>3. Purification</b>
Fond hisoboti botda yo'q, poklash foizini fondning o'zidan oling. | Отчёта фонда в боте нет, процент очищения берите у самого фонда. | The bot has no fund reports; get the purification rate from the fund itself.
Holati: | Статус: | Status:
Foiz daromadi bitta aksiyaga yiliga $0.01 dan kam: shu qismini aksiyani ushlagan muddatingizga qarab sadaqa qiling. | Процентный доход на акцию меньше $0.01 в год: отдайте эту часть на благотворительность по сроку владения. | Interest income is under $0.01 per share a year: give that part to charity for the time you held it.
Foiz daromadi bitta aksiyaga yiliga {}: shu qismini aksiyani ushlagan muddatingizga qarab sadaqa qiling. | Процентный доход на акцию в год {}: отдайте эту часть на благотворительность по сроку владения. | Interest income per share a year is {}: give that part to charity for the time you held it.
Foiz daromadi hisobotda alohida ko'rsatilmagan, poklash summasini hisoblab bo'lmadi. | Процентный доход в отчёте отдельно не указан, сумму очищения посчитать нельзя. | The report does not show interest income separately, so the purification amount cannot be calculated.
<b>4. Zakot</b> | <b>4. Закят</b> | <b>4. Zakat</b>
Qayta sotish niyatida olingan aksiya: bozor qiymatining 2.5% i | Акция куплена для перепродажи: 2.5% рыночной стоимости | Shares bought to resell: 2.5% of market value
(bitta aksiyaga {}). | (на акцию {}). | ({} per share).
Uzoq muddatga, dividend uchun olingan: faqat pul, debitorlik va tovar zaxirasidan, taxminan bitta aksiyaga {}. | Куплена надолго, ради дивидендов: только с денег, дебиторки и запасов, примерно {} на акцию. | Held long term for dividends: only on cash, receivables and inventory, about {} per share.
Shart: jami mol nisobga yetgan va bir qamariy yil o'tgan bo'lsin. | Условие: всё имущество достигло нисаба и прошёл лунный год. | Condition: total wealth has reached the nisab and a lunar year has passed.
Hisob taxminiy, fatvo emas. Zakot va poklashni ulamodan aniqlang. | Расчёт приблизительный, это не фетва. Закят и очищение уточните у учёного. | An estimate, not a fatwa. Confirm zakat and purification with a scholar.
🖼 <b>Grafik tahlili (AI)</b> | 🖼 <b>Анализ графика (ИИ)</b> | 🖼 <b>Chart reading (AI)</b>
🖼 <b>Rasm</b> | 🖼 <b>Картинка</b> | 🖼 <b>Picture</b>
AI rasmdan taxminan o'qiydi, darajalarni o'zingiz tekshiring. | ИИ читает картинку приблизительно, уровни проверьте сами. | The AI reads the picture approximately; check the levels yourself.
🟢 AQSH birjasi ochiq, {} da yopiladi. | 🟢 Биржа США открыта, закроется в {}. | 🟢 The US market is open and closes at {}.
🔴 AQSH birjasi yopiq, {} da ochiladi. | 🔴 Биржа США закрыта, откроется {}. | 🔴 The US market is closed and opens {}.
Birinchi post 5-10 daqiqada o'zi chiqadi. | Первый пост выйдет сам через 5-10 минут. | The first post goes out by itself in 5-10 minutes.
Keyingi post {} da o'zi chiqadi. | Следующий пост выйдет сам в {}. | The next post goes out by itself at {}.
Rejim: avtomatik. Kunlik post har kuni {} da kanalga o'zi chiqadi, Fed qarorlari va iqtisodiy ma'lumotlar chiqishi bilan. Manbada topilmagan raqam bo'lsa, sizdan tasdiq kutadi. Tasdiqli rejimga qaytish: /kanal tasdiq | Режим: автоматический. Пост дня выходит в канал сам каждый день в {}, решения ФРС и экономические данные сразу после публикации. Если в посте есть цифра не из источника, жду вашего подтверждения. Вернуть подтверждение: /kanal tasdiq | Mode: automatic. The daily post goes to the channel by itself at {}, Fed decisions and economic data as soon as they are out. If a number is not in the source, I wait for your approval. Back to approval mode: /kanal tasdiq
Signallar: tasdiq kelganda alohida post, kuniga ko'pi bilan 5 ta. Natijasi javob bo'lib, haftalik hisobot shanba 10:00 da chiqadi. Birja kunlari 18:00 da kuzatuvdagi eng kuchli 3 ta aksiya. Kanalga faqat AAOIFI bo'yicha dastlab mos aksiyalar chiqadi, botda esa hammasi keladi. Pozitsiya va summalaringiz kanalga chiqmaydi. | Сигналы: отдельный пост при подтверждении, до 5 в день. Итог приходит ответом, недельный отчёт в субботу в 10:00. В биржевые дни в 18:00 три самые сильные акции под наблюдением. В канал идут только акции, предварительно подходящие по AAOIFI, в боте приходят все. Ваши позиции и суммы в канал не попадают. | Signals: a separate post on confirmation, up to 5 a day. The outcome comes as a reply, the weekly report on Saturday at 10:00. On trading days at 18:00, the 3 strongest stocks to watch. Only stocks that pass the first AAOIFI check go to the channel, the bot shows all. Your positions and amounts never go to the channel.
Signallar kanalga chiqmaydi. | Сигналы в канал не выходят. | Signals do not go to the channel.
📡 Signallarni kanalga chiqarmaslik | 📡 Не публиковать сигналы в канал | 📡 Stop posting signals to the channel
📡 Signallarni kanalga chiqarish | 📡 Публиковать сигналы в канал | 📡 Post signals to the channel
Kanal posti hali tayyor emas: {}. Har 30 daqiqada qayta urinaman. | Пост для канала пока не готов: {}. Пробую снова каждые 30 минут. | The channel post is not ready yet: {}. I will retry every 30 minutes.
🗓 Haftalik va oylik xulosa: yoqish/o'chirish | 🗓 Итоги недели и месяца: вкл/выкл | 🗓 Weekly and monthly review: on/off
Haftalik (shanba 10:00) va oylik (har oyning 1-kuni 08:00) xulosa yoqildi. | Итоги недели (суббота 10:00) и месяца (1-го числа в 08:00) включены. | Weekly (Saturday 10:00) and monthly (the 1st at 08:00) reviews are on.
Haftalik va oylik xulosa o'chirildi. | Итоги недели и месяца выключены. | Weekly and monthly reviews are off.
🗓 <b>Oylik xulosa</b> | 🗓 <b>Итоги месяца</b> | 🗓 <b>Monthly review</b>
🗓 <b>Haftalik xulosa</b> | 🗓 <b>Итоги недели</b> | 🗓 <b>Weekly review</b>
Yopilgan bitimlar: {} ta, foydali {}. | Закрытые сделки: {}, прибыльных {}. | Closed trades: {}, winners {}.
Yopilgan bitim yo'q. | Закрытых сделок нет. | No closed trades.
, ulushi {}% | , доля {}% | , weight {}%
⚠️ Sifat filtridan o'tmayapti, qayta ko'ring: | ⚠️ Не проходят фильтр качества, пересмотрите: | ⚠️ Fail the quality filter, review:
⚠️ Portfelning 25% idan ko'pi bitta aksiyada: | ⚠️ Более 25% портфеля в одной акции: | ⚠️ Over 25% of the portfolio in one stock:
📅 Yaqin hisobotlar: | 📅 Ближайшие отчёты: | 📅 Upcoming reports:
<b>O'zingizga savol</b> | <b>Вопросы себе</b> | <b>Ask yourself</b>
1. Har bir aksiyani bugun ham sotib olarmidim? | 1. Купил бы я каждую акцию сегодня? | 1. Would I buy each stock again today?
2. Qaysi bitimda rejadan chiqdim va nega? | 2. В какой сделке я отошёл от плана и почему? | 2. In which trade did I leave the plan, and why?
3. Kelasi oyga bitta qoida: nimani yaxshilayman? | 3. Одно правило на следующий месяц: что улучшу? | 3. One rule for next month: what will I improve?
1. Bu hafta hamma bitim reja bo'yicha bo'ldimi? | 1. Все ли сделки недели были по плану? | 1. Did every trade this week follow the plan?
2. Stoplar joyidami, narx yaqinlashganmi? | 2. Стопы на месте, близко ли к ним цена? | 2. Are the stops in place, and is the price near them?
3. Kelasi hafta qaysi hisobot va ma'lumotlar kutilyapti? /yangiliklar | 3. Какие отчёты и данные ждём на следующей неделе? /yangiliklar | 3. Which reports and data are due next week? /yangiliklar
📈 Ticker yoki kompaniya nomini yozing, yoki tanlang: | 📈 Напишите тикер или название компании либо выберите: | 📈 Type a ticker or company name, or choose:
{}, kunlik grafik, $ | {}, дневной график, $ | {}, daily chart, $
Kirish zonasi | Зона входа | Entry zone
Hajm | Объём | Volume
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
Bozor, yangiliklar, sevimlilar, portfel, demo savdo va AI bitta oynada. Tugma yozish joyi yonida ham turadi. | Рынок, новости, избранное, портфель, демо-торговля и ИИ в одном окне. Кнопка есть и рядом с полем ввода. | Market, news, favorites, portfolio, demo trading and AI in one window. The button is also next to the message field.
Sevimlilarda {} tagacha aksiya turadi. Keraksizini olib tashlang. | В избранном помещается до {} акций. Уберите лишнее. | Favorites hold up to {} stocks. Remove what you don't need.
Demo hisobda bo'sh pul yetmaydi. Avval biror aksiyani soting. | На демо-счёте не хватает денег. Сначала продайте что-нибудь. | Not enough cash in the demo account. Sell something first.
📅 <b>Ertaga hisobot chiqaradi</b> | 📅 <b>Завтра выходит отчёт</b> | 📅 <b>Earnings tomorrow</b>
Hisobot kuni narx keskin o'zgarishi mumkin. Sana Yahoo taqvimidan, o'zgarishi mumkin. | В день отчёта цена может резко измениться. Дата из календаря Yahoo, она может сдвинуться. | The price can move sharply on earnings day. The date is from the Yahoo calendar and may change.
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
👋 <b>Assalomu alaykum!</b> | 👋 <b>Здравствуйте!</b> | 👋 <b>Hello!</b>
Men TrendIQ, aksiya tahlilida yordamchingizman. Aksiyani kurs darslaridagi 7 darvoza bo'yicha tekshiraman. | Я TrendIQ, ваш помощник в анализе акций. Проверяю акции по 7 критериям из уроков курса. | I'm TrendIQ, your stock analysis assistant. I check stocks against the 7 gates from the course.
Ikki qadamda boshlaymiz: | Начнём с двух шагов: | We start with two steps:
1. Portfelingizning taxminiy hajmini tanlaysiz. | 1. Вы выбираете примерный размер портфеля. | 1. You choose the rough size of your portfolio.
2. Bitta aksiyani aytasiz, men uni tekshirib, natijasini tushuntiraman. | 2. Вы называете одну акцию, а я проверяю её и объясняю результат. | 2. You name one stock, and I check it and explain the result.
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
rentabellik | рентабельность | profitability
sog'lik | здоровье | health
aqlli pul | умные деньги | smart money
texnik | техника | technical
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
☪️ AAOIFI: dastlab mos | ☪️ AAOIFI: предварительно подходит | ☪️ AAOIFI: passes first check
☪️ AAOIFI: tekshirish kerak | ☪️ AAOIFI: нужно проверить | ☪️ AAOIFI: needs checking
☪️ AAOIFI: mos emas | ☪️ AAOIFI: не подходит | ☪️ AAOIFI: does not pass
/signal TEVA: kirish, stop, TP1 va nima uchun · /signal: hamma kompaniyalar | /signal TEVA: вход, стоп, TP1 и почему · /signal: все компании | /signal TEVA: entry, stop, TP1 and why · /signal: all companies
Signallar: kirish, TP1 va sababi | Сигналы: вход, TP1 и причина | Signals: entry, TP1 and the reason
📡 Signallar | 📡 Сигналы | 📡 Signals
<b>Signallar: {} ta kompaniya</b> | <b>Сигналы: компаний {}</b> | <b>Signals: {} companies</b>
Hisoblangan vaqti: {}. Har birja kuni 18:00 da yangilanadi. | Рассчитано: {}. Обновляется каждый торговый день в 18:00. | Calculated: {}. Updated every trading day at 18:00.
Bo'limni tanlang yoki kompaniyani so'rang: | Выберите раздел или спросите о компании: | Pick a section or ask about a company:
Hozir bu bo'limda aksiya yo'q. | Сейчас в этом разделе акций нет. | No stocks in this section right now.
Sababini ko'rish uchun tickerni bosing. | Нажмите тикер, чтобы увидеть причину. | Tap a ticker to see the reason.
📡 Bo'limlar | 📡 Разделы | 📡 Sections
📈 To'liq tahlil | 📈 Полный анализ | 📈 Full analysis
Signallar hisoblanyapti, tayyor bo'lgach xabar beraman. | Сигналы рассчитываются, сообщу, когда будет готово. | Signals are being calculated, I will message you when ready.
🟢 Kirish zonasida | 🟢 В зоне входа | 🟢 In the entry zone
🟡 Kirishga yaqin | 🟡 Близко ко входу | 🟡 Close to entry
⏳ Narx tushishini kutish | ⏳ Ждать снижения цены | ⏳ Waiting for a lower price
⚪️ Hozir signal yo'q | ⚪️ Сейчас нет сигнала | ⚪️ No signal now
🔴 Chetlang | 🔴 Избегать | 🔴 Avoid
🔴 <b>KIRMANG</b> | 🔴 <b>НЕ ВХОДИТЬ</b> | 🔴 <b>DO NOT ENTER</b>
🟢 <b>KIRISH MUMKIN</b> | 🟢 <b>МОЖНО ВХОДИТЬ</b> | 🟢 <b>ENTRY POSSIBLE</b>
🟡 <b>YAQIN, KUTING</b> | 🟡 <b>БЛИЗКО, ЖДИТЕ</b> | 🟡 <b>CLOSE, WAIT</b>
⏳ <b>KUTING</b> | ⏳ <b>ЖДИТЕ</b> | ⏳ <b>WAIT</b>
⚪️ <b>REJA BEKOR</b> | ⚪️ <b>ПЛАН ОТМЕНЁН</b> | ⚪️ <b>PLAN CANCELLED</b>
⚪️ <b>HOZIR SIGNAL YO'Q</b> | ⚪️ <b>СЕЙЧАС НЕТ СИГНАЛА</b> | ⚪️ <b>NO SIGNAL NOW</b>
Narx kirish zonasida: {} dan yuqori, {} gacha. Undan yuqoriga chiqsa, kutish kerak. | Цена в зоне входа: выше {}, до {}. Если поднимется выше, нужно ждать. | The price is in the entry zone: above {}, up to {}. If it goes higher, wait.
Narx {} gacha tushsa kiring. Hozir undan {} yuqori. | Входите, если цена опустится до {}. Сейчас она выше на {}. | Enter if the price drops to {}. It is {} above that now.
Narx stop darajasidan pastga tushgan, keyingi skanerni kuting. | Цена ниже стопа, дождитесь следующего сканера. | The price fell below the stop, wait for the next scan.
Kirish shartlari to'liq bajarilmagan, sababi pastda. | Условия входа выполнены не полностью, причина ниже. | Entry conditions are not fully met, the reason is below.
({} yopilishi) | (закрытие {}) | (close of {})
<b>Reja</b> | <b>План</b> | <b>Plan</b>
<b>Texnik darajalar (signal emas)</b> | <b>Технические уровни (не сигнал)</b> | <b>Technical levels (not a signal)</b>
Kirish: <b>{}</b> | Вход: <b>{}</b> | Entry: <b>{}</b>
Stop: <b>{}</b> | Стоп: <b>{}</b> | Stop: <b>{}</b>
<b>Nima uchun kirish mumkin</b> | <b>Почему можно входить</b> | <b>Why enter</b>
<b>Yaxshi tomoni</b> | <b>Плюсы</b> | <b>Positives</b>
<b>Nima qarshi</b> | <b>Что против</b> | <b>What speaks against</b>
Fond yoki obligatsiya: hisoboti yo'q, signal faqat narx bo'yicha. | Фонд или облигация: отчётности нет, сигнал только по цене. | Fund or note: no financial reports, the signal uses price only.
{}/7 darvoza yashil, ball {}/100 | {}/7 критериев зелёные, балл {}/100 | {}/7 gates green, score {}/100
<i>Avtomatik hisob, moliyaviy maslahat emas.</i> | <i>Автоматический расчёт, не финансовый совет.</i> | <i>Automatic calculation, not financial advice.</i>
Moliyaviy sog'lom: qarz, likvidlik va pul oqimida qizil mezon yo'q | Финансово здорова: по долгу, ликвидности и денежному потоку нет красных показателей | Financially healthy: no red flags in debt, liquidity or cash flow
Moliyaviy sog'liqda qizil mezon bor: | Есть красные показатели финансового здоровья: | Red flags in financial health:
Moliyaviy sog'liqni baholashga ma'lumot yetarli emas | Недостаточно данных для оценки финансового здоровья | Not enough data to judge financial health
Rentabelligi yaxshi | Хорошая рентабельность | Good profitability
Rentabelligi past | Низкая рентабельность | Low profitability
Kompaniya o'syapti | Компания растёт | The company is growing
O'sishi sust | Слабый рост | Weak growth
Tushum o'syapti (yiliga {}), lekin foyda va marja pasaygan | Выручка растёт ({} в год), но прибыль и маржа снизились | Revenue is growing ({} a year), but profit and margin fell
Narx deyarli qimirlamayapti: kompaniya sotib olinayotgan bo'lishi mumkin, signal berilmaydi | Цена почти не движется: возможно, компанию покупают, сигнал не даётся | The price barely moves: the company may be being acquired, no signal is given
Kirish va TP1 orasida tushuvchi trend chizig'i bor: {} | Между входом и TP1 проходит нисходящая линия тренда: {} | A falling trend line lies between entry and TP1: {}
Yahoo hozir to'liq javob bermadi: oxirgi saqlangan hisobot bugungi narx bilan ko'rsatildi | Yahoo сейчас ответил не полностью: показан последний сохранённый отчёт с сегодняшней ценой | Yahoo did not answer in full just now: the last saved report is shown with today's price
Hisobot valyutasi aniqlanmadi: chet el kompaniyasi bo'lsa, baholash raqamlariga tayanmang | Валюта отчёта не определена: если компания иностранная, не полагайтесь на оценку | The report currency is unknown: if the company is foreign, do not rely on the valuation
Xavfi yuqori: xavf bali {}/100, yuqorisi xavfsizroq | Высокий риск: балл {}/100, чем выше, тем безопаснее | High risk: score {}/100, higher is safer
(tushum yiliga {}) | (выручка {} в год) | (revenue {} a year)
Sog'lik darvozasidan o'tmadi | Не пройден критерий здоровья | Failed the health gate
Rentabellik darvozasidan o'tmadi | Не пройден критерий рентабельности | Failed the profitability gate
Sog'lik va rentabellik darvozasidan o'tmadi | Не пройдены критерии здоровья и рентабельности | Failed the health and profitability gates
Modellar bo'yicha arzon: adolatli qiymat {} | По моделям дёшево: справедливая стоимость {} | Cheap by the models: fair value {}
Modellar bo'yicha qimmat | По моделям дорого | Expensive by the models
: adolatli qiymat {} | : справедливая стоимость {} | : fair value {}
. GAAP foyda bir martalik xarajat tufayli past bo'lishi mumkin | . Прибыль GAAP может быть занижена разовыми расходами | . GAAP profit may be low because of one-off costs
Analitiklar o'rtacha maqsadi {} | Средняя цель аналитиков {} | Average analyst target {}
Narx analitiklar maqsadidan yuqori ({}) | Цена выше цели аналитиков ({}) | The price is above the analyst target ({})
Trend ko'tariluvchi: narx 200 kunlik o'rtachadan yuqori | Восходящий тренд: цена выше средней за 200 дней | Uptrend: the price is above its 200-day average
Trend tushuvchi: narx 50 va 200 kunlik o'rtachadan past | Нисходящий тренд: цена ниже средних за 50 и 200 дней | Downtrend: the price is below its 50- and 200-day averages
Haddan ortiq sotilgan (RSI {}): qaytish ehtimoli bor | Перепродана (RSI {}): возможен отскок | Oversold (RSI {}): a rebound is possible
Haddan ortiq sotib olingan (RSI {}) | Перекуплена (RSI {}) | Overbought (RSI {})
Yaqin qo'llab-quvvatlash darajasi yo'q, stop qo'yish qiyin | Нет близкого уровня поддержки, стоп поставить трудно | No support level nearby, so a stop is hard to place
Kirish qo'llab-quvvatlash darajasi {} yonida: foyda/risk {} | Вход рядом с уровнем поддержки {}: прибыль/риск {} | The entry is next to support at {}: reward/risk {}
Foyda/risk {}: 1.5 dan past, TP1 juda yaqin | Прибыль/риск {}: ниже 1.5, TP1 слишком близко | Reward/risk {}: below 1.5, TP1 is too close
Hisobot {} kundan keyin: narx keskin o'zgarishi mumkin | Отчёт через {} дн.: цена может резко измениться | Earnings in {} days: the price may move sharply
Batafsil sababi: | Подробная причина: | Full reason:
Narx kirish darajasiga tushsa, birja vaqtida alohida xabar beraman. Hamma kompaniya bo'yicha kirish, TP1 va sababi: | Если цена дойдёт до входа, сообщу отдельно в часы торгов. Вход, TP1 и причина по всем компаниям: | If the price reaches the entry, I will message you during market hours. Entry, TP1 and reasons for all companies:
/stop TEVA 37.8 41.1: stop va TP qo'yish | /stop TEVA 37.8 41.1: поставить стоп и TP | /stop TEVA 37.8 41.1: set stop and TP
/ibkr: IBKR'dagi pozitsiya va savdolarni o'zi olib keladi | /ibkr: сам загружает позиции и сделки из IBKR | /ibkr: loads positions and trades from IBKR by itself
Pozitsiyaga stop va TP qo'yish | Стоп и TP для позиции | Set stop and TP for a position
IBKR pozitsiya va savdolari | Позиции и сделки IBKR | IBKR positions and trades
Stop qo'yish: | Поставить стоп: | Set a stop:
2. Kanal nomini shu yerga yuboring, masalan: | 2. Пришлите сюда имя канала, например: | 2. Send the channel name here, for example:
👆 Tasdiqlab chiqaraman | 👆 Публиковать после подтверждения | 👆 Publish after I approve
🤖 O'zi chiqsin | 🤖 Публиковать автоматически | 🤖 Publish automatically
📝 Hozir post tayyorlash | 📝 Подготовить пост сейчас | 📝 Prepare a post now
📢 Kanal | 📢 Канал | 📢 Channel
{} IBKR hisobingizdan keladi: sotib olsangiz yoki sotsangiz, bot o'zi yangilaydi. Stop va TP qo'yish: | {} приходит из вашего счёта IBKR: после покупки или продажи бот обновит сам. Поставить стоп и TP: | {} comes from your IBKR account: the bot updates it after you buy or sell. Set a stop and TP:
⚠️ Bu maxfiy token yoki kalitga o'xshaydi, uni saqlamadim. | ⚠️ Похоже на секретный токен или ключ, я его не сохранил. | ⚠️ This looks like a secret token or key. I did not save it.
Xabarni chatdan o'chirdim. | Сообщение из чата удалил. | I deleted the message from the chat.
Xabarni chatdan o'zingiz o'chiring. | Удалите сообщение из чата сами. | Please delete the message from the chat yourself.
Token faqat Railway > Variables bo'limiga yoziladi, chatga emas. | Токен вводится только в Railway > Variables, не в чат. | Tokens go only into Railway > Variables, not into the chat.
Ishonch uchun uni yangisiga almashtiring. | Для надёжности замените его на новый. | To be safe, replace it with a new one.
{} bo'yicha ochiq pozitsiya yo'q. | По {} нет открытой позиции. | No open position in {}.
{} short pozitsiya, bot uning stop darajasini kuzatmaydi. | {}: короткая позиция, за её стопом бот не следит. | {} is a short position, the bot does not watch its stop.
Stop TP dan past bo'lishi kerak. | Стоп должен быть ниже TP. | The stop must be below the TP.
✅ {}: stop {}, TP {}. Narx yetganda xabar beraman. | ✅ {}: стоп {}, TP {}. Сообщу, когда цена дойдёт. | ✅ {}: stop {}, TP {}. I will message you when the price gets there.
Bu faqat botdagi ogohlantirish, IBKR'ga buyurtma qo'yilmadi. | Это только оповещение бота, ордер в IBKR не выставлен. | This is only a bot alert, no order was placed at IBKR.
🏦 IBKR savdolari | 🏦 Сделки IBKR | 🏦 IBKR trades
🏦 IBKR'ni ulash | 🏦 Подключить IBKR | 🏦 Connect IBKR
(faqat o'qish, bot buyurtma bera olmaydi) | (только чтение, бот не может выставлять ордера) | (read-only, the bot cannot place orders)
<b>{}-hisob</b>: {} ta pozitsiya, holat {} | <b>Счёт {}</b>: позиций {}, на {} | <b>Account {}</b>: {} positions, as of {}
Bot kuzatmaydi (opsion, valyuta yoki dollardan boshqa): | Бот не отслеживает (опционы, валюта или не в долларах): | Not tracked by the bot (options, currency or non-dollar):
<b>Oxirgi savdolar</b> | <b>Последние сделки</b> | <b>Latest trades</b>
Savdo topilmadi. | Сделок не найдено. | No trades found.
IBKR bu hisobotni kuniga bir marta, savdo kuni yopilgach yangilaydi. Bugungi savdo ertaga ko'rinadi. | IBKR обновляет этот отчёт раз в день, после закрытия торгов. Сегодняшние сделки появятся завтра. | IBKR updates this report once a day after the close. Today's trades appear tomorrow.
🟢 olindi {} ta, | 🟢 куплено {} шт., | 🟢 bought {} shares,
🔴 sotildi {} ta, | 🔴 продано {} шт., | 🔴 sold {} shares,
, natija {} $ | , результат {} $ | , result {} $
IBKR hisoboti hozir olinyapti, biroz kuting. | Отчёт IBKR уже загружается, подождите немного. | The IBKR report is loading, please wait.
IBKR hisoboti olinyapti, 1-2 daqiqagacha kuting. | Загружаю отчёт IBKR, подождите 1-2 минуты. | Loading the IBKR report, this takes up to 1-2 minutes.
💼 Pozitsiyalar | 💼 Позиции | 💼 Positions
✅ IBKR ulandi. | ✅ IBKR подключён. | ✅ IBKR connected.
<b>IBKR: yangi savdolar</b> | <b>IBKR: новые сделки</b> | <b>IBKR: new trades</b>
va yana {} ta | и ещё {} | and {} more
IBKR tokenining muddati tugagan. IBKR'da yangi token yarating va Railway'dagi IBKR_TOKEN qiymatini almashtiring. | Срок токена IBKR истёк. Создайте новый токен в IBKR и замените значение IBKR_TOKEN в Railway. | The IBKR token has expired. Create a new token at IBKR and replace IBKR_TOKEN in Railway.
IBKR tokeniga IP cheklovi qo'yilgan. IBKR'da tokenni IP maydonini bo'sh qoldirib qayta yarating. | На токен IBKR стоит ограничение по IP. Создайте его заново, оставив поле IP пустым. | The IBKR token has an IP restriction. Create it again with the IP field empty.
IBKR_QUERY raqami noto'g'ri. IBKR'da Flex Queries sahifasidagi Query ID ni tekshiring. | Неверный номер IBKR_QUERY. Проверьте Query ID на странице Flex Queries в IBKR. | IBKR_QUERY is wrong. Check the Query ID on the Flex Queries page at IBKR.
IBKR_TOKEN noto'g'ri. Railway'dagi qiymat to'liq va bo'sh joysiz ko'chirilganini tekshiring. | Неверный IBKR_TOKEN. Проверьте, что значение в Railway скопировано полностью и без пробелов. | IBKR_TOKEN is wrong. Check that the value in Railway was copied in full and without spaces.
IBKR hisoboti XML emas. So'rov sozlamasida Format maydonini XML qiling. | Отчёт IBKR не в XML. Выберите в настройках запроса Format: XML. | The IBKR report is not XML. Set Format to XML in the query settings.
IBKR hisobotida hisob ma'lumoti yo'q. So'rovda hisob tanlanganini tekshiring. | В отчёте IBKR нет данных счёта. Проверьте, выбран ли счёт в запросе. | The IBKR report has no account data. Check that an account is selected in the query.
IBKR hisobotida tannarx yo'q. Open Positions bo'limida Select All ni belgilang. | В отчёте IBKR нет цены покупки. Отметьте Select All в разделе Open Positions. | The IBKR report has no cost price. Tick Select All in the Open Positions section.
IBKR serveri javob bermadi, keyinroq o'zim qayta urinaman. | Сервер IBKR не ответил, позже попробую сам. | The IBKR server did not answer, I will try again later.
IBKR hisobot bermadi (kod {}), keyinroq o'zim qayta urinaman. | IBKR не выдал отчёт (код {}), позже попробую сам. | IBKR returned no report (code {}), I will try again later.
IBKR so'rovida {} bo'limi yo'q. So'rovni tahrirlab, uni qo'shing. | В запросе IBKR нет раздела {}. Отредактируйте запрос и добавьте его. | The IBKR query has no {} section. Edit the query and add it.
🏦 <b>IBKR'ni ulash</b> (faqat o'qish, bir marta, 5 daqiqa) | 🏦 <b>Подключение IBKR</b> (только чтение, один раз, 5 минут) | 🏦 <b>Connect IBKR</b> (read-only, once, 5 minutes)
<b>1. Hisobot yaratish</b> | <b>1. Создать отчёт</b> | <b>1. Create the report</b>
interactivebrokers.com saytiga kiring: Performance &amp; Reports > Flex Queries. Activity Flex Query yonidagi + ni bosing. | Войдите на interactivebrokers.com: Performance &amp; Reports > Flex Queries. Нажмите + рядом с Activity Flex Query. | Log in to interactivebrokers.com: Performance &amp; Reports > Flex Queries. Press + next to Activity Flex Query.
Sections: Open Positions (Summary, Select All) va Trades (Execution, Select All) | Sections: Open Positions (Summary, Select All) и Trades (Execution, Select All) | Sections: Open Positions (Summary, Select All) and Trades (Execution, Select All)
Accounts: ikkala hisobni tanlang | Accounts: выберите оба счёта | Accounts: select both accounts
Continue, keyin Create. Ro'yxatda so'rov yonidagi (i) belgisini bosib, Query ID raqamini yozib oling. | Continue, затем Create. В списке нажмите (i) рядом с запросом и запишите Query ID. | Continue, then Create. In the list press (i) next to the query and note the Query ID.
<b>2. Token</b> | <b>2. Токен</b> | <b>2. Token</b>
Shu sahifadagi Flex Web Service Configuration bo'limida xizmatni yoqing va token yarating. Muddat: 1 year. IP maydonini bo'sh qoldiring. | На той же странице в разделе Flex Web Service Configuration включите сервис и создайте токен. Срок: 1 year. Поле IP оставьте пустым. | On the same page, in Flex Web Service Configuration, turn the service on and create a token. Expiry: 1 year. Leave the IP field empty.
Bot xizmati > Variables bo'limiga ikkita o'zgaruvchi qo'shing: | Сервис бота > Variables, добавьте две переменные: | Bot service > Variables, add two variables:
IBKR_TOKEN: token | IBKR_TOKEN: токен | IBKR_TOKEN: the token
Keyin Deploy ni bosing. | Затем нажмите Deploy. | Then press Deploy.
⚠️ Tokenni hech qayerga, shu chatga ham yubormang. U faqat Railway'ga yoziladi. | ⚠️ Никуда не отправляйте токен, даже в этот чат. Он вводится только в Railway. | ⚠️ Do not send the token anywhere, not even to this chat. It goes only into Railway.
Ikkinchi hisobingiz alohida login bilan ochilsa, xuddi shu ishni o'sha loginda qiling va IBKR_QUERY2, IBKR_TOKEN2 nomi bilan qo'shing. | Если второй счёт под отдельным логином, сделайте то же самое там и добавьте как IBKR_QUERY2, IBKR_TOKEN2. | If your second account has its own login, do the same there and add them as IBKR_QUERY2 and IBKR_TOKEN2.
☪️ Halollik (AAOIFI): | ☪️ Халяль (AAOIFI): | ☪️ Halal (AAOIFI):
<b>dastlab mos</b> | <b>предварительно подходит</b> | <b>passes first check</b>
<b>tekshirish kerak</b> | <b>нужно проверить</b> | <b>needs checking</b>
<b>mos emas</b> | <b>не подходит</b> | <b>does not pass</b>
Foizli qarz: kapitalizatsiyaning {} qismi, chegara 30%. Yillik hisobotda esa {}, raqamlar bir-biriga mos emas | Процентный долг: {} капитализации, предел 30%. Но в годовом отчёте {}, цифры не сходятся | Interest-bearing debt: {} of market cap, limit 30%. The annual report shows {}, the figures do not match
Foizli qarz: kapitalizatsiyaning {} qismi, chegara 30% | Процентный долг: {} капитализации, предел 30% | Interest-bearing debt: {} of market cap, limit 30%
. O'rtacha kapitalizatsiya bo'yicha {}, ya'ni chegara atrofida | . По средней капитализации {}, то есть около предела | . On average market cap it is {}, so close to the limit
. Ijara majburiyatisiz chegaradan past | . Без арендных обязательств ниже предела | . Below the limit without lease obligations
Foizli qarz: ma'lumot yo'q | Процентный долг: нет данных | Interest-bearing debt: no data
Foizli omonat: ma'lumot yo'q | Процентные вклады: нет данных | Interest-bearing deposits: no data
Foizli omonat: pul va qog'ozlar jami {}, chegara 30% | Процентные вклады: деньги и бумаги всего {}, предел 30% | Interest-bearing deposits: cash and securities total {}, limit 30%
. Qancha qismi foizli ekani ko'rsatilmagan | . Какая часть под процент, не раскрыто | . How much of it earns interest is not disclosed
Foiz daromadi: tushum yo'q, ulushini hisoblab bo'lmaydi | Процентный доход: выручки нет, долю не посчитать | Interest income: no revenue, so no share can be worked out
Foiz daromadi: tushumning {} qismi, chegara 5% | Процентный доход: {} выручки, предел 5% | Interest income: {} of revenue, limit 5%
Foiz daromadi: ma'lumot yo'q | Процентный доход: нет данных | Interest income: no data
Foiz daromadi: hisobotda alohida yo'q, taxminan ko'pi bilan {}, chegara 5% | Процентный доход: отдельно не указан, примерно не больше {}, предел 5% | Interest income: not reported separately, roughly {} at most, limit 5%
Soha: {}. Asosiy faoliyati foiz, sug'urta, alkogol, tamaki yoki qimor bilan bog'liq | Отрасль: {}. Основной бизнес связан с процентами, страхованием, алкоголем, табаком или азартными играми | Industry: {}. Core business is tied to interest, insurance, alcohol, tobacco or gambling
Soha: {}. Daromadida taqiqlangan qism bo'lishi mumkin, hisobotini tekshiring | Отрасль: {}. В доходах может быть запретная часть, проверьте отчёт | Industry: {}. Part of its income may be prohibited, check the report
Faoliyati: {}. Daromadida taqiqlangan qism bo'lishi mumkin, hisobotini tekshiring | Деятельность: {}. В доходах может быть запретная часть, проверьте отчёт | Business: {}. Part of its income may be prohibited, check the report
qimor kompaniyalari uchun ma'lumot xizmati | данные для букмекеров | data services for betting companies
mijozlar pulidan foiz daromadi | процентный доход на деньги клиентов | interest earned on client funds
mehmonxona va kazinolar uchun dasturlar | программы для гостиниц и казино | software for hotels and casinos
mehmonxona va dam olish joylari | гостиницы и курорты | hotels and resorts
alkogolli ichimliklar ham sotadi | продаёт и алкогольные напитки | also sells alcoholic drinks
asbob xaridorlariga kredit berish | кредиты покупателям инструмента | loans to tool buyers
uskunalarni kreditga berish | финансирование оборудования | equipment financing
bank xizmatlari va qarz berish | банковские услуги и займы | banking services and lending
kichik biznesga kredit berish | кредиты малому бизнесу | small business loans
mijoz omonatlaridan foiz daromadi | процентный доход со вкладов клиентов | interest earned on customer deposits
do'konlarida alkogol va tamaki sotiladi | в магазинах продаются алкоголь и табак | its stores sell alcohol and tobacco
kino, musiqa va o'yinlar | кино, музыка и игры | films, music and games
avtokreditlar | автокредиты | car loans
o'yin va reklama tarmog'i | игровая и рекламная сеть | gaming and ad network
savdogarlarga avans va kreditlar | авансы и кредиты продавцам | merchant advances and loans
asosan bitcoin va qarz | в основном биткоин и долг | mostly bitcoin and debt
bank va kreditlar | банк и кредиты | banking and loans
mudofaa buyurtmalari | оборонные заказы | defence contracts
mudofaa va davlat buyurtmalari | оборонные и государственные заказы | defence and government contracts
harbiy texnika | военная техника | military vehicles
xarid kreditlari va o'yinlar | кредиты на покупки и игры | store credit and games
banklar uchun dasturlar | программы для банков | software for banks
banklar uchun kredit dasturlari | кредитные программы для банков | loan software for banks
sug'urta kompaniyalari uchun dasturlar | программы для страховых компаний | software for insurers
tanishuv ilovasi | приложение для знакомств | dating app
kruiz kemalari va kurortlardagi xizmatlar | услуги на круизных лайнерах и курортах | services on cruise ships and at resorts
aeroportlardagi mehmonxona va do'konlar | гостиницы и магазины в аэропортах | hotels and shops at airports
uy xaridorlariga kredit va sug'urta | кредиты и страхование для покупателей домов | loans and insurance for home buyers
uy xaridorlari va dilerlarga kredit | кредиты покупателям домов и дилерам | loans to home buyers and dealers
hamkor kompaniyalarga kredit berish | кредиты компаниям-партнёрам | loans to partner companies
ijarachilar uchun sug'urta xizmati | страхование для арендаторов | insurance for renters
uy jihozlari uchun sug'urtaga o'xshash kafolat | гарантия на домашнюю технику, похожая на страхование | home warranties similar to insurance
sug'urta kompaniyalari uchun xizmatlar | услуги для страховых компаний | services for insurers
pul o'tkazmasi mijozlariga avans | авансы клиентам денежных переводов | advances to money transfer customers
reklama tarmog'i | рекламная сеть | ad network
sug'urta va kredit kompaniyalari uchun reklama | реклама для страховых и кредитных компаний | advertising for insurers and lenders
alkogolli shokoladlar ham sotadi | продаёт и шоколад с алкоголем | also sells chocolate with alcohol
qarz beruvchilar uchun kredit tarixi xizmati | кредитные истории для кредиторов | credit data for lenders
o'yinlar va multfilmlar | игры и мультфильмы | games and animation
kannabis | каннабис | cannabis
kriptovalyuta qazish uskunalari | оборудование для майнинга криптовалют | cryptocurrency mining equipment
mahsulotlarida jelatin bo'lishi mumkin | в продуктах может быть желатин | its products may contain gelatin
Soha: {}. Taqiqlangan sohalar ro'yxatida emas | Отрасль: {}. Не входит в список запретных | Industry: {}. Not on the prohibited list
Soha: ma'lumot yo'q | Отрасль: нет данных | Industry: no data
Soha va moliyaviy nisbatlar chegarada | Отрасль и финансовые показатели в пределах нормы | Industry and financial ratios are within limits
Poklash: 1 aksiyaga yiliga {} (faqat foiz daromadi bo'yicha) | Очищение: {} на акцию в год (только по процентному доходу) | Purification: {} per share a year (interest income only)
Foizdan boshqa harom daromad ulushi ochiq ma'lumotda yo'q, Musaffa yoki ulamo orqali tasdiqlang. | Доля иного запретного дохода в открытых данных не раскрыта, подтвердите в Musaffa или у учёного. | The share of other impure income is not in public data. Confirm with Musaffa or a scholar.
☪️ Musaffa'da tekshirish | ☪️ Проверить в Musaffa | ☪️ Check on Musaffa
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
AI yoqilmagan. Railway'da Variables bo'limiga GEMINI_API_KEY yoki DEEPSEEK_API_KEY kalitini qo'shing | ИИ не включён. Добавьте в Railway, раздел Variables, ключ GEMINI_API_KEY или DEEPSEEK_API_KEY | AI is off. Add GEMINI_API_KEY or DEEPSEEK_API_KEY in Railway under Variables
DeepSeek so'rovni qabul qilmadi ({}): | DeepSeek отклонил запрос ({}): | DeepSeek rejected the request ({}):
DeepSeek'ga ulanib bo'lmadi yoki javob juda kechikdi, birozdan keyin urinib ko'ring | Нет связи с DeepSeek или ответ слишком долгий, попробуйте позже | Could not reach DeepSeek or it took too long, try again later
DeepSeek kaliti noto'g'ri. platform.deepseek.com > API keys bo'limida yangi kalit oling (sk- bilan boshlanadi) va Railway'da DEEPSEEK_API_KEY ga qo'ying | Ключ DeepSeek неверный. Создайте новый ключ на platform.deepseek.com > API keys (начинается с sk-) и вставьте в DEEPSEEK_API_KEY в Railway | The DeepSeek key is wrong. Create a new key at platform.deepseek.com > API keys (it starts with sk-) and put it in DEEPSEEK_API_KEY in Railway
DeepSeek balansi tugagan. platform.deepseek.com > Top up bo'limida to'ldiring | Баланс DeepSeek исчерпан. Пополните его на platform.deepseek.com > Top up | The DeepSeek balance is used up. Top it up at platform.deepseek.com > Top up
DeepSeek so'rovlari ko'payib ketdi, 1-2 daqiqadan keyin urinib ko'ring | Слишком много запросов к DeepSeek, попробуйте через 1-2 минуты | Too many DeepSeek requests, try again in 1-2 minutes
DeepSeek serveri hozir band, bir necha daqiqadan keyin urinib ko'ring | Сервер DeepSeek занят, попробуйте через несколько минут | The DeepSeek server is busy, try again in a few minutes
DeepSeek bu savolga javob bermadi, boshqacharoq so'rab ko'ring | DeepSeek не ответил на этот вопрос, спросите иначе | DeepSeek did not answer this question, try rephrasing it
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
7 kunlik boshlovchi rejasi | 7-дневный план для начинающих | 7-day plan for beginners
Do'st taklif qilish va sovg'a darslar | Приглашение друзей и уроки в подарок | Invite friends and get gift lessons
Do'st taklif qilish | Пригласить друга | Invite a friend
do'st taklif qilish | приглашение друзей | invite friends
do'st taklif qilish havolasi | ссылка-приглашение для друзей | friend invite link
Savdolarimdagi takrorlanadigan xatolar | Повторяющиеся ошибки в моих сделках | Repeated mistakes in my trades
savdolardagi takrorlanadigan xatolar | повторяющиеся ошибки в сделках | repeated mistakes in trades
savdolarda takrorlanayotgan xatolar | повторяющиеся ошибки в сделках | repeated mistakes in trades
Dividend taqvimi | Календарь дивидендов | Dividend calendar
dividend kunlari va taxminiy summasi | даты и примерная сумма дивидендов | dividend dates and approximate amounts
dividend kunlari va summasi | даты и сумма дивидендов | dividend dates and amounts
Instagram uchun rasm | Картинка для Instagram | Picture for Instagram
kanal postidan Instagram uchun rasm | картинка для Instagram из поста канала | a picture for Instagram from a channel post
7 kunlik reja | План на 7 дней | 7-day plan
Savdo xatolari | Ошибки в сделках | Trading mistakes
💵 Dividendlar | 💵 Дивиденды | 💵 Dividends
🧠 Takrorlanayotgan xatolarim | 🧠 Мои повторяющиеся ошибки | 🧠 My repeated mistakes
🚀 Yangi boshlovchiman: 7 kunlik reja | 🚀 Я новичок: план на 7 дней | 🚀 I'm a beginner: 7-day plan
Instagram uchun rasm tayyor | Картинка для Instagram готова | The picture for Instagram is ready
{} ta rasm: karusel qilib, shu tartibda yuklang. | Картинок: {}. Загрузите их каруселью в этом порядке. | {} pictures: upload them as a carousel in this order.
📋 Izoh, bosib nusxalang: | 📋 Подпись, нажмите, чтобы скопировать: | 📋 Caption, tap to copy:
🖼 Rasmni o'chirib qo'yish | 🖼 Отключить картинки | 🖼 Turn pictures off
✅ Logotip olib tashlandi, rasmda faqat TrendIQ yozuvi qoladi. | ✅ Логотип убран, на картинке останется только надпись TrendIQ. | ✅ Logo removed, only the TrendIQ name stays on the picture.
Kanalga post chiqqanda rasmi va tayyor izohi sizga ham keladi. | Когда в канале выходит пост, вам приходят картинка и готовая подпись. | When a post goes to the channel, you also get its picture and a ready caption.
Rasm o'chirilgan: kanal postidan keyin o'zi kelmaydi. | Картинки отключены: после поста в канале они сами не приходят. | Pictures are off: they do not come by themselves after a channel post.
O'z matningizdan: <code>/rasm Sarlavha</code>, keyingi qatordan matnni yozing. | Из своего текста: <code>/rasm Sarlavha</code>, со следующей строки напишите текст. | From your own text: <code>/rasm Sarlavha</code>, then write the text from the next line.
Logotip: rasmini <b>logo</b> degan izoh bilan shu yerga yuboring. Hozir: | Логотип: отправьте сюда его картинку с подписью <b>logo</b>. Сейчас: | Logo: send its picture here with the caption <b>logo</b>. Now:
qo'yilgan. Olib tashlash: | установлен. Убрать: | set. Remove:
yo'q, faqat TrendIQ yozuvi. | нет, только надпись TrendIQ. | none, only the TrendIQ name.
🖼 Oxirgi postdan rasm | 🖼 Картинка из последнего поста | 🖼 Picture from the last post
🖼 Instagram rasmi: o'chirish | 🖼 Картинка для Instagram: отключить | 🖼 Instagram picture: turn off
🖼 Instagram rasmi: yoqish | 🖼 Картинка для Instagram: включить | 🖼 Instagram picture: turn on
🖼 Instagram rasmi yoqildi: har kanal postidan keyin keladi. | 🖼 Картинки для Instagram включены: приходят после каждого поста в канале. | 🖼 Instagram pictures are on: they come after every channel post.
🖼 Instagram rasmi o'chirildi. Kerak bo'lganda: | 🖼 Картинки для Instagram отключены. Когда понадобится: | 🖼 Instagram pictures are off. When you need one:
Bu fayldan rasm ochilmadi. PNG yoki JPG yuboring. | Не удалось открыть картинку из этого файла. Отправьте PNG или JPG. | Could not open a picture from this file. Send a PNG or JPG.
✅ Logotip saqlandi. Ko'rinishi: /rasm Namuna | ✅ Логотип сохранён. Посмотреть: /rasm Test | ✅ Logo saved. See how it looks: /rasm Test
🎁 Bot hozir yopiq, shuning uchun taklif havolasi ishlamaydi. | 🎁 Бот сейчас закрыт, поэтому ссылка-приглашение не работает. | 🎁 The bot is closed now, so the invite link does not work.
Ochish: /ruxsat | Открыть: /ruxsat | Open it: /ruxsat
Do'stlaringizni taklif qiling | Пригласите друзей | Invite your friends
Sizning havolangiz: | Ваша ссылка: | Your link:
Havola bilan kirganlar: | Пришли по ссылке: | Came by your link:
Botdan foydalana boshlaganlar: | Начали пользоваться ботом: | Started using the bot:
Bu havolani kanal va Instagram'ga ham qo'ysangiz bo'ladi: nechta odam kelgani ko'rinadi. | Эту ссылку можно поставить и в канал, и в Instagram: будет видно, сколько человек пришло. | You can put this link in the channel and on Instagram too: you will see how many people came.
Eng ko'p taklif qilganlar | Больше всех пригласили | Top inviters
{} faol, {} kirgan | {} активных, {} пришло | {} active, {} came
Botdan foydalana boshlagan har bir do'stingiz uchun bitta sovg'a dars ochiladi, jami {} ta. | За каждого друга, который начал пользоваться ботом, открывается один урок в подарок, всего {}. | One gift lesson opens for every friend who starts using the bot, {} in total.
Ismingiz va natijangiz bot egasiga ko'rinadi, do'stlaringizning ismi esa sizga ko'rinmaydi. | Ваше имя и результат видит владелец бота, а имена друзей вам не показываются. | The bot's owner sees your name and result; your friends' names are not shown to you.
📤 Do'stga yuborish | 📤 Отправить другу | 📤 Send to a friend
Aksiyalarni tekshirish va investitsiyani o'rganish uchun bepul bot: | Бесплатный бот для проверки акций и изучения инвестиций: | A free bot to check stocks and learn investing:
🔒 Bu dars {} ta do'stingiz botdan foydalana boshlagach ochiladi. Hozir: {}. Havolangiz: /taklif | 🔒 Урок откроется, когда ботом начнут пользоваться ваши друзья, нужно: {}. Сейчас: {}. Ваша ссылка: /taklif | 🔒 This lesson opens once {} of your friends use the bot. Now: {}. Your link: /taklif
🎉 Havolangiz bilan kelgan odam botdan foydalana boshladi. Jami: {}. Batafsil: /taklif | 🎉 Человек, пришедший по вашей ссылке, начал пользоваться ботом. Всего: {}. Подробнее: /taklif | 🎉 Someone who came by your link started using the bot. Total: {}. Details: /taklif
🎉 Do'stingiz botdan foydalana boshladi. Jami: {}. | 🎉 Ваш друг начал пользоваться ботом. Всего: {}. | 🎉 Your friend started using the bot. Total: {}.
Sizga yangi dars ochildi: | Вам открыт новый урок: | A new lesson is open for you:
Rahmat! | Спасибо! | Thank you!
{}-kun / 7: | День {} из 7: | Day {} of 7:
Investor kabi o'ylash | Думать как инвестор | Thinking like an investor
Hisobotni o'qish | Чтение отчётности | Reading the reports
Kompaniya sog'ligi | Здоровье компании | Company health
Foydasi haqiqiymi | Настоящая ли прибыль | Is the profit real
O'sish sifati | Качество роста | Quality of growth
Qiymat va narx | Стоимость и цена | Value and price
Xavf va ulushlar | Риск и доли | Risk and position sizes
📖 Dars: {}-dars, 5-10 daqiqa | 📖 Урок: № {}, 5-10 минут | 📖 Lesson: No. {}, 5-10 minutes
Test: 5 ta savol | Тест: 5 вопросов | Test: 5 questions
, eng yaxshi ball {} | , лучший балл {} | , best score {}
Mashq: | Упражнение: | Exercise:
Demo savdo o'yin puli bilan, haqiqiy buyurtma berilmaydi. | Демо-торговля на игровые деньги, настоящие заявки не отправляются. | Demo trading uses play money, no real orders are sent.
Demo savdoda bitta aksiyani 3% ga oling. Avval nega aynan shu kompaniya ekanini bir gapda yozib qo'ying. | Купите в демо-торговле одну акцию на 3%. Сначала запишите одним предложением, почему именно эту компанию. | Buy one stock for 3% in demo trading. First write down in one sentence why this company.
Demo hisobga boshqa kompaniyani qo'shing. Tanlashdan oldin /tahlil bilan hisobotidagi raqamlarni ko'ring. | Добавьте на демо-счёт другую компанию. Перед выбором посмотрите цифры её отчётности через /tahlil. | Add another company to the demo account. Before choosing, look at its report numbers with /tahlil.
Demo hisobdagi har bir aksiyani /tahlil bilan tekshiring. Sog'lik qizil bo'lsa, uni demo hisobda soting. | Проверьте каждую акцию на демо-счёте через /tahlil. Если здоровье красное, продайте её на демо-счёте. | Check every stock in the demo account with /tahlil. If its health is red, sell it in the demo account.
Demo hisobda bitta aksiyani soting va natijasini ko'ring. Foyda ham, zarar ham shu mashqda bepul. | Продайте одну акцию на демо-счёте и посмотрите результат. И прибыль, и убыток здесь бесплатны. | Sell one stock in the demo account and look at the result. Both profit and loss are free here.
/solishtir bilan ikki kompaniyani solishtiring va yaxshirog'ini demo hisobda 3% ga oling. | Сравните две компании через /solishtir и купите лучшую на демо-счёте на 3%. | Compare two companies with /solishtir and buy the better one for 3% in the demo account.
Demo hisobdagi bitta aksiyaning narxini /tahlil dagi model qiymati bilan solishtiring. Qimmat chiqsa, nega ushlab turganingizni yozing. | Сравните цену одной акции на демо-счёте с модельной стоимостью в /tahlil. Если дорого, запишите, почему держите её. | Compare the price of one stock in the demo account with the model value in /tahlil. If it is expensive, write down why you hold it.
Demo portfelni tartibga keltiring: kamida 2 ta aksiya bo'lsin, birortasi 10% dan oshmasin. | Приведите демо-портфель в порядок: минимум 2 акции, ни одна не больше 10%. | Tidy up the demo portfolio: at least 2 stocks, none above 10%.
✅ Mashqni bajardim | ✅ Упражнение сделано | ✅ I did the exercise
📖 Dars | 📖 Урок | 📖 Lesson
📝 Test | 📝 Тест | 📝 Test
⏹ Rejani to'xtatish | ⏹ Остановить план | ⏹ Stop the plan
7 kunlik reja tugadi | План на 7 дней завершён | The 7-day plan is finished
Testlar: {} | Тесты: {} | Tests: {}
Mashqlar: {} | Упражнения: {} | Exercises: {}
Keyingi qadamlar: | Следующие шаги: | Next steps:
Qolgan ikki dars: 7 va 9, | Оставшиеся два урока: 7 и 9, | The two remaining lessons: 7 and 9,
Maqsad va oylik summa: | Цель и сумма в месяц: | Goal and monthly amount:
Demo hisobda kamida bir oy mashq qiling, haqiqiy pulga shoshilmang. | Потренируйтесь на демо-счёте хотя бы месяц, не спешите с настоящими деньгами. | Practise in the demo account for at least a month, do not rush into real money.
Keyingi kun topshirig'i ertaga 10:00 dan keyin keladi. | Задание следующего дня придёт завтра после 10:00. | The next day's task comes tomorrow after 10:00.
Keyingi kunlar har kuni 10:00 dan keyin keladi. | Следующие дни приходят ежедневно после 10:00. | The next days come daily after 10:00.
⏸ Rejangiz {}-kunda to'xtab turibdi. | ⏸ Ваш план остановлен, день {}. | ⏸ Your plan is paused at day {}.
Har kuni bitta qisqa dars, 5 savollik test va demo savdoda bitta mashq. Kuniga 15-20 daqiqa, bepul. | Каждый день один короткий урок, тест из 5 вопросов и одно упражнение в демо-торговле. 15-20 минут в день, бесплатно. | One short lesson, a 5-question test and one demo trading exercise every day. 15-20 minutes a day, free.
{}-kun: | День {}: | Day {}:
🚀 Boshlash | 🚀 Начать | 🚀 Start
▶️ Davom ettirish | ▶️ Продолжить | ▶️ Continue
🔄 Qaytadan | 🔄 Заново | 🔄 Start over
⏹ Reja to'xtatildi, endi topshiriq kelmaydi. | ⏹ План остановлен, задания больше не приходят. | ⏹ The plan is stopped, no more tasks will come.
Hali bajarilmagan. | Ещё не выполнено. | Not done yet.
Demo hisobda hali xarid yo'q. | На демо-счёте ещё нет покупок. | There are no purchases in the demo account yet.
Demo hisobda ikki xil aksiya olingan bo'lishi kerak. | На демо-счёте должны быть куплены две разные акции. | Two different stocks must be bought in the demo account.
Demo hisobda hali sotilgan aksiya yo'q. | На демо-счёте ещё нет проданных акций. | No stock has been sold in the demo account yet.
Demo hisobda jami uchta xarid bo'lishi kerak. | На демо-счёте должно быть всего три покупки. | There must be three purchases in total in the demo account.
Demo hisobda kamida 2 ta aksiya bo'lsin va birortasi 10% dan oshmasin. | На демо-счёте должно быть минимум 2 акции, и ни одна не больше 10%. | The demo account must hold at least 2 stocks, none above 10%.
✅ {}-kun mashqi bajarildi. Mashqlar: {} | ✅ Упражнение дня {} выполнено. Упражнения: {} | ✅ Day {} exercise is done. Exercises: {}
7 kunlik reja: {} kishi boshlagan, {} kishi tugatgan | План на 7 дней: начали {}, закончили {} | 7-day plan: {} started, {} finished
Taklif havolasi bilan: {} kishi kirgan, {} kishi faol. | По приглашениям: пришли {}, активны {}. | By invite links: {} came, {} active.
⏸ Ikki kundan beri dars va mashqqa vaqt bo'lmadi, shuning uchun rejani to'xtatib turaman. Tayyor bo'lsangiz, shu joyidan davom etamiz. | ⏸ Два дня не было времени на урок и упражнение, поэтому ставлю план на паузу. Когда будете готовы, продолжим с этого места. | ⏸ There was no time for the lesson and exercise for two days, so I am pausing the plan. When you are ready, we will go on from here.
Takrorlanayotgan xatolar | Повторяющиеся ошибки | Repeated mistakes
Oxirgi 6 oyda yopilgan savdo {} ta. Xulosa uchun kamida {} ta kerak. | Закрытых сделок за последние 6 месяцев: {}. Для выводов нужно минимум {}. | Closed trades in the last 6 months: {}. At least {} are needed for conclusions.
Savdolarni yozib boring: | Записывайте сделки: | Record your trades:
, yopganda /yop | , при закрытии /yop | , when closing /yop
IBKR ulangan bo'lsa, ular o'zi tushadi. | Если подключён IBKR, они попадают сами. | If IBKR is connected, they come in by themselves.
Oxirgi 6 oy: {} ta yopilgan savdo, natija | Последние 6 месяцев: закрытых сделок {}, результат | Last 6 months: {} closed trades, result
Stop yozilmagan | Стоп не записан | No stop recorded
{} ta savdoda botga stop yozilmagan ({} tadan). | В боте не записан стоп: {} сделок из {}. | No stop recorded in the bot in {} trades out of {}.
Kirishdan oldin stopni belgilang va /stop bilan yozing. IBKR'da stop qo'ygan bo'lsangiz ham, botga yozing: aks holda bot uni ko'rmaydi. | Определите стоп до входа и запишите его через /stop. Даже если стоп стоит в IBKR, запишите его в бот: иначе бот его не видит. | Set the stop before entering and record it with /stop. Even if your stop is in IBKR, record it in the bot: otherwise the bot does not see it.
Stopdan keyin ham ushlab turish | Удержание после стопа | Holding past the stop
{} ta savdo stopdan 1% dan ham pastda yopilgan ({} tadan). | Закрыты более чем на 1% ниже стопа: {} сделок из {}. | {} trades out of {} were closed more than 1% below the stop.
Stopni IBKR'da haqiqiy buyurtma qilib qo'ying, shunda qarorni qaytadan qilishga to'g'ri kelmaydi. | Поставьте стоп в IBKR настоящей заявкой, тогда решение не придётся принимать заново. | Place the stop in IBKR as a real order, so you do not have to decide again.
Foydani erta olish | Ранняя фиксация прибыли | Taking profit too early
{} ta foydali savdo TP gacha bo'lgan yo'lning yarmiga yetmay yopilgan ({} tadan). | Прибыльные сделки, закрытые раньше половины пути до TP: {} из {}. | {} winning trades out of {} were closed before half of the way to TP.
Yarmini soting, qolganining stopini kirish narxiga ko'taring. | Продайте половину, а стоп остатка поднимите до цены входа. | Sell half and raise the stop of the rest to the entry price.
Zarar foydadan katta | Убыток больше прибыли | Losses bigger than gains
O'rtacha zarar {}, o'rtacha foyda {}. | Средний убыток {}, средняя прибыль {}. | Average loss {}, average gain {}.
Foyda/risk 1.5 dan past bo'lgan savdoga kirmang va stopni kengaytirmang. | Не входите в сделки с прибылью/риском ниже 1.5 и не отодвигайте стоп. | Do not enter trades with reward/risk below 1.5 and do not widen the stop.
Bitta aksiyaga juda ko'p pul | Слишком много денег в одной акции | Too much money in one stock
{} ta savdo hozirgi kapitalning 10% idan katta bo'lgan ({} tadan). | Сделки больше 10% текущего капитала: {} из {}. | {} trades out of {} were larger than 10% of your current capital.
Kirishdan oldin /hajm bilan nechta aksiya olishni hisoblang. | Перед входом посчитайте количество акций через /hajm. | Before entering, work out the number of shares with /hajm.
Tushayotganda qo'shib olish | Докупка на падении | Adding while it falls
{} marta o'rtacha narxdan 3% dan ko'p pastda yana sotib olingan. | Докупали более чем на 3% ниже средней цены: {} раз. | Bought more at over 3% below the average price: {} times.
Qo'shib olishni oldindan rejalang. Rejada bo'lmasa, stop ishlashi kerak. | Планируйте докупку заранее. Если её нет в плане, должен сработать стоп. | Plan any adding in advance. If it is not in the plan, the stop must work.
Zarardan keyin darrov qaytish | Быстрый возврат после убытка | Going back right after a loss
{} marta zarar bilan yopilgan aksiyaga 3 kun ichida yana kirilgan. | Повторный вход в течение 3 дней в акцию, закрытую с убытком: {} раз. | Re-entered within 3 days a stock closed at a loss: {} times.
Zarardan keyin shu aksiyaga kamida bir hafta kirmang yoki yangi signal kuting. | После убытка не входите в эту акцию хотя бы неделю или ждите новый сигнал. | After a loss, stay out of that stock for at least a week or wait for a new signal.
Zararni uzoq ushlash | Долгое удержание убытка | Holding losers too long
Zarardagi savdo o'rtacha {} kun, foydadagi {} kun ushlangan. | Убыточную сделку держали в среднем {} дн., прибыльную {} дн. | Losing trades were held {} days on average, winning ones {} days.
Muddat ham belgilang: reja ishlamasa, belgilangan kunda yoping. | Задайте и срок: если план не сработал, закройте в назначенный день. | Set a time limit too: if the plan does not work, close on the set day.
Juda ko'p savdo | Слишком много сделок | Too many trades
Oxirgi 30 kunda {} ta savdo yopilgan. | За последние 30 дней закрыто сделок: {}. | {} trades were closed in the last 30 days.
Haftasiga nechta savdo qilishingizga chegara qo'ying. Har savdo komissiya va shoshilinch qaror degani. | Ограничьте число сделок в неделю. Каждая сделка это комиссия и поспешное решение. | Limit how many trades you make a week. Every trade means a fee and a rushed decision.
Misol: | Пример: | Example:
Shu savdolardagi zarar jami: | Общий убыток в этих сделках: | Total loss in these trades:
Birinchisidan boshlang: keyingi 5 ta savdoda faqat shuni tuzating. | Начните с первой: в следующих 5 сделках исправляйте только её. | Start with the first one: in your next 5 trades fix only that.
Yana {} ta kichikroq xato bor. | Есть ещё ошибки поменьше: {}. | There are {} smaller mistakes too.
Takrorlanadigan xato topilmadi. | Повторяющихся ошибок не найдено. | No repeated mistakes found.
{} ta savdoning stop va TP darajasi noma'lum, stop haqidagi xulosaga ular kirmadi. Yangi savdolarda /stop bilan yozib boring. | Уровни стопа и TP неизвестны у {} сделок, в выводы о стопе они не вошли. В новых сделках записывайте их через /stop. | Stop and TP levels are unknown for {} trades, so they are not in the conclusions about stops. In new trades record them with /stop.
Bir savdo bir nechta xatoga kirishi mumkin. Chegaralar taxminiy, bu moliyaviy maslahat emas. | Одна сделка может попасть в несколько ошибок. Пороги условные, это не финансовый совет. | One trade can count in several mistakes. The limits are approximate; this is not financial advice.
Pozitsiyalaringiz va sevimlilar bo'yicha. | По вашим позициям и избранному. | For your positions and favourites.
Puli yo'lda | Деньги в пути | Payment on the way
E'lon qilingan ex-dividend kunlari | Объявленные экс-дивидендные даты | Announced ex-dividend dates
Taxminiy, hali e'lon qilinmagan | Примерно, ещё не объявлено | Estimated, not announced yet
bitta aksiyaga | на одну акцию | per share
{} ta × {} = | {} шт. × {} = | {} × {} =
, to'lov {} | , выплата {} | , paid {}
Pozitsiyalardan yillik taxmin: | Оценка за год по позициям: | Yearly estimate from positions:
, soliqqacha | , до налога | , before tax
Dividend to'lamaydi: | Не платят дивиденды: | Pay no dividend:
Ma'lumoti hali olinmadi: | Данные ещё не получены: | No data yet:
Dividend olish uchun aksiyani ex-kundan oldin olgan bo'lish kerak. | Чтобы получить дивиденд, акцию нужно купить до экс-даты. | To get the dividend you must have bought the stock before the ex-date.
Summa oxirgi to'lovga qarab olingan, yangisi boshqacha bo'lishi mumkin. | Сумма взята по последней выплате, новая может отличаться. | The amount is based on the last payment, the new one may differ.
AQSH odatda 30% gacha soliq ushlaydi. | США обычно удерживают налог до 30%. | The US usually withholds up to 30% tax.
O'sha kuni narx ham shunga yaqin tushadi, shuning uchun faqat dividend uchun olish foyda bermaydi. | В этот день и цена падает примерно на столько же, поэтому покупать только ради дивиденда невыгодно. | The price drops by about the same that day, so buying only for the dividend brings no gain.
Ochiq pozitsiya ham, sevimli aksiya ham yo'q. Pozitsiya qo'shing: | Нет ни открытых позиций, ни избранных акций. Добавьте позицию: | There are no open positions or favourite stocks. Add a position:
yoki ilovada yulduzchani bosing. | или нажмите звёздочку в приложении. | or tap the star in the app.
⏳ Dividend ma'lumoti yuklanyapti, yarim daqiqa kuting. | ⏳ Загружаю данные о дивидендах, подождите полминуты. | ⏳ Loading dividend data, please wait half a minute.
🔕 Eslatmani o'chirish | 🔕 Отключить напоминание | 🔕 Turn the reminder off
🔔 Eslatmani yoqish | 🔔 Включить напоминание | 🔔 Turn the reminder on
🔔 Dividend eslatmasi yoqildi: ex-kundan {} kun oldin xabar beraman. | 🔔 Напоминание о дивидендах включено: сообщу за {} дня до экс-даты. | 🔔 Dividend reminder is on: I will tell you {} days before the ex-date.
🔕 Dividend eslatmasi o'chirildi. | 🔕 Напоминание о дивидендах отключено. | 🔕 Dividend reminder is off.
Dividend yaqin | Скоро дивиденды | Dividend coming up
Ex-kun {}: | Экс-дата {}: | Ex-date {}:
· 💼 sizda bor | · 💼 есть у вас | · 💼 you hold it
· ⭐ sevimli | · ⭐ избранное | · ⭐ favourite
Ex-kundan oldin egasi bo'lganlar oladi. Summa oxirgi to'lovga qarab, soliqqacha. Hammasi: | Получат те, кто владеет акцией до экс-даты. Сумма по последней выплате, до налога. Всё: | Those who own it before the ex-date get it. Amount based on the last payment, before tax. All:
📡 <b>Kunlik signallar, {}</b> | 📡 <b>Сигналы дня, {}</b> | 📡 <b>Daily signals, {}</b>
🟢 KIRISH: <b>{}</b> ta · 🟡 KUTISH: <b>{}</b> ta | 🟢 ВХОД: <b>{}</b> · 🟡 ЖДАТЬ: <b>{}</b> | 🟢 ENTER: <b>{}</b> · 🟡 WAIT: <b>{}</b>
KIRISH: narx kirish zonasida va qaytish tasdiqlangan. Birja ochilganda narx hali zonada bo'lsagina kiring. | ВХОД: цена в зоне входа, разворот подтверждён. Входите, только если после открытия биржи цена всё ещё в зоне. | ENTER: price is in the entry zone and the turn is confirmed. Enter only if it is still in the zone once the market opens.
Hozir KIRISH signali yo'q. Shart to'lsa, birja vaqtida darhol xabar beraman. | Сейчас сигнала ВХОД нет. Как только условия выполнятся в часы торгов, сразу сообщу. | No ENTER signal right now. I'll message you as soon as one appears in market hours.
Bugun kamida {}/7 yashil va rejasi tayyor aksiya topilmadi. Kutish ham qaror. | Сегодня нет акций минимум с {}/7 зелёными и готовым планом. Ждать тоже решение. | No stock today has at least {}/7 green and a plan ready. Waiting is a decision too.
<b>KIRISH</b> | <b>ВХОД</b> | <b>ENTER</b>
<b>KUTISH</b> | <b>ЖДАТЬ</b> | <b>WAIT</b>
🟢 KIRISH | 🟢 ВХОД | 🟢 ENTER
🟡 KUTISH | 🟡 ЖДАТЬ | 🟡 WAIT
· KIRISH | · ВХОД | · ENTER
· KUTISH | · ЖДАТЬ | · WAIT
<b>Kirish tasdiqlandi</b> | <b>Вход подтверждён</b> | <b>Entry confirmed</b>
· Stop: {} | · Стоп: {} | · Stop: {}
⏳ Narx zonada, tasdiq kutilmoqda | ⏳ Цена в зоне, ждём подтверждения | ⏳ In the zone, waiting for confirmation
⏳ Narx {} gacha tushishini kutamiz, hozir undan {} yuqori | ⏳ Ждём снижения цены до {}, сейчас она выше на {} | ⏳ Waiting for price to fall to {}, now it is {} above
Foyda/risk: {} · {}/7 yashil | Прибыль/риск: {} · {}/7 зелёных | Reward/risk: {} · {}/7 green
📈 {}: grafikni ko'rish | 📈 {}: смотреть график | 📈 {}: view chart
📡 Hamma signallar | 📡 Все сигналы | 📡 All signals
Pastki tugmalar olib tashlandi: hamma bo'lim endi ilovada. Yozish joyi yonidagi "Ilova" tugmasini bosing. Ilova ochilmasa, /panel tugmalarni qaytaradi. | Нижние кнопки убраны: все разделы теперь в приложении. Нажмите кнопку «Приложение» рядом с полем ввода. Если оно не открывается, /panel вернёт кнопки. | The bottom buttons are gone: every section is now in the app. Tap the App button next to the message box. If the app does not open, /panel brings the buttons back.
📊 <b>Hisobot chiqdi</b> | 📊 <b>Вышел отчёт</b> | 📊 <b>Earnings are out</b>
· ⭐ sizniki | · ⭐ ваша | · ⭐ yours
, kutilgan {}: | , прогноз {}: | , expected {}:
kutilganidan yaxshi | лучше прогноза | better than expected
kutilganidan yomon | хуже прогноза | worse than expected
kutilganidek | как ожидалось | as expected
Narx hisobotdan keyin keskin o'zgarishi mumkin: foydadan tashqari prognozga ham qarang. Manba: Yahoo Finance. | После отчёта цена может резко измениться: смотрите не только на прибыль, но и на прогноз. Источник: Yahoo Finance. | Price can move sharply after earnings: look at the outlook too, not only profit. Source: Yahoo Finance.
Yana: {} | Ещё: {} | Also: {}
<b>Kuzatuvdagi yirik kompaniyalar hisoboti</b> | <b>Отчёты крупных компаний из списка</b> | <b>Large watchlist companies reporting</b>
<b>Qaror va iqtisodiy ma'lumotlar (Toshkent vaqti)</b> | <b>Решения и экономические данные (время Ташкента)</b> | <b>Decisions and economic data (Tashkent time)</b>
📅 <b>Ertaga</b> | 📅 <b>Завтра</b> | 📅 <b>Tomorrow</b>
🏛 <b>SEC'ga yangi hujjat topshirildi</b> | 🏛 <b>Новый документ в SEC</b> | 🏛 <b>New SEC filing</b>
Hujjatni o'qish | Читать документ | Read the filing
muhim voqea haqida xabar | сообщение о важном событии | report of a material event
xorijiy kompaniyaning joriy xabari | текущее сообщение иностранной компании | current report of a foreign company
choraklik hisobot kechikyapti | квартальный отчёт задерживается | quarterly report is late
yillik hisobot kechikyapti | годовой отчёт задерживается | annual report is late
xorijiy kompaniyaning yillik hisoboti | годовой отчёт иностранной компании | annual report of a foreign company
choraklik hisobot | квартальный отчёт | quarterly report
yillik hisobot | годовой отчёт | annual report
yirik ulush sotib olindi (5% dan ko'p) | куплен крупный пакет (более 5%) | a large stake was bought (over 5%)
muhim shartnoma tuzildi | заключён важный договор | a material agreement was signed
muhim shartnoma bekor qilindi | важный договор расторгнут | a material agreement was terminated
bankrotlik | банкротство | bankruptcy
bitim yakunlandi (aktiv yoki kompaniya sotib olindi yoki sotildi) | сделка закрыта (куплен или продан актив либо компания) | a deal closed (an asset or company was bought or sold)
moliyaviy natijalar e'lon qilindi | опубликованы финансовые результаты | financial results were released
yangi yirik qarz majburiyati | новое крупное долговое обязательство | a large new debt obligation
xarajat yoki xodimlar qisqartirilyapti | сокращение расходов или персонала | cost or staff cuts
aktiv qiymati pasaytirildi | списана стоимость актива | an asset was written down
birja talabiga mos kelmaslik haqida ogohlantirish | предупреждение о несоответствии требованиям биржи | a notice of not meeting exchange rules
yangi aksiyalar sotildi | проданы новые акции | new shares were sold
auditor almashdi | сменился аудитор | the auditor changed
oldingi hisobotlarga ishonib bo'lmaydi | прежней отчётности нельзя доверять | earlier reports can no longer be relied on
nazorat boshqa egaga o'tdi | контроль перешёл к другому владельцу | control passed to another owner
rahbariyatda o'zgarish | изменения в руководстве | a change in leadership
aksiyadorlar ovoz berish natijasi | итоги голосования акционеров | shareholder vote results
investorlar uchun ma'lumot | информация для инвесторов | information for investors
boshqa muhim voqea | другое важное событие | another material event
🏛 <b>Rasmiy qaror</b> | 🏛 <b>Официальное решение</b> | 🏛 <b>Official decision</b>
🚨 <b>Muhim yangilik</b> | 🚨 <b>Важная новость</b> | 🚨 <b>Important news</b>
Oq uy | Белый дом | White House
📱 Ilovada ko'rish | 📱 Открыть в приложении | 📱 View in the app
✅ <b>Bot yangilandi ({}-versiya)</b> | ✅ <b>Бот обновлён (версия {})</b> | ✅ <b>Bot updated (version {})</b>
• Grafikda g'oyalar: bot trend chiziqlari va kanallarni o'zi chizadi, yuqoriga va pastga qaysi narx muhimligini yozadi | • Идеи на графике: бот сам проводит линии тренда и каналы и пишет, какие цены важны сверху и снизу | • Ideas on the chart: the bot draws trend lines and channels itself and writes which prices matter above and below
• Bozor xaritasi: S&amp;P 500 dagi 500 kompaniya Finviz'dagidek bitta rasmda. Maydon kapital, rang kunlik o'zgarish | • Карта рынка: 500 компаний S&amp;P 500 на одной картинке, как на Finviz. Площадь: капитализация, цвет: изменение за день | • Market map: the 500 companies of the S&amp;P 500 in one picture, as on Finviz. Area is market cap, colour is the daily change
• Soha nomini bossangiz kattalashadi, aksiyani bossangiz tahlili ochiladi, faqat dastlab moslarini ham ajratish mumkin | • Нажмите на отрасль, чтобы увеличить, на акцию, чтобы открыть анализ. Можно оставить только прошедшие предварительный отбор | • Tap a sector to zoom in, tap a stock to open its analysis. You can also show only the ones that passed the first screening
• /xarita: xaritani chatga rasm qilib yuboradi | • /xarita: пришлёт карту картинкой в чат | • /xarita: sends the map to the chat as a picture
Xarita ilovada: Xarita tugmasi. Ilova ochilmasa, /panel tugmalarni qaytaradi. | Карта в приложении: кнопка «Карта». Если приложение не открывается, /panel вернёт кнопки. | The map is in the app: the Map button. If the app does not open, /panel brings the buttons back.
/xarita: bozor xaritasi rasmi · /xarita halol: faqat dastlab moslar | /xarita: карта рынка картинкой · /xarita halol: только прошедшие отбор | /xarita: market map picture · /xarita halol: only the screened ones
Bozor xaritasi: S&P 500 | Карта рынка: S&P 500 | Market map: S&P 500
S&P 500 bozor xaritasi, Finviz kabi | карта рынка S&P 500, как на Finviz | S&P 500 market map, like Finviz
🗺 <b>Bozor xaritasi: S&amp;P 500</b> | 🗺 <b>Карта рынка: S&amp;P 500</b> | 🗺 <b>Market map: S&amp;P 500</b>
O'sgan: {} ta, tushgan: {} ta | Выросли: {}, упали: {} | Up: {}, down: {}
🌐 Finviz'da ochish | 🌐 Открыть на Finviz | 🌐 Open on Finviz
🗺 Ilovada ochish | 🗺 Открыть в приложении | 🗺 Open in the app
Maydon: kapital, rang: kunlik o'zgarish | Площадь: капитализация, цвет: изменение за день | Area: market cap, colour: daily change
Xarita narxlari olinmadi, birozdan keyin urinib ko'ring | Не удалось получить цены для карты, попробуйте чуть позже | Could not get prices for the map, try again shortly
Dastlab mos aksiyalar ro'yxati skanerdan keyin tayyor bo'ladi. | Список прошедших отбор будет готов после сканера. | The list of screened stocks will be ready after the scan.
📢 Kanal avtomatik rejimga o'tkazildi: post va signallar tasdiqsiz chiqadi, faqat dastlab mos aksiyalar. Tasdiqli rejimga qaytish: /kanal tasdiq | 📢 Канал переведён в автоматический режим: посты и сигналы выходят без подтверждения, только акции, прошедшие предварительный отбор. Вернуть подтверждение: /kanal tasdiq | 📢 The channel is now automatic: posts and signals go out without approval, only stocks that pass the first screen. Back to approval: /kanal tasdiq
Boshlash uchun ilovani oching: | Чтобы начать, откройте приложение: | Open the app to begin:
Signallar, tahlil, portfel, demo savdo, darslar va AI bitta oynada: | Сигналы, анализ, портфель, демо-торговля, уроки и ИИ в одном окне: | Signals, analysis, portfolio, demo trading, lessons and AI in one place:
Xato topsangiz, /xato yozing. | Если найдёте ошибку, напишите /xato. | If you find a problem, send /xato.
Ilova manzili hali yo'q, shuning uchun tugmalar joyida turadi. Ulash: /ilova | Адреса приложения пока нет, поэтому кнопки остаются. Подключить: /ilova | There is no app address yet, so the buttons stay. Set it up: /ilova
Pastki tugmalar qaytarildi. Olib tashlash: yana /panel | Нижние кнопки возвращены. Убрать: снова /panel | The bottom buttons are back. Remove them: /panel again
Pastki tugmalar olib tashlandi, hammasi ilovada. Qaytarish: /panel | Нижние кнопки убраны, всё в приложении. Вернуть: /panel | The bottom buttons are gone, everything is in the app. Bring them back: /panel
Pastki tugmalarni qaytarish yoki olib tashlash | Вернуть или убрать нижние кнопки | Show or hide the bottom buttons
/ilova: hamma bo'lim bitta oynada · /panel: pastki tugmalarni qaytarish | /ilova: все разделы в одном окне · /panel: вернуть нижние кнопки | /ilova: every section in one window · /panel: bring the bottom buttons back
Signallar, muhim yangilik, kompaniya hisoboti, SEC va Fed qarorlari haqida o'zim xabar beraman. | О сигналах, важных новостях, отчётах компаний, решениях SEC и ФРС сообщаю сам. | I message you about signals, important news, earnings, SEC and Fed decisions.
📩 Davomi bot bilan chatda: u yerga xabar yuborildi. | 📩 Продолжение в чате с ботом: сообщение отправлено туда. | 📩 Continued in the chat with the bot: a message was sent there.
🔄 Tekshirish boshlandi, odatda 1-3 daqiqa ketadi. Natijasi Signallar bo'limida va chatda chiqadi. | 🔄 Проверка началась, обычно 1-3 минуты. Результат появится в разделе «Сигналы» и в чате. | 🔄 The scan has started and usually takes 1-3 minutes. The result appears under Signals and in the chat.
Bunday buyruq yo'q. Hammasi: /yordam | Такой команды нет. Все команды: /yordam | There is no such command. See them all: /yordam
Buyruq to'liq emas. Misollar: /yordam | Команда неполная. Примеры: /yordam | The command is incomplete. Examples: /yordam
Xabarlar | Уведомления | Messages
Signallar: KIRISH va KUTISH | Сигналы: ВХОД и ЖДАТЬ | Signals: ENTER and WAIT
Birja kunlari 18:00 dan keyin, narx zonaga tushganda darhol | В торговые дни после 18:00, а при входе цены в зону сразу | On trading days after 18:00, and at once when price reaches the zone
Muhim yangiliklar | Важные новости | Important news
Bozorga katta ta'sir qiladiganlari, kuniga ko'pi bilan 8 ta | Сильно влияющие на рынок, не более 8 в день | Those that move the market, at most 8 a day
Kompaniya hisobotlari | Отчёты компаний | Company earnings
Natijasi chiqqanda: EPS kutilganidan yaxshimi yoki yomon | Когда вышел результат: EPS лучше или хуже прогноза | When results are out: EPS better or worse than expected
SEC, Fed va boshqa qarorlar | Решения SEC, ФРС и других | SEC, Fed and other decisions
Fed, SEC, Oq uy qarorlari va aksiyalaringizning SEC hujjatlari | Решения ФРС, SEC, Белого дома и документы SEC по вашим акциям | Fed, SEC and White House decisions, and SEC filings of your stocks
Hisobotdan bir kun oldin eslatish | Напоминать за день до отчёта | Remind me a day before earnings
Sevimli va portfeldagi aksiyalar, 17:00 da | Избранное и портфель, в 17:00 | Favorites and portfolio, at 17:00
Dividend eslatmasi | Напоминание о дивидендах | Dividend reminder
Ex-kundan 1-3 kun oldin | За 1-3 дня до экс-даты | 1-3 days before the ex-date
Kunlik skaner | Ежедневный сканер | Daily scan
Birja kunlari 18:00 da o'zi ishlaydi | Работает сам в торговые дни в 18:00 | Runs by itself on trading days at 18:00
Ertalabki xabarnoma | Утренняя сводка | Morning brief
Bozor, asosiy yangiliklar va bugungi taqvim | Рынок, главные новости и календарь на сегодня | Market, top news and today's calendar
Haftalik va oylik xulosa | Итоги недели и месяца | Weekly and monthly review
Portfel va bitimlar natijasi | Результаты портфеля и сделок | Portfolio and trade results
Kanalga o'zi chiqsin | Публиковать в канал автоматически | Post to the channel automatically
O'chirilsa, har postni siz tasdiqlaysiz | Если выключить, каждый пост подтверждаете вы | When off, you approve every post
Signallar kanalga chiqsin | Публиковать сигналы в канал | Post signals to the channel
Faqat dastlab mos aksiyalar | Только прошедшие предварительный отбор | Only stocks that pass the first screen
Kunlik bilim posti | Ежедневный обучающий пост | Daily learning post
Har kuni 13:00 da | Каждый день в 13:00 | Every day at 13:00
So'rovnoma va viktorina | Опрос и викторина | Poll and quiz
Har yakshanba 17:00 da | Каждое воскресенье в 17:00 | Every Sunday at 17:00
Har kanal postidan keyin chatga keladi | Приходит в чат после каждого поста в канале | Comes to the chat after every channel post
Bot hammaga ochiq | Бот открыт для всех | The bot is open to everyone
Mehmon faqat o'z ma'lumotini ko'radi | Гость видит только свои данные | A guest sees only their own data
Mehmonlarga ham xabar yuborilsin | Отправлять уведомления и гостям | Send messages to guests too
Signal, yangilik va hisobotlar, har biri o'zi o'chira oladi | Сигналы, новости и отчёты, каждый может отключить сам | Signals, news and earnings, each guest can switch them off
Haftalik zaxira nusxa | Еженедельная копия | Weekly backup
Yakshanba 10:00 da chatga fayl bo'lib keladi | По воскресеньям в 10:00 приходит файлом в чат | Comes to the chat as a file on Sundays at 10:00
• Opsion bo'limi: /opsion AAPL. Bot aksiyaning kirish, stop va TP1 rejasiga mos opsion g'oyalarini zarari, foydasi va ehtimoli bilan hisoblaydi | • Раздел опционов: /opsion AAPL. Бот подбирает опционные идеи под план по акции (вход, стоп, TP1) и считает убыток, прибыль и вероятность | • Options section: /opsion AAPL. The bot builds option ideas around the stock's plan (entry, stop, TP1) and works out loss, profit and probability
• Har g'oyaning natija grafigi, hamma muddatlar va zanjir bor | • Для каждой идеи есть график результата, все сроки и цепочка | • Every idea has a payoff chart, plus all expiries and the chain
• Bo'lim faqat sizga ochiq, kanalga chiqmaydi: AAOIFI aksiyaga opsion tuzishni taqiqlaydi | • Раздел открыт только вам и не выходит в канал: AAOIFI запрещает опционы на акции | • The section is open only to you and never goes to the channel: AAOIFI prohibits options on shares
Opsion ilovada ham bor: Opsion tugmasi yoki aksiya sahifasining pasti. Ilova ochilmasa, /panel tugmalarni qaytaradi. | Опционы есть и в приложении: кнопка «Опционы» или низ страницы акции. Если приложение не открывается, /panel вернёт кнопки. | Options are in the app too: the Options button or the bottom of a stock page. If the app does not open, /panel brings the buttons back.
KIRISH signalini sinash va natijasi | Проверка сигналов ВХОД и их результаты | Test ENTER signals and see results
/sinov: KIRISH signallari natijasi va sinov xabari | /sinov: результаты сигналов ВХОД и тестовое сообщение | /sinov: ENTER signal results and a test message
🧪 <b>KIRISH signalini sinash</b> | 🧪 <b>Проверка сигналов ВХОД</b> | 🧪 <b>Testing ENTER signals</b>
Oxirgi hisob: {} yopilishi | Последний расчёт: закрытие {} | Last calculation: close of {}
Rejasi tayyor: {} ta aksiya | План готов: акций {} | Plan ready: {} stocks
Zonada, tasdiq kutilmoqda: {} ta | В зоне, ждём подтверждения: {} | In the zone, waiting for confirmation: {}
Zonada va tasdiqlangan (KIRISH): {} ta | В зоне и подтверждено (ВХОД): {} | In the zone and confirmed (ENTER): {}
Rejasi tayyor aksiya yo'q. Skaner hali ishlamagan bo'lishi mumkin: /skaner | Акций с готовым планом нет. Возможно, сканер ещё не работал: /skaner | No stocks with a ready plan. The scanner may not have run yet: /skaner
⚠️ Signal xabarlari o'chirilgan: Sozlamalarda yoqing. | ⚠️ Сообщения о сигналах выключены: включите их в настройках. | ⚠️ Signal messages are off: turn them on in Settings.
<b>Yozib borilgan KIRISH signallari: {} ta</b> | <b>Записано сигналов ВХОД: {}</b> | <b>ENTER signals recorded: {}</b>
Xulosa uchun kamida {} ta yakunlangan signal kerak, hozir {} ta. | Для вывода нужно минимум {} завершённых сигналов, сейчас {}. | At least {} finished signals are needed for a conclusion, now there are {}.
<b>Shu qoida eski narxlarda, 2022-2026</b> | <b>Это правило на прошлых ценах, 2022-2026</b> | <b>This rule on past prices, 2022-2026</b>
<b>Asosiy KIRISH qoidasi eski narxlarda, 2022-2026</b> | <b>Основное правило ВХОД на прошлых ценах, 2022-2026</b> | <b>The main ENTER rule on past prices, 2022-2026</b>
<b>Kunlik sinov signallari: {} ta</b> | <b>Ежедневные тестовые сигналы: {}</b> | <b>Daily test signals: {}</b>
Qoida 2025-2026 narxlarida: | Правило на ценах 2025-2026: | The rule on 2025-2026 prices:
Farq hali tasodif bo'lishi mumkin: ustunligi isbotlanmagan. | Разница пока может быть случайной: преимущество не доказано. | The difference may still be chance: no proven edge.
Yana {} ta ochiq signal bor | Ещё открытых сигналов: {} | {} more open signals
📆 Kunlik sinov signallari: yoqish/o'chirish | 📆 Ежедневные тестовые сигналы: вкл/выкл | 📆 Daily test signals: on/off
📆 Kunlik sinov signallari yoqildi: birja kunlari 18:00 da ko'pi bilan 2 ta. | 📆 Ежедневные тестовые сигналы включены: в дни торгов в 18:00, не больше 2. | 📆 Daily test signals are on: at 18:00 on trading days, 2 at most.
📆 Kunlik sinov signallari o'chirildi. Ochiq signallar natijasi baribir keladi. | 📆 Ежедневные тестовые сигналы выключены. Результаты открытых всё равно придут. | 📆 Daily test signals are off. Results of open ones will still arrive.
🧪 Sinovdagi kunlik signal | 🧪 Ежедневный тестовый сигнал | 🧪 Daily test signal
🧪 <b>Bugungi sinov signallari: {} ta</b> | 🧪 <b>Тестовые сигналы на сегодня: {}</b> | 🧪 <b>Today's test signals: {}</b>
Qoida: trendi yuqoriga aksiya keskin tushgan. Birja ochilgach aniq narxi bilan alohida xabar beraman. | Правило: акция в восходящем тренде резко упала. После открытия биржи пришлю отдельное сообщение с точной ценой. | Rule: a stock in an uptrend fell sharply. After the open I send a separate message with the exact price.
5 kunda {} · undan oldingi 6 oyda {} | За 5 дней {} · за 6 месяцев до этого {} | {} in 5 days · {} in the 6 months before
Taxminan: stop {}, TP1 {} | Примерно: стоп {}, TP1 {} | Roughly: stop {}, TP1 {}
<i>Qoida sinovda, ustunligi isbotlanmagan. Natijalari: /sinov</i> | <i>Правило на проверке, преимущество не доказано. Результаты: /sinov</i> | <i>The rule is being tested, no proven edge. Results: /sinov</i>
🧪 <b>sinovdagi signal</b> | 🧪 <b>тестовый сигнал</b> | 🧪 <b>test signal</b>
</b> kirish {} | </b> вход {} | </b> entry {}
Muddati 60 savdo kuni. Stop, TP1 yoki muddat tugasa, natijasini yozaman. | Срок 60 торговых дней. Когда сработает стоп, TP1 или закончится срок, пришлю результат. | It runs 60 trading days. When the stop, TP1 or the time limit is hit, I send the result.
<i>Ustunligi isbotlanmagan, moliyaviy maslahat emas.</i> | <i>Преимущество не доказано, не финансовый совет.</i> | <i>No proven edge, not financial advice.</i>
• Har birja kuni ko'pi bilan 2 ta yangi sinov signali: 18:00 da nomi, birja ochilgach aniq kirish, stop va TP1 keladi | • До 2 новых тестовых сигналов каждый торговый день: в 18:00 название, после открытия биржи точные вход, стоп и TP1 | • Up to 2 new test signals every trading day: the name at 18:00, then the exact entry, stop and TP1 after the open
• Har birining natijasi o'zi yozib boriladi: /sinov | • Результат каждого записывается сам: /sinov | • Each result is recorded automatically: /sinov
• Ular hozircha faqat sizga keladi. Qoida sinovda, foydasi isbotlanmagan | • Пока они приходят только вам. Правило на проверке, прибыльность не доказана | • For now they come only to you. The rule is being tested and is not proven profitable
{} ta signal: {} foyda bilan, {} stop bilan yopilgan | Сигналов {}: с прибылью закрыто {}, по стопу {} | {} signals: {} closed with a profit, {} at the stop
O'rtacha natija {}, shu kunlardagi S&P 500 ga nisbatan {} | Средний результат {}, относительно S&P 500 за те же дни {} | Average result {}, against the S&P 500 over the same days {}
2026-yilda {} ta KIRISH chiqardi, ya'ni oyiga taxminan 5 ta | В 2026 году вышло бы {} сигналов ВХОД, около 5 в месяц | In 2026 there would have been {} ENTER signals, about 5 a month
Ustunligi isbotlanmagan: signalni foyda va'dasi bilan sotmang. | Преимущество не доказано: не продавайте сигналы с обещанием прибыли. | No proven edge: do not sell the signals with a promise of profit.
🧪 Sinov xabarini yuborish | 🧪 Отправить тестовое сообщение | 🧪 Send a test message
🧪 <b>SINOV XABARI, SIGNAL EMAS</b> | 🧪 <b>ТЕСТОВОЕ СООБЩЕНИЕ, НЕ СИГНАЛ</b> | 🧪 <b>TEST MESSAGE, NOT A SIGNAL</b>
Darajalar haqiqiy, lekin narx va tasdiq sinov uchun to'qilgan. Haqiqiy KIRISH xabari shunday ko'rinadi: | Уровни настоящие, но цена и подтверждение придуманы для теста. Настоящее сообщение ВХОД выглядит так: | The levels are real, but the price and the confirmation are made up for the test. A real ENTER message looks like this:
🧪 SINOV, SIGNAL EMAS | 🧪 ТЕСТ, НЕ СИГНАЛ | 🧪 TEST, NOT A SIGNAL
• Kechki xabarda KIRISH bo'lgan aksiya birja ochilganda ham zonada tursa, endi KIRISH xabari keladi. Oldin u KUTISH ga qaytib qolardi | • Если акция из вечернего списка ВХОД после открытия биржи всё ещё в зоне, теперь придёт сообщение ВХОД. Раньше она возвращалась в ОЖИДАНИЕ | • If a stock from the evening ENTER list is still in the zone after the open, an ENTER message now arrives. Before, it fell back to WAIT
• Har KIRISH signali narxi bilan yozib boriladi, yakunlangach natijasi keladi | • Каждый сигнал ВХОД записывается с ценой, после завершения приходит результат | • Every ENTER signal is recorded with its price, and the result arrives when it finishes
• /sinov: signallar natijasi, qoidaning eski narxlardagi natijasi va sinov xabari | • /sinov: результаты сигналов, результат правила на прошлых ценах и тестовое сообщение | • /sinov: signal results, how the rule did on past prices, and a test message
Sinab ko'rish uchun /sinov yozing va "Sinov xabarini yuborish" tugmasini bosing. | Чтобы проверить, напишите /sinov и нажмите кнопку «Отправить тестовое сообщение». | To try it, send /sinov and tap "Send a test message".
Opsion: g'oyalar, zanjir va zarar-foyda hisobi | Опционы: идеи, цепочка и расчёт прибыли и убытка | Options: ideas, chain and profit-loss figures
<b>Opsion</b> | <b>Опционы</b> | <b>Options</b>
/opsion AAPL: rejaga mos opsion g'oyalari, zanjir va natija grafigi | /opsion AAPL: опционные идеи под план, цепочка и график результата | /opsion AAPL: option ideas that fit the plan, the chain and a payoff chart
🎛 <b>Opsionlar</b> | 🎛 <b>Опционы</b> | 🎛 <b>Options</b>
🎛 <b>{}: opsionlar</b> | 🎛 <b>{}: опционы</b> | 🎛 <b>{}: options</b>
🎛 <b>{}: zanjir</b>, {} | 🎛 <b>{}: цепочка</b>, {} | 🎛 <b>{}: chain</b>, {}
Ticker yozing: <code>/opsion AAPL</code> yoki pastdagini bosing. | Напишите тикер: <code>/opsion AAPL</code> или нажмите ниже. | Type a ticker: <code>/opsion AAPL</code>, or tap one below.
Bot aksiyaning kirish, stop va TP1 rejasini oladi va shunga mos opsion g'oyalarini zarar, foyda va ehtimoli bilan hisoblaydi. Buyurtma bermaydi. | Бот берёт план по акции (вход, стоп, TP1) и считает подходящие опционные идеи: убыток, прибыль и вероятность. Заявок не выставляет. | The bot takes the stock's plan (entry, stop, TP1) and works out option ideas that fit it: loss, profit and probability. It places no orders.
Sizda 100 tadan ko'p: {} | У вас 100 акций и больше: {} | You hold 100 shares or more: {}
Hozir signali tasdiqlangan: {} | Сигнал сейчас подтверждён: {} | Signal confirmed now: {}
Narx <b>{}</b>, muddat <b>{}</b> ({} kun) | Цена <b>{}</b>, срок <b>{}</b> ({} дн.) | Price <b>{}</b>, expiry <b>{}</b> ({} days)
Bozor kutayotgan tebranish: ±{} ({}), ya'ni {} - {} | Ожидаемое рынком колебание: ±{} ({}), то есть {} - {} | Move the market expects: ±{} ({}), that is {} - {}
IV {}, haqiqiy tebranish {}: {} | IV {}, реальная волатильность {}: {} | IV {}, actual volatility {}: {}
IV hisoblanmadi: narxga yaqin straykda ishonchli bid va ask yo'q. | IV не рассчитана: у страйков рядом с ценой нет надёжных bid и ask. | IV not calculated: strikes near the price have no reliable bid and ask.
⚠️ Bu taxmin: IV {}, lekin ask-bid farqi katta, aslida {} dan {} gacha bo'lishi mumkin | ⚠️ Это оценка: IV {}, но спред ask-bid большой, на деле может быть от {} до {} | ⚠️ This is a rough estimate: IV {}, but the ask-bid spread is wide, it could really be anywhere from {} to {}
. Haqiqiy tebranish {} | . Реальная волатильность {} | . Actual volatility {}
Mos g'oya yo'q: bu muddatda birorta straykning savdosi yetarli emas, kirish va chiqish qimmatga tushadi. Hamma muddatda shunday bo'lsa, bu aksiyada opsion qilmagan ma'qul. | Подходящей идеи нет: на этот срок ни один страйк не торгуется достаточно, вход и выход обойдутся дорого. Если так на всех сроках, с опционами этой акции лучше не работать. | No suitable idea: no strike trades enough at this expiry, so getting in and out is costly. If every expiry looks like this, better leave this stock's options alone.
opsionlar qimmat | опционы дорогие | options are expensive
opsionlar arzon | опционы дешёвые | options are cheap
opsionlar narxi odatdagidek | опционы стоят как обычно | option prices are normal
⚠️ Hisobot {} da, muddat ichida: undan keyin IV keskin tushadi va sotib olingan opsion arzonlashadi | ⚠️ Отчёт {}, до истечения срока: после него IV резко падает и купленный опцион дешевеет | ⚠️ Earnings on {}, before expiry: IV then drops sharply and a bought option loses value
⚠️ Birja yopiq: bid va ask kelmadi, oxirgi savdo narxlari olindi | ⚠️ Биржа закрыта: bid и ask не пришли, взяты цены последних сделок | ⚠️ The market is closed: no bid and ask, last trade prices are used
🟢 Aksiyada signal tasdiqlangan, kirish zonasida | 🟢 Сигнал по акции подтверждён, цена в зоне входа | 🟢 The stock signal is confirmed and price is in the entry zone
🔵 Aksiya zonada, tasdiq hali yo'q: kuting | 🔵 Акция в зоне, подтверждения ещё нет: ждите | 🔵 The stock is in the zone, not confirmed yet: wait
⚪️ Aksiyada hozir signal yo'q: pastdagilar faqat hisob, tavsiya emas | ⚪️ Сигнала по акции сейчас нет: ниже только расчёт, не рекомендация | ⚪️ No signal on the stock now: what follows is only a calculation, not a recommendation
🔴 Bot bu aksiyani CHETLANG deydi, shuning uchun o'sishga g'oya berilmaydi | 🔴 По этой акции бот говорит ИЗБЕГАТЬ, поэтому идей на рост нет | 🔴 The bot says AVOID for this stock, so it gives no bullish ideas
🟡 Kuting: aksiya {} gacha tushsa, qayta hisoblang | 🟡 Ждите: если акция опустится до {}, пересчитайте | 🟡 Wait: recalculate if the stock falls to {}
Reja: kirish {}, stop {}, TP1 {} | План: вход {}, стоп {}, TP1 {} | Plan: entry {}, stop {}, TP1 {}
Call sotib olish | Покупка call | Buy a call
Call spred | Колл-спред | Call spread
Pul bilan ta'minlangan put sotish | Продажа put с денежным покрытием | Sell a cash-secured put
Qoplangan call sotish | Продажа покрытого call | Sell a covered call
Himoya puti | Защитный put | Protective put
 · bot tanlovi | · выбор бота |  · the bot's pick
Sotib olish: <b>{}</b>, narxi {} | Купить: <b>{}</b>, цена {} | Buy: <b>{}</b>, price {}
Sotish: <b>{}</b>, narxi {} | Продать: <b>{}</b>, цена {} | Sell: <b>{}</b>, price {}
To'lov va eng katta zarar: <b>{}</b> | Оплата и максимальный убыток: <b>{}</b> | Cost and maximum loss: <b>{}</b>
Eng katta foyda: <b>{}</b>, foyda/zarar {} | Максимальная прибыль: <b>{}</b>, прибыль/убыток {} | Maximum profit: <b>{}</b>, profit/loss {}
, ya'ni foydasi zararidan kichik | , то есть прибыль меньше убытка | , so the profit is smaller than the loss
Eng katta foyda: cheklanmagan | Максимальная прибыль: не ограничена | Maximum profit: unlimited
Zararsizlik narxi: {} ({}), ehtimoli taxminan {} | Цена безубыточности: {} ({}), вероятность около {} | Breakeven price: {} ({}), probability about {}
Muddat yarmida: {} da {}, {} da {} | На середине срока: при {} {}, при {} {} | Halfway to expiry: at {} {}, at {} {}
Vaqt yeyishi: kuniga {} atrofida | Временной распад: около {} в день | Time decay: about {} a day
Risk chegarangiz {}: {} ta shartnoma | Ваш лимит риска {}: контрактов {} | Your risk limit {}: {} contracts
⚠️ Risk chegarangiz {}: bitta shartnoma ham undan qimmat | ⚠️ Ваш лимит риска {}: даже один контракт дороже | ⚠️ Your risk limit {}: even one contract costs more
Olasiz: <b>{}</b>, {} kunda {} | Получите: <b>{}</b>, за {} дн. {} | You receive: <b>{}</b>, in {} days {}
Majburiyat: narx {} dan past bo'lsa, 100 ta aksiyani {} dan olasiz. Sof narxi {} ({}) | Обязательство: если цена ниже {}, покупаете 100 акций по {}. Чистая цена {} ({}) | Obligation: if price is below {}, you buy 100 shares at {}. Net price {} ({})
Kerakli naqd pul: <b>{}</b> | Нужно наличных: <b>{}</b> | Cash required: <b>{}</b>
, kapitalingizdan ko'p | , больше вашего капитала | , more than your capital
Foyda bilan tugash ehtimoli taxminan {}. Zarar katta bo'lishi mumkin: aksiya tushsa, siz ham tushasiz | Вероятность закончить с прибылью около {}. Убыток может быть большим: акция падает, и вы теряете вместе с ней | Probability of ending in profit about {}. The loss can be large: if the stock falls, you fall with it
Olasiz: <b>{}</b> har 100 ta aksiyaga, sizda {} ta shartnomaga yetadi | Получите: <b>{}</b> за каждые 100 акций, ваших хватит на контрактов: {} | You receive: <b>{}</b> per 100 shares, you have enough for {} contracts
Majburiyat: narx {} dan oshsa, aksiyani {} dan sotasiz ({}), undan yuqori foyda sizniki emas | Обязательство: если цена выше {}, продаёте акции по {} ({}), прибыль сверх этого не ваша | Obligation: if price is above {}, you sell the shares at {} ({}), any gain above that is not yours
Aksiya tushsa, olingan pul zararning faqat bir qismini qoplaydi | Если акция упадёт, полученные деньги покроют лишь часть убытка | If the stock falls, the money received covers only part of the loss
⚠️ Strayk sotib olgan narxingizdan past: {} | ⚠️ Страйк ниже вашей цены покупки: {} | ⚠️ The strike is below your purchase price: {}
To'lov: <b>{}</b> har 100 ta aksiyaga, sizda {} ta shartnomaga kerak | Оплата: <b>{}</b> за каждые 100 акций, вам нужно контрактов: {} | Cost: <b>{}</b> per 100 shares, you need {} contracts
Hozirgi narxdan eng katta zarar: {}, aksiya qancha tushmasin | Максимальный убыток от текущей цены: {}, как бы ни упала акция | Maximum loss from the current price: {}, however far the stock falls
IBKR opsion ruxsati: {}-daraja | Разрешение IBKR на опционы: уровень {} | IBKR options permission: level {}
Mos g'oya yo'q: bu muddatda savdosi yetarli strayk topilmadi. Boshqa muddatni bosing. | Подходящей идеи нет: на этот срок нет страйка с достаточной торговлей. Нажмите другой срок. | No suitable idea: no strike trades enough at this expiry. Tap another expiry.
Mos g'oya yo'q: sizda 100 ta aksiya yo'q, himoya qiladigan narsa ham yo'q. | Подходящей идеи нет: у вас нет 100 акций, защищать нечего. | No suitable idea: you do not hold 100 shares, so there is nothing to protect.
Bot tanlovi yo'q: foyda/zarari 1.5 dan past yoki risk chegarangizdan qimmat. | Выбора бота нет: прибыль/убыток ниже 1.5 или дороже вашего лимита риска. | No bot pick: profit/loss is below 1.5 or it costs more than your risk limit.
Hammasi bitta shartnoma (100 ta aksiya) uchun. Limit buyurtma qo'ying. Muddat tugashidan oldin yoping: oxirgi kun pulli opsion o'zi aksiyaga aylanadi, sotilgan opsion esa undan oldin ham bajarilishi mumkin. | Всё указано на один контракт (100 акций). Ставьте лимитную заявку. Закрывайте до истечения: в последний день прибыльный опцион сам превращается в акции, а проданный могут исполнить и раньше. | Everything is for one contract (100 shares). Use a limit order. Close before expiry: on the last day an in-the-money option turns into shares by itself, and a sold option can be assigned even earlier.
☪️ AAOIFI 21-standarti (3/13) bo'yicha aksiyaga opsion tuzish mumkin emas. Shuning uchun bu bo'lim kanalga chiqmaydi va mehmonlarga yopiq. | ☪️ По стандарту AAOIFI 21 (3/13) опционы на акции не разрешены. Поэтому раздел не выходит в канал и закрыт для гостей. | ☪️ Under AAOIFI standard 21 (3/13) options on shares are not permitted. So this section never goes to the channel and is closed to guests.
Narxlar Yahoo'dan, kechikishi mumkin. Komissiya va dividend hisobga olinmagan. Avtomatik hisob, moliyaviy maslahat emas. | Цены Yahoo, возможна задержка. Комиссия и дивиденды не учтены. Автоматический расчёт, не финансовый совет. | Prices from Yahoo, may be delayed. Commission and dividends are not included. Automatic figures, not financial advice.
<b>Call: delta, IV, ochiq pozitsiya</b> | <b>Call: дельта, IV, открытый интерес</b> | <b>Call: delta, IV, open interest</b>
! belgisi: savdosi kam yoki ask-bid farqi katta, bunday straykdan chiqish qiyin. | Знак !: мало сделок или большой спред ask-bid, из такого страйка трудно выйти. | The ! mark: thin trading or a wide ask-bid spread, such a strike is hard to get out of.
Strayk | Страйк | Strike
Opsion narxlari hozir olinmadi, birozdan keyin urinib ko'ring | Не удалось получить цены опционов, попробуйте чуть позже | Could not get option prices, try again shortly
{}: opsioni topilmadi | {}: опционы не найдены | {}: no options found
Narx o'zgardi, bu g'oya endi mos emas. Qaytadan: /opsion | Цена изменилась, эта идея больше не подходит. Заново: /opsion | The price has changed and this idea no longer fits. Again: /opsion
📋 Zanjir | 📋 Цепочка | 📋 Chain
📖 Opsion nima? | 📖 Что такое опцион? | 📖 What is an option?
🎛 <b>Opsion nima?</b> | 🎛 <b>Что такое опцион?</b> | 🎛 <b>What is an option?</b>
<b>Call</b>: aksiyani kelishilgan narxda (strayk) sotib olish huquqi. Narx o'sishiga. | <b>Call</b>: право купить акцию по оговорённой цене (страйк). На рост цены. | <b>Call</b>: the right to buy the stock at an agreed price (strike). For a rise.
<b>Put</b>: aksiyani kelishilgan narxda sotish huquqi. Narx tushishiga yoki himoyaga. | <b>Put</b>: право продать акцию по оговорённой цене. На падение или для защиты. | <b>Put</b>: the right to sell the stock at an agreed price. For a fall or for protection.
<b>Shartnoma</b>: 100 ta aksiya. $2.50 turgan opsion $250 turadi. | <b>Контракт</b>: 100 акций. Опцион с ценой $2.50 стоит $250. | <b>Contract</b>: 100 shares. An option quoted at $2.50 costs $250.
<b>Muddat</b>: shu kundan keyin opsion yo'q bo'ladi. Aksiyani kutib o'tirsa bo'ladi, opsionni yo'q. | <b>Срок</b>: после этого дня опциона нет. Акцию можно переждать, опцион нельзя. | <b>Expiry</b>: after this day the option is gone. You can wait out a stock, not an option.
<b>IV</b>: bozor kutayotgan yillik tebranish. Baland bo'lsa opsion qimmat, hisobotdan keyin odatda keskin tushadi. | <b>IV</b>: годовое колебание, которого ждёт рынок. Если высокое, опцион дорогой, после отчёта обычно резко падает. | <b>IV</b>: the yearly move the market expects. When high, options are expensive, and it usually drops sharply after earnings.
<b>Delta</b>: aksiya $1 o'zgarsa, opsion taxminan qancha o'zgarishi. | <b>Дельта</b>: насколько примерно изменится опцион, если акция изменится на $1. | <b>Delta</b>: roughly how much the option changes when the stock moves $1.
<b>Vaqt yeyishi</b>: narx joyida tursa ham opsion har kuni arzonlashadi, oxirgi oyda tezroq. | <b>Временной распад</b>: даже если цена стоит, опцион дешевеет каждый день, в последний месяц быстрее. | <b>Time decay</b>: even if price stands still, the option loses value every day, faster in the last month.
<b>Nimadan boshlash</b> | <b>С чего начать</b> | <b>Where to start</b>
Sotib olingan call, put va call spredda eng katta zarar to'langan pul. Lekin uni to'liq yo'qotish oddiy hol. | У купленных call, put и колл-спреда максимальный убыток равен оплате. Но потерять её целиком обычное дело. | With a bought call, put or call spread the maximum loss is what you paid. But losing all of it is common.
Put sotishda zarar juda katta bo'lishi mumkin. Qoplanmagan call sotishda zarar cheksiz, bot uni hech qachon taklif qilmaydi. | При продаже put убыток может быть очень большим. При продаже непокрытого call он не ограничен, бот такого никогда не предлагает. | Selling a put can lose a great deal. Selling an uncovered call has unlimited loss, and the bot never suggests it.
IBKR'da opsion uchun alohida ruxsat kerak: Settings > Trading Permissions. | В IBKR для опционов нужно отдельное разрешение: Settings > Trading Permissions. | IBKR needs a separate permission for options: Settings > Trading Permissions.
Muddat oxirida | В конце срока | At expiry
Muddat yarmida | На середине срока | Halfway to expiry
Yuqori chegara | Верхняя граница | Upper bound
Pastki chegara | Нижняя граница | Lower bound
Zararsizlik | Безубыточность | Breakeven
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
