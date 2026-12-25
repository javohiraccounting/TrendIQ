"""Darslik: 9 ta dars. Matni shu yerda, slaydlari (PDF) esa botga Telegramdan yuboriladi va bot.db yonida saqlanadi."""
from __future__ import annotations

import io
import re
import zipfile
from dataclasses import dataclass
from pathlib import Path

MAX = 20_000_000       # Telegram bot shundan katta faylni yuklab ololmaydi


@dataclass(frozen=True)
class Lesson:
    title: str
    file: str       # fayl nomidagi belgi (regex)
    text: str


ALL = [Lesson(*x) for x in (
("Investor tafakkuri va fundamental tahlil", "tafakkur", """<b>Aksiya bu biznesga egalik</b>
Apple aksiyasini olsangiz, har bir sotilgan iPhone'dan kichik ulush sizniki. Qisqa muddatda narxni his-tuyg'u, uzoq muddatda foyda belgilaydi. GameStop 2021-yilda shov-shuv bilan uchib, qaytib tushdi. Apple esa foydasi o'sgani uchun yillab o'sdi.

<b>Uch falsafa</b>
• <b>Value:</b> arzon sifat. Past P/E va P/B, xavfsizlik chegarasi. Graham, Buffett.
• <b>Growth:</b> tez o'sish. EPS yiliga 15% dan yuqori. Lynch, Fisher.
• <b>GARP:</b> sifatli o'sish adolatli narxda. Kurs shu yo'lni tavsiya qiladi.

<b>PEG</b>
P/E ni EPS o'sishiga bo'ling. P/E 30 va o'sish 30% bo'lsa PEG 1, adolatli. O'sish 15% bo'lsa PEG 2, qimmat.

<b>Boshlovchining 5 xatosi</b>
Shov-shuvga ishonish, hisobotni ko'rmaslik, bitta metrikaga tayanish, sohani hisobga olmaslik, tizimsizlik.

<b>Oltin qoidalar</b>
Tengdosh bilan solishtiring, 5-6 metrikani birga ko'ring, trendga qarang, FCF ni foyda bilan solishtiring, "nima noto'g'ri ketishi mumkin?" deb so'rang, 3-5 sohaga tarqating, sabr qiling.

<b>Vaqt kuchi</b>
$10 000 yiliga 10% bilan 30 yilda taxminan $174 000 bo'ladi.

<b>Vazifa</b>
3 ta kompaniya tanlab, har biri value, growth yoki GARP ekanini va sababini yozing."""),
("Moliyaviy hisobotlarni o'qish", "hisobot", """<b>Qayerdan olinadi</b>
AQSH kompaniyalari yillik 10-K va choraklik 10-Q hisobotini SEC'ga topshiradi, ular sec.gov/edgar da bepul. Qulayrog'i Yahoo Finance, Financials bo'limi.

<b>Uchta hujjat</b>
• <b>Income Statement (film):</b> davr ichida qancha topdi. Tushum, yalpi foyda, operatsion foyda, sof foyda.
• <b>Balance Sheet (surat):</b> bir kundagi holat. Aktivlar = majburiyatlar + kapital. Uy $300 000, ipoteka $200 000 bo'lsa, sizniki $100 000.
• <b>Cash Flow (haqiqat detektori):</b> naqd pul qayerdan kelib, qayerga ketdi.

<b>Marjalar, yaxshi daraja</b>
Yalpi 40% dan, operatsion 20% dan, sof 15% dan yuqori. Apple har $100 tushumdan taxminan $25 sof foyda qoldiradi.

<b>Eng muhim raqam: FCF</b>
Operatsion pul oqimi - CapEx. Kompaniya $500 mln foyda ko'rsatib, FCF -$150 mln bo'lsa, bu xavf belgisi. Foyda fikr, naqd pul fakt.

<b>Dastlabki filtr</b>
Kapital $500 mln dan yuqori, 4 chorak tushumi bor, kuniga 100 ming aksiyadan ko'p savdo, kamida 3 yillik tarix.

<b>Vazifa</b>
Bitta kompaniyaning tushumi, sof foydasi, jami qarzi, operatsion pul oqimi va FCF ini yozib oling."""),
("Kompaniya sog'ligi", "sogli", """<b>Nega birinchi tekshiruv</b>
Kompaniya yomon chorakdan omon qoladi, to'lov qobiliyatini yo'qotsa qolmaydi. Sog'likdan o'tmasa, o'sishini ko'rish shart emas.

<b>6 ko'rsatkich</b>
• <b>D/E</b> (qarz / kapital): 1 dan past yaxshi, 2 dan yuqori xavfli. Sohaga qarab o'zgaradi.
• <b>Current Ratio</b> (joriy aktiv / joriy majburiyat): 1.5-3 yaxshi, 1 dan past xavfli. 5 dan yuqorisi pul bekor turganini bildirishi mumkin.
• <b>Interest Coverage</b> (EBIT / foiz): 10 dan yuqori a'lo, 3 dan past xavf zonasi.
• <b>FCF:</b> kamida 3 yil ketma-ket ijobiy.
• <b>FCF Yield</b> (aksiyaga FCF / narx): 5% dan yuqori jozibali.
• <b>Altman Z-Score:</b> 2.99 dan yuqori xavfsiz, 1.81 dan past xavfli. Asli ishlab chiqarish kompaniyalari uchun yaratilgan.

<b>Taqqoslash</b>
Darsda Microsoft: qarzi kam, foizni 35 marta qoplaydi, FCF barqaror. WeWork: kapitali manfiy, foizni qoplay olmaydi, FCF manfiy. WeWork 2023-yilda bankrot bo'ldi.

<b>Yo'nalish muhim</b>
FCF hali ijobiy, lekin har yili kamayayotgan bo'lsa, bu ogohlantirish.

<b>Vazifa</b>
Botda ticker oching, "Sog'lik" tugmasini bosing va raqamlarni Yahoo'dagi balans bilan solishtiring."""),
("Kompaniya rentabelligi", "rentabel", """<b>Tushum katta degani yaxshi degani emas</b>
A: tushum $10 mlrd, foyda $100 mln, marja 1%. B: tushum $2 mlrd, foyda $500 mln, marja 25%. B ancha yaxshi biznes. Darsda Walmart tushumi Apple'nikidan katta, foydasi esa bir necha marta kam.

<b>ROIC, eng muhimi</b>
NOPAT / (qarz + kapital - naqd pul). Har qo'yilgan dollardan necha sent qaytadi. 15% dan yuqori a'lo, 10% dan past ehtiyot. WACC'dan yuqori bo'lsa, kompaniya qiymat yaratyapti.

<b>ROE va tuzog'i</b>
Sof foyda / kapital. 15-25% yaxshi, lekin qarz kapitalni kamaytirib ROE'ni shishiradi. DuPont manbasini ochadi:
ROE = sof marja x aktiv aylanmasi x kapital ko'paytuvchi. Uchinchisi katta bo'lsa, o'sish qarz hisobidan.

<b>ROA</b>
Sohaga juda bog'liq: dasturiy ta'minotda 15-25%, bankda 1-2% normal.

<b>Cash Conversion</b>
FCF / sof foyda. 0.8 dan yuqori sog'lom, 0.5 dan past qizil bayroq.

<b>Trend</b>
14% ga ko'tarilayotgan marja 18% ga tushayotganidan yaxshiroq. Yalpi marja tushsa, narxlash kuchi yo'qolayotgan bo'lishi mumkin.

<b>Vazifa</b>
Bitta kompaniyaning 3 yillik operatsion marjasini yozing: o'syaptimi, turibdimi, tushyaptimi?"""),
("Kompaniya o'sishi", "osish", """<b>Nega muhim</b>
Uzoq muddatda aksiya narxi foyda o'sishiga ergashadi. Lekin tezlikdan ham sifati muhim.

<b>Ko'rsatkichlar</b>
• <b>Tushum o'sishi:</b> soxtalashtirish qiyinroq. Yiliga 10-20% kuchli, 20% dan yuqori tez.
• <b>EPS o'sishi:</b> 10-25% kuchli. Tushum bilan solishtiring.
• <b>FCF o'sishi:</b> tushum bilan birga borishi kerak.
• <b>Operatsion marja:</b> kengaysa, biznes samaraliroq bo'lyapti.
• <b>SGR</b> = ROE x (1 - dividend ulushi): qarzsiz qancha o'sa oladi. 15% dan yuqori kuchli.
• <b>BVPS:</b> yildan yilga o'ssa, haqiqiy boylik yig'ilyapti.

<b>Tushum va marja birga</b>
Ikkalasi o'ssa eng yaxshisi. Tushum o'sib marja qisqarsa, o'sish qimmatga tushyapti. Ikkalasi pasaysa, biznes yomonlashyapti.

<b>Buyback tuzog'i</b>
Tushum 2% o'sdi, aksiya soni 12% kamaydi, EPS 17% o'sdi. Raqam chiroyli, biznes esa turibdi.

<b>Tezlashuv</b>
EPS o'sishi 15, 20, 25, 30% bo'lsa tezlashyapti. 30, 25, 20, 15% bo'lsa so'nyapti, garchi raqamlar hali yaxshi ko'rinsa ham.

<b>Boylik mashinasining 4 sharti</b>
Tushum 10% dan tez o'sadi, marja kengayadi, FCF o'sadi, ROIC 15% dan yuqori.

<b>Vazifa</b>
Bitta kompaniyaning 5 yillik tushum CAGR'ini hisoblang: (oxirgi / birinchi)^(1/yillar) - 1. EPS shu bilan mosmi?"""),
("Aksiya qiymati", "qiymat", """<b>Narx va qiymat</b>
Narx siz to'laydigan pul, qiymat evaziga oladigan narsangiz.

<b>4 model</b>
• <b>DCF:</b> 5 yillik FCF prognozi va undan keyingi qiymat WACC bilan bugunga keltiriladi, naqd pul qo'shilib qarz ayriladi, aksiyalar soniga bo'linadi. Abadiy o'sish 2-3% dan oshmasin. Har doim yomon, o'rta va yaxshi holatni hisoblang.
• <b>Graham:</b> EPS x (8.5 + 2g). Ehtiyotkor chegara: ildiz(22.5 x EPS x BVPS).
• <b>Lynch:</b> EPS x o'sish foizi. EPS $5, o'sish 20% bo'lsa $100.
• <b>RIM:</b> kitob qiymati + kapital xarajatidan ortiq foyda. Bank va sug'urta uchun qulay.

<b>Kelishuv qidiring</b>
To'rttasi ham "arzon" desa ishonch yuqori. Natijalar tarqoq bo'lsa, taxminlaringizni qayta ko'ring.

<b>Xavfsizlik chegarasi</b>
(Qiymat - narx) / qiymat. Qiymat $150 bo'lsa: narx $100 da 33%, yetarli. $140 da 7%, kutish kerak. Kamida 25-30% talab qiling, chunki taxminda ham xato bo'ladi.

<b>Qaror</b>
Sog'lik yaxshi, ROIC 10% dan va CCR 0.8 dan yuqori, tushum va EPS o'syapti, chegara 25% dan katta bo'lsa, sotib olsa bo'ladi. Birinchi ikkitasidan o'tmasa chetlang, narx qimmat bo'lsa kuting.

<b>Vazifa</b>
Botda /qiymat TEVA 8 9 ni yuboring, keyin o'sishni 4 ga tushiring. Natija qancha o'zgardi? DCF taxminga shunchalik sezgir."""),
("Narx to'g'rimi", "togrimi", """<b>Oltin qoida</b>
Raqamning o'zi hech narsa demaydi. P/E 30 bank uchun qimmat, dasturiy ta'minot uchun oddiy hol. Faqat soha medianasi bilan solishtiring.

<b>6 ko'rsatkich</b>
• <b>P/E:</b> $1 foyda uchun necha dollar. Birinchi tekshiruv. Forward P/E kelasi yilga qaraydi.
• <b>PEG:</b> o'sishni hisobga oladi. 1 dan past arzon, 2 dan yuqori qimmat.
• <b>EV/EBITDA:</b> qarzni ham hisobga oladi. Odatda 6-15.
• <b>P/FCF:</b> haqiqiy naqd pulga nisbatan. 15 dan past yaxshi, 30 dan yuqori qimmat.
• <b>P/B:</b> bank va aktivga boy kompaniyalar uchun. 1 dan past bo'lsa sababini qidiring.
• <b>P/S:</b> hali foydasi yo'q kompaniyalar uchun.

<b>PEG misoli</b>
A: P/E 30, o'sish 40%, PEG 0.75. B: P/E 10, o'sish 5%, PEG 2. Past P/E'li B aslida qimmatroq. Lekin prognoz xato bo'lsa, PEG ham xato.

<b>Percentil reyting</b>
20 ta tengdoshdan 16 tasining P/E'si yuqoriroq bo'lsa, siz 80-percentildasiz. Eng yaxshi 10% ga 5 ball, keyingilariga 4, 3, 2, 1.

<b>Ko'p uchraydigan xato</b>
Boshqa soha bilan solishtirish, bitta ko'rsatkichga ishonish, zarar ko'rayotgan kompaniyaga P/E qo'llash.

<b>Vazifa</b>
Bir sohadan 3 ta kompaniya olib, P/E, PEG va P/FCF jadvalini tuzing."""),
("Nima noto'g'ri ketishi mumkin", "notogri|xavf|havf", """<b>Savolni almashtiring</b>
Yangi investor "qancha ishlayman?" deydi. Tajribalisi "qancha yo'qotishim mumkin?" deb boshlaydi.

<b>Uch qatlam</b>
1. <b>Kompaniya:</b> beqaror foyda, qarz, bitta mijoz, boshqaruv, buxgalteriya.
2. <b>Soha:</b> siklik talab, yangi qoidalar, texnologik almashinuv, raqobat.
3. <b>Makro:</b> foiz stavkasi, valyuta, xomashyo, geosiyosat. Buni diversifikatsiya to'liq yo'qotmaydi.

<b>O'lchash</b>
• <b>Beta:</b> 1.5 bo'lsa, bozor 10% tushganda aksiya taxminan 15% tushadi. Kurs balli: 0.5-0.9 da 10 ball, 1.0-1.2 da 7, 1.3-1.5 da 4, undan yuqorida 1.
• <b>Foyda o'zgaruvchanligi:</b> EPS og'ishi / o'rtacha EPS. 0.3 dan past barqaror, 0.5 dan yuqori xavfli.
• <b>Mijoz ulushi:</b> bitta mijoz 40% dan ko'p bo'lsa juda xavfli. 10-K da yoziladi.
• <b>Suyultirish:</b> aksiya soni yiliga 2% dan ko'p o'ssa, ulushingiz kichrayadi.

<b>Buxgalteriya bayroqlari</b>
Debitorlik tushumdan tez o'syapti; inventar tannarxdan tez o'syapti; pul oqimi foydadan ancha past; "bir martalik" xarajat har yili takrorlanadi; auditor almashgan yoki hisobot kechikkan.

<b>Pozitsiya hajmi</b>
Bitta aksiya 10% dan oshmasin. Xavf yuqori bo'lsa, ulush undan ham kichik.

<b>Vazifa</b>
Portfelingizdagi bitta kompaniya uchun uch qatlamdan bittadan xavf yozing."""),
("Yakuniy xulosa va workflow", "workflow", """<b>3 bosqich</b>
<b>1. Tez skan.</b> Tushum bormi, foyda bormi, o'syaptimi, qarz xavfsizmi, risk boshqariladimi? Qizil bo'lsa, vaqt sarflamang.
<b>2. Chuqur tahlil.</b> Biznesni tushunish, hisobotlar, sog'lik, rentabellik, o'sish, qiymat, narx, xavf, aqlli pul.
<b>3. Vaqt va qaror.</b> Texnik tahlil kirish paytini aytadi.

<b>Ball vaznlari</b>
Baholash 35%, fundamental 30%, aqlli pul 20%, analitiklar 15%. Bot ham shu vaznlardan foydalanadi.

<b>Aqlli pul va himoya</b>
13F hisoboti har chorakda, 45 kungacha kechikib chiqadi, shuning uchun u asosiy dalil emas, qo'shimcha belgi. Himoya xandaqlari: almashish qiyinligi, tarmoq ta'siri, arzon tannarx, brend va patent, ko'lam.

<b>Texnik vaqt</b>
Narx SMA 50/100/200 dan yuqorimi? RSI 70 dan yuqori qizigan, 30 dan past sovigan. MACD momentumni ko'rsatadi. Fundamental nimani, texnik qachonni aytadi.

<b>Qaror daraxti</b>
Sog'lik, rentabellik, o'sish, narx (chegara 25% dan yuqori), xavf, aqlli pul, texnik vaqt. Hammasi "ha" bo'lsa, sotib olsa bo'ladi. Bittasi "yo'q" bo'lsa, chetlang yoki kuting. "Yo'q" deyish ham strategiya.

<b>Botda</b>
Ticker yozsangiz, shu 7 darvoza avtomatik tekshiriladi.

<b>Vazifa</b>
Bitta kompaniyani boshidan oxirigacha shu tartibda tekshiring va qaroringizni bir gapda yozing."""),
)]


def match(name: str) -> int | None:
    """Fayl nomidan dars raqami: "Kompaniya Sog'ligini Tekshirish.pptx" -> 3."""
    n = re.sub(r"[^a-z0-9.]", "", Path(name).name.lower())
    return next((i for i, x in enumerate(ALL, 1) if re.search(x.file, n)), None)


def find(folder: Path, n: int) -> Path | None:
    return next((p for ext in ("pdf", "pptx") if (p := folder / f"{n}.{ext}").exists()), None)


def save(folder: Path, name: str, blob: bytes) -> list[int]:
    """PDF, PPTX yoki ular solingan ZIP ni saqlaydi. Qaysi darslar saqlanganini qaytaradi."""
    if name.lower().endswith(".zip"):
        try:
            with zipfile.ZipFile(io.BytesIO(blob)) as z:
                items = [(i.filename, z.read(i)) for i in z.infolist()[:50]
                         if not i.is_dir() and i.file_size <= MAX and not i.filename.lower().endswith(".zip")]
        except (zipfile.BadZipFile, RuntimeError, NotImplementedError):
            return []
    else:
        items = [(name, blob)]
    done = []
    for title, body in items:
        n, ext = match(title), Path(title).suffix.lower().lstrip(".")
        if n and body.startswith({"pdf": b"%PDF", "pptx": b"PK"}.get(ext, b"?")):
            folder.mkdir(parents=True, exist_ok=True)
            (folder / f"{n}.{ext}").write_bytes(body)
            done.append(n)
    return sorted(set(done))
