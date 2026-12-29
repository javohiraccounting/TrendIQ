# Investor bot

Shaxsiy Telegram bot: aksiyani kurs darslaridagi qoidalar bilan tekshiradi. Buyurtma bermaydi, IBKR hisobingizga ulanmaydi.

## Kompyuterda ishga tushirish

1. Telegramda @BotFather ga `/newbot` yozing va u bergan tokenni nusxalang. Tokenni hech kimga yubormang.
2. Kompyuterga Python 3.11 yoki yangisini o'rnating (python.org, Windowsda "Add to PATH" belgisini qo'ying).
3. Zipni oching. Windowsda `run.bat` ni ikki marta bosing, Mac yoki Linuxda `./run.sh`. Birinchi safar kutubxonalar yuklanadi.
4. Oyna tokenni so'raydi: qo'ying va Enter bosing. U shu papkadagi `.env` faylida saqlanadi.
5. Oynada `/start 123456` kabi kod chiqadi. Uni botingizga yuboring: shundan keyin bot faqat sizga javob beradi.

Bu usulda bot oyna ochiq turganda ishlaydi. Doim ishlashi uchun uni serverga qo'ying.

## Railway'da ishlatish

1. GitHub repozitoriyingizga shu papka ichidagi hamma narsani yuklang. `bot` va `seed` papka bo'lib qolishi kerak.
2. Railway'da xizmat > Variables: `TELEGRAM_BOT_TOKEN` ni qo'shing. AI kerak bo'lsa, `GEMINI_API_KEY` va/yoki `DEEPSEEK_API_KEY` ham (pastda).
3. Start command: `python app.py`.
4. Volume ulangan bo'lsa, ma'lumotlar o'sha yerda saqlanadi (yo'li avtomatik topiladi).
5. Deploy Logs'da `/start 123456` kodi chiqadi, uni botga yuboring.

Bot bir vaqtda faqat bitta joyda ishlasin: Railway'da yoqilsa, kompyuterdagisini yoping. `.env` faylini GitHub'ga yuklamang.

## Kunlik skaner

Siz yuborgan 524 ta ticker 1-ro'yxatga oldindan joylangan (`seed/watchlist.txt`), hech narsa yozish shart emas. 2-ro'yxat bo'sh: xohlagan aksiyalaringiz uchun.

    /qosh 2 NVDA LLY KO
    /ochir 1 QQQ
    /kuch 5

- Har birja ish kuni 18:00 da (Toshkent) hammasini tekshirib, eng kuchli kirishlarni bitta xabarda yuboradi.
- Birja ishlayotganda narxni kuzatadi: kirishga 3% dan yaqinlarini har 3 daqiqada, qolganini 15 daqiqada. Kirish darajasiga tushganlari uchun stop, TP1 va TP2 bilan xabar beradi. Bir vaqtda tushganlari bitta xabarda keladi.
- Kirish xabari shartlari: sog'lik va rentabellik qizil emas, trend tushuvchi emas, foyda/risk 1.5 dan yuqori, kamida 4 ta darvoza yashil (`/kuch` bilan o'zgaradi). Chegaralar bot muallifining tanlovi, `bot/scan.py` da.
- Fondlar (QQQ, VOO) va obligatsiya qog'ozlarida hisobot yo'q: ular bo'yicha signal faqat texnik holatga qarab keladi.
- Moliyaviy ma'lumot saqlanadi va haftada bir yoki hisobot chiqqanda yangilanadi, narx har safar yangi olinadi.
- Bot 18:00 da o'chiq bo'lsa, o'sha kuni yoqilganda tekshiradi. O'chiq paytda kirish xabarlari kelmaydi.

## AI (ixtiyoriy): Gemini va DeepSeek

`/hisobot`, `/ai`, yangiliklar va grafik tahlili AI bilan ishlaydi. Qolgan buyruqlarga AI kerak emas.

Railway > Variables:

| Nomi | Qiymati |
|---|---|
| `GEMINI_API_KEY` | aistudio.google.com/apikey dan bepul kalit |
| `DEEPSEEK_API_KEY` | platform.deepseek.com > API keys dan kalit (`sk-` bilan boshlanadi), balans to'ldiriladi |
| `AI_PROVIDER` (ixtiyoriy) | `auto`: avval bepul Gemini, uning limiti tugasa yoki ishlamasa DeepSeek. `deepseek`: avval DeepSeek, ishlamasa Gemini. `gemini`: faqat Gemini |
| `DEEPSEEK_MODEL` (ixtiyoriy) | `deepseek-flash` (standart, arzon, rasm o'qiydi) yoki `deepseek-v4-pro` (rasm o'qimaydi) |
| `DEEPSEEK_EFFORT` (ixtiyoriy) | o'ylash darajasi: `none` (eng arzon), `low`, `high`, `max` |

Bitta kalit bo'lsa, faqat o'sha ishlaydi. DeepSeek internetdan qidirmaydi: hisobotda bot raqamlari va Yahoo yangiliklariga tayanadi, manbalar oxirida yoziladi.

DeepSeek V4.1 Flash narxi (2026-yil dekabr): 1 mln token kirish $0.15-0.30, chiqish $0.60-1.20. Toshkent vaqti bilan 06:00-09:00 va 11:00-15:00 (dushanba-juma) narx ikki baravar. Uzun `/hisobot` taxminan $0.01-0.03, qisqa savol $0.001 atrofida. DeepSeek o'z maxfiylik siyosatida ma'lumotni Xitoyda saqlashini yozgan.

## Qoidalar

| Darvoza | Asosiy shartlar |
|---|---|
| Sog'lik | D/E < 2, Current Ratio > 1, foiz qoplash > 3x, FCF 3 yil ijobiy, Z-Score |
| Rentabellik | ROE, ROIC > WACC, marja trendi, FCF / sof foyda |
| O'sish | tushum, EPS va FCF o'sishi, aksiya soni |
| Narx | DCF, Graham, Lynch, RIM; xavfsizlik chegarasi > 25% |
| Xavf | xavf bali, bitta aksiyaga eng ko'pi 10% |
| Aqlli pul | institutsional ulush, insayderlar, analitiklar, moat belgilari |
| Texnik | SMA, RSI, MACD, bulut, hajm, foyda/risk |

Sog'lik yoki rentabellik qizil bo'lsa: CHETLANG. Yettalasi yashil bo'lsa: SOTIB OLSA BO'LADI. Qolgan holda: KUTING. Ma'lumot yetishmasa, bot hech qachon "sotib ol" demaydi.

Umumiy ball: qiymat 35%, fundamental 30%, aqlli pul 20%, analitiklar 15%.

Darslarda aniq raqam berilmagan joylar bor, ularni bot muallifi tanlagan: ulush pog'onalari (10/7/4/2%) va ba'zi ball chegaralari. `bot/gates.py` da o'zgartirsa bo'ladi.

## Cheklovlar

- Ma'lumot Yahoo Finance'dan (norasmiy, bepul), kechikishi yoki xato bo'lishi mumkin. Muhim raqamni kompaniya hisobotidan tekshiring.
- Ogohlantirishlar faqat AQSH birjasi ishlaganda, har 3 daqiqada tekshiriladi. Ular stop order o'rnini bosmaydi.
- Bir martalik xarajati ko'p kompaniyalarda (masalan TEVA) modellar juda past chiqadi: `/qiymat` da o'z FCF raqamingizni bering.
- Yahoo ko'p so'rovda vaqtincha cheklaydi (429). Shunda bot narx va hisobotlar bilan qisman tahlil beradi va buni yozib qo'yadi.
- Faqat dollarda savdo qilinadigan aksiyalar.

Ma'lumotlaringiz (pozitsiya, kapital) faqat `bot.db` faylida (serverda volume ichida). Testlar: `pip install pytest && python -m pytest`.
