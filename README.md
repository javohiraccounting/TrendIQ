# Investor bot

Shaxsiy Telegram bot: aksiyani kurs darslaridagi qoidalar bilan tekshiradi. Buyurtma bermaydi, IBKR hisobingizga ulanmaydi.

## Ishga tushirish

1. Telegramda @BotFather ga `/newbot` yozing va u bergan tokenni nusxalang. Tokenni hech kimga yubormang.
2. Kompyuterga Python 3.11 yoki yangisini o'rnating (python.org, Windowsda "Add to PATH" belgisini qo'ying).
3. Zipni oching. Windowsda `run.bat` ni ikki marta bosing, Mac yoki Linuxda `./run.sh`. Birinchi safar kutubxonalar yuklanadi.
4. Oyna tokenni so'raydi: qo'ying va Enter bosing. U shu papkadagi `.env` faylida saqlanadi.
5. Oynada `/start 123456` kabi kod chiqadi. Uni botingizga yuboring: shundan keyin bot faqat sizga javob beradi.

Bot oyna ochiq turganda ishlaydi. Oyna yopilsa, ogohlantirishlar ham kelmaydi.

## Kunlik skaner

Ikkita ro'yxat bering, qolganini bot o'zi qiladi:

    /qosh 1 TEVA AMZN AAPL
    /qosh 2 NVDA LLY KO

- Har birja ish kuni 18:00 da (Toshkent) hamma aksiyani tekshirib, bitta xabar yuboradi: kirishga yaqinlari, kutiladiganlari, chetlanadiganlari.
- Birja ishlayotganda har 3 daqiqada narxni kuzatadi va kirish darajasiga tushgan aksiya uchun stop, TP1 va TP2 bilan alohida xabar beradi.
- Kirish xabari shartlari: sog'lik va rentabellik qizil emas, trend tushuvchi emas, foyda/risk 1.5 dan yuqori. Oxirgi son va 0.5% kirish oralig'i bot muallifining tanlovi, `bot/scan.py` da.
- Kompyuter 18:00 da o'chiq bo'lsa, o'sha kuni bot yoqilganda tekshiradi. Kompyuter o'chiq paytda kirish xabarlari kelmaydi.

## AI hisobot (ixtiyoriy, pullik)

`/hisobot` va `/ai` Claude API bilan ishlaydi (model `claude-opus-5-6`, so'rovlar Anthropic'da 30 kun saqlanadi).

    ant auth login   # or set ANTHROPIC_API_KEY, ant CLI: https://platform.claude.com/docs/en/cli-sdks-libraries/cli/quickstart

Kalitni `.env` faylidagi `ANTHROPIC_API_KEY=` qatoriga yozish ham mumkin. Qolgan buyruqlarga kerak emas.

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

Ma'lumotlaringiz (pozitsiya, kapital) faqat shu papkadagi `bot.db` faylida. Testlar: `pip install pytest && python -m pytest`.
