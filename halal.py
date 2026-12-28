"""AAOIFI 21-Shariat standarti (3/4-band) bo'yicha saralash. Fatvo emas.

Standart: foizli qarz va foizli omonat bozor kapitalizatsiyasining 30% idan, taqiqlangan daromad jami daromadning 5% idan
oshmasin (3/4/2 - 3/4/4), oxirgi hisobot olinadi (3/4/5), harom ulush poklanadi (3/4/6). Asosiy faoliyat ham halol bo'lishi shart.
Yahoo'da yo'q narsa (omonatning foizli qismi, foizdan boshqa harom daromad) "mos" deb o'tkazilmaydi, natijada ochiq aytiladi.
"""
from __future__ import annotations

from .model import Company, Num

OK, CHECK, NO = "mos", "tekshir", "nomos"
LIMIT, INCOME_LIMIT = 0.30, 0.05
DEPOSIT_RATE = 0.05         # foiz daromadi ko'rsatilmagan bo'lsa, pul va qog'ozlar ko'pi bilan shuncha keltiradi deb olinadi
FORBIDDEN = ("bank", "insurance", "capital markets", "mortgage", "asset management", "brewers",
             "wineries", "tobacco", "gambling", "casino", "financial conglomerates", "healthcare plans")
UNCLEAR = ("entertainment", "restaurants", "lodging", "defense", "discount stores", "department stores", "grocery", "packaged foods",
           "food distribution", "farm products", "broadcasting", "internet content", "internet retail", "pharmaceutical retailers",
           "electronic gaming", "travel", "airlines", "financial data", "credit services", "reit", "conglomerates", "shell companies")
# Yahoo sohasi toza ko'rinadi, lekin faoliyatining bir qismi shubhali: hisobotini odam ko'rishi kerak
KNOWN = {
    "CHYM": "bank xizmatlari va qarz berish", "INTU": "kichik biznesga kredit berish", "HQY": "mijoz omonatlaridan foiz daromadi", "CASY": "do'konlarida alkogol va tamaki sotiladi",
    "SONY": "kino, musiqa va o'yinlar", "CVNA": "avtokreditlar", "APP": "o'yin va reklama tarmog'i", "SHOP": "savdogarlarga avans va kreditlar",
    "MSTR": "asosan bitcoin va qarz", "KSPI": "bank va kreditlar", "PSN": "mudofaa buyurtmalari", "PLTR": "mudofaa buyurtmalari", "BAH": "mudofaa buyurtmalari", "CACI": "mudofaa buyurtmalari",
    "LDOS": "mudofaa buyurtmalari", "SAIC": "mudofaa buyurtmalari", "MMS": "mudofaa va davlat buyurtmalari", "TDY": "mudofaa buyurtmalari", "OSK": "harbiy texnika",
    "BBY": "xarid kreditlari va o'yinlar", "JKHY": "banklar uchun dasturlar", "ACIW": "banklar uchun dasturlar", "ALKT": "banklar uchun dasturlar", "QTWO": "banklar uchun dasturlar",
    "NCNO": "banklar uchun kredit dasturlari", "GWRE": "sug'urta kompaniyalari uchun dasturlar", "CCC": "sug'urta kompaniyalari uchun dasturlar", "MUSA": "do'konlarida alkogol va tamaki sotiladi",
    "ARKO": "do'konlarida alkogol va tamaki sotiladi", "SRAD": "qimor kompaniyalari uchun ma'lumot xizmati", "DAVE": "bank xizmatlari va qarz berish",
    "TOST": "savdogarlarga avans va kreditlar", "ADP": "mijozlar pulidan foiz daromadi", "PAYC": "mijozlar pulidan foiz daromadi", "PAYX": "mijozlar pulidan foiz daromadi",
    "AGYS": "mehmonxona va kazinolar uchun dasturlar", "JOE": "mehmonxona va dam olish joylari", "HBNB": "mehmonxona va dam olish joylari", "CCEP": "alkogolli ichimliklar ham sotadi",
    "SNA": "asbob xaridorlariga kredit berish", "PLUS": "uskunalarni kreditga berish",
    "TTMI": "mudofaa buyurtmalari", "LASR": "mudofaa buyurtmalari", "OPLN": "avtokreditlar", "IDT": "savdogarlarga avans va kreditlar",
    "GRND": "tanishuv ilovasi", "OSW": "kruiz kemalari va kurortlardagi xizmatlar", "OMAB": "aeroportlardagi mehmonxona va do'konlar", "CVCO": "uy xaridorlariga kredit va sug'urta",
    "APPF": "ijarachilar uchun sug'urta xizmati", "FTDR": "uy jihozlari uchun sug'urtaga o'xshash kafolat", "EXLS": "sug'urta kompaniyalari uchun xizmatlar", "RELY": "pul o'tkazmasi mijozlariga avans",
    "MGNI": "reklama tarmog'i", "TR": "mahsulotlarida jelatin bo'lishi mumkin",
    "QNST": "sug'urta va kredit kompaniyalari uchun reklama", "CRTO": "reklama tarmog'i", "PUBM": "reklama tarmog'i", "TH": "mehmonxona va dam olish joylari",
    "LSPD": "savdogarlarga avans va kreditlar", "FEIM": "mudofaa buyurtmalari", "AMSC": "mudofaa buyurtmalari",
    "LVMUY": "alkogolli ichimliklar ham sotadi", "CHLSY": "alkogolli shokoladlar ham sotadi", "MHVIY": "mudofaa buyurtmalari", "IHICY": "mudofaa buyurtmalari",
    "NECPY": "mudofaa buyurtmalari", "MIELY": "mudofaa buyurtmalari", "GHM": "mudofaa buyurtmalari", "XTND": "mudofaa buyurtmalari",
    "TLS": "mudofaa buyurtmalari", "SIEGY": "uskunalarni kreditga berish", "EXPGY": "qarz beruvchilar uchun kredit tarixi xizmati", "NRILY": "banklar uchun dasturlar",
    "MITK": "banklar uchun dasturlar", "OSPN": "banklar uchun dasturlar", "NCBDY": "o'yinlar va multfilmlar", "ACB": "kannabis",
    "LEGH": "uy xaridorlariga kredit va sug'urta", "SKY": "uy xaridorlari va dilerlarga kredit", "ZTO": "hamkor kompaniyalarga kredit berish", "DSP": "reklama tarmog'i", "PUBGY": "reklama tarmog'i", "MLSPF": "mudofaa buyurtmalari",
    "OLCLY": "mehmonxona va dam olish joylari", "ANYYY": "aeroportlardagi mehmonxona va do'konlar", "DRPRY": "avtokreditlar", "BGIN": "kriptovalyuta qazish uskunalari"}


def caps(c: Company) -> list[float]:
    """Joriy kapitalizatsiya va narx tarixi bo'yicha o'rtachasi (ba'zi skrinerlar o'rtachani oladi)."""
    if not c.market_cap:
        return []
    if c.history is None or not c.price or len(c.history) < 120:
        return [c.market_cap]
    return [c.market_cap, c.market_cap * float(c.history["Close"].mean()) / c.price]


def debt_check(c: Company, cap: list[float]) -> tuple[str, str]:
    debt = c.last("debt")
    if not cap or debt is None:
        return CHECK, "Foizli qarz: ma'lumot yo'q"
    now, core = debt / cap[0], [(debt - min(c.last("lease") or 0, debt)) / x for x in cap]
    text = f"Foizli qarz: kapitalizatsiyaning {now:.1%} qismi, chegara 30%"
    if min(core) > LIMIT:
        return NO, text
    year = next((x for x in reversed(c.annual.get("debt") or []) if x is not None), None)
    if year and debt < year / 2 and year / cap[0] > LIMIT:      # Yahoo choraklikda qarzning bir qismini tashlab ketadi (masalan VONOY, VFS)
        return CHECK, text + f". Yillik hisobotda esa {year / cap[0]:.1%}, raqamlar bir-biriga mos emas"
    if max(core) > LIMIT:
        return CHECK, text + f". O'rtacha kapitalizatsiya bo'yicha {debt / cap[1]:.1%}, ya'ni chegara atrofida"
    if max(debt / x for x in cap) > LIMIT:
        return CHECK, text + ". Ijara majburiyatisiz chegaradan past"
    return OK, text


def cash_check(c: Company, cap: list[float]) -> tuple[str, str]:
    cash = c.last("cash")
    if not cap or cash is None:
        return CHECK, "Foizli omonat: ma'lumot yo'q"
    r = [(cash + (c.last("invest") or 0)) / x for x in cap]
    text = f"Foizli omonat: pul va qog'ozlar jami {r[0]:.1%}, chegara 30%"
    return (CHECK, text + ". Qancha qismi foizli ekani ko'rsatilmagan") if max(r) > LIMIT else (OK, text)


def income_check(c: Company) -> tuple[str, str, Num]:
    """Foiz daromadi. Uchinchi qiymat: poklash uchun yillik summa (faqat hisobotda ko'rsatilgan bo'lsa)."""
    rev, got, cash = c.last("revenue"), c.last("int_income"), c.last("cash")
    if not rev or rev <= 0:
        return CHECK, "Foiz daromadi: tushum yo'q, ulushini hisoblab bo'lmaydi", None
    if got is not None and got >= 0:
        return NO if got / rev > INCOME_LIMIT else OK, f"Foiz daromadi: tushumning {got / rev:.1%} qismi, chegara 5%", got
    if cash is None:
        return CHECK, "Foiz daromadi: ma'lumot yo'q", None
    top = (cash + (c.last("invest") or 0)) * DEPOSIT_RATE / rev
    return (CHECK if top > INCOME_LIMIT else OK), f"Foiz daromadi: hisobotda alohida yo'q, taxminan ko'pi bilan {top:.1%}, chegara 5%", None


def screen(c: Company) -> dict:
    """Natija: holat, sabab, mezonlar (holat, matn), ikki nisbat va bitta aksiyaga poklash summasi."""
    cap, ind = caps(c), c.industry.lower()
    if any(w in ind for w in FORBIDDEN):
        field = NO, f"Soha: {c.industry}. Asosiy faoliyati foiz, sug'urta, alkogol, tamaki yoki qimor bilan bog'liq"
    elif not ind:
        field = CHECK, "Soha: ma'lumot yo'q"
    elif any(w in ind for w in UNCLEAR):
        field = CHECK, f"Soha: {c.industry}. Daromadida taqiqlangan qism bo'lishi mumkin, hisobotini tekshiring"
    elif KNOWN.get(c.ticker):
        field = CHECK, f"Faoliyati: {KNOWN[c.ticker]}. Daromadida taqiqlangan qism bo'lishi mumkin, hisobotini tekshiring"
    else:
        field = OK, f"Soha: {c.industry}. Taqiqlangan sohalar ro'yxatida emas"
    *income, impure = income_check(c)
    checks = [field, debt_check(c, cap), cash_check(c, cap), tuple(income)]
    status = next((s for s in (NO, CHECK) if s in [x for x, _ in checks]), OK)
    cash = c.last("cash")
    return {"status": status, "checks": checks,
            "why": next((t for s, t in checks if s == status), "") if status != OK else "Soha va moliyaviy nisbatlar chegarada",
            "debt": c.last("debt") / cap[0] if cap and c.last("debt") is not None else None,
            "cash": (cash + (c.last("invest") or 0)) / cap[0] if cap and cash is not None else None,
            "purify": impure / c.shares if impure and c.shares and status != NO else None}
