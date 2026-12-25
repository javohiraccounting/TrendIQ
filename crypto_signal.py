"""Kripto signal: rejadagi 18 aktiv narxi kirish darajasiga tushganda Telegram'ga xabar yuboradi.

Hech narsa sotib olmaydi va Binance hisobingizga ulanmaydi, faqat ochiq narxlarni o'qiydi.
Faqat Python 3.9+ kerak, qo'shimcha kutubxona shart emas.

Alohida bot sifatida:  BOT_TOKEN va OWNER_ID o'zgaruvchilarini qo'yib, python crypto_signal.py
Mavjud botga qo'shish:
    signal = Signal(open_db("crypto.db"), send=lambda text: tg.send(OWNER_ID, text))
    signal.tick()                # asosiy siklda har aylanishda chaqiriladi
    javob = signal.handle(text)  # egasining xabari; None bo'lsa, buyruq bizniki emas
"""
import json
import os
import sqlite3
import time
import urllib.error
import urllib.parse
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
API = os.environ.get("BINANCE_URL") or "https://data-api.binance.vision"
STEP_MULT = 1.5  # qadam = 1.5 x ATR(14) / birinchi kirish narxi
ENTRIES = 5
MIN_ORDER = 5  # USDT, taxminiy eng kichik order

# aktiv: (ulush, 1-kirish narxi, ATR 14 kun). Manba: Portfel_rejasi.xlsx, 2026-12-22
PLAN = {
    "BTC": (0.12, 45316, 2841.02493656),
    "ETH": (0.08, 1469.84, 100.25009605),
    "SOL": (0.08, 57.36, 3.97605579),
    "BNB": (0.025, 442.47, 23.53188246),
    "LINK": (0.07, 7.54, 0.48105759),
    "AAVE": (0.04, 89.84, 6.73301069),
    "TRX": (0.025, 0.278992, 0.00521443),
    "XRP": (0.03, 0.741156, 0.04582587),
    "TAO": (0.03, 162.88, 12.49937067),
    "RENDER": (0.02, 0.97846, 0.07814381),
    "HYPE": (0.05, 64.61, 4.46927982),
    "UNI": (0.02, 4.2, 0.33599009),
    "NEAR": (0.03, 2.07, 0.24290195),
    "SUI": (0.025, 0.55117, 0.04090627),
    "AVAX": (0.015, 5.58, 0.34955035),
    "ADA": (0.01, 0.122847, 0.00823141),
    "XLM": (0.03, 0.11046, 0.0073421),
    "SYRUP": (0.10, 0.061836, 0.00712506),
}
RISKY = {"SYRUP": "juda xavfli token, savdosi kam"}

BUTTON = "🪙 Kripto"  # botdagi "📱 Ilova" tugmasi o'rniga qo'yiladi

HELP = (
    "Kripto buyruqlari:\n"
    "/kripto - hozirgi narxlar va keyingi kirishlar\n"
    "/kripto BTC - bitta aktivning 5 ta kirishi\n"
    "/olindi BTC 45000 - shu narxda sotib oldim\n"
    "/bekor BTC - oxirgi /olindi yozuvini o'chirish"
)


# ---------- Binance narxlari ----------
def fetch(path, **params):
    url = API + path + ("?" + urllib.parse.urlencode(params) if params else "")
    with urllib.request.urlopen(url, timeout=20) as r:
        return json.load(r)


def get_prices(coins):
    pairs = [c + "USDT" for c in coins]
    try:
        rows = fetch("/api/v3/ticker/price", symbols=json.dumps(pairs, separators=(",", ":")))
    except urllib.error.HTTPError as e:
        if e.code != 400:
            raise
        rows = fetch("/api/v3/ticker/price")  # bitta juftlik yopilgan bo'lsa, qolganlari ishlayversin
    found = {r["symbol"]: float(r["price"]) for r in rows}
    return {c: found[c + "USDT"] for c in coins if found.get(c + "USDT")}


def wilder_atr(candles, n=14):
    """candles: [(yuqori, past, yopilish)], eskidan yangiga, faqat yopilgan shamlar."""
    if len(candles) <= n:
        raise ValueError("ATR uchun shamlar yetarli emas")
    tr = [max(h, pc) - min(l, pc) for (_, _, pc), (h, l, _) in zip(candles, candles[1:])]
    atr = sum(tr[:n]) / n
    for x in tr[n:]:
        atr = (atr * (n - 1) + x) / n
    return atr


def get_atr(coin):
    rows = fetch("/api/v3/klines", symbol=coin + "USDT", interval="1d", limit=500)
    return wilder_atr([(float(r[2]), float(r[3]), float(r[4])) for r in rows[:-1]])  # oxirgisi hali yopilmagan


def num(x):
    if x >= 1000:
        return "{:,.0f}".format(x).replace(",", " ")
    return "%.2f" % x if x >= 10 else "%.4g" % x


# ---------- Baza ----------
def open_db(path):
    db = sqlite3.connect(path)
    db.executescript(
        """
        CREATE TABLE IF NOT EXISTS crypto_buys(id INTEGER PRIMARY KEY, coin TEXT, price REAL, atr REAL, at INTEGER);
        CREATE TABLE IF NOT EXISTS crypto_sent(coin TEXT, level INTEGER, PRIMARY KEY(coin, level));
        CREATE TABLE IF NOT EXISTS crypto_state(key TEXT PRIMARY KEY, value TEXT);
        """
    )
    return db


# ---------- Signal ----------
class Signal:
    def __init__(self, db, send, capital=None, every=60, prices=get_prices, atr=get_atr):
        self.db, self.send, self.every = db, send, every
        self.capital = float(capital or os.environ.get("KAPITAL") or 1000)
        self.prices, self.atr = prices, atr
        self.next_check = 0

    def buys(self, coin):
        return self.db.execute("SELECT price,atr FROM crypto_buys WHERE coin=? ORDER BY id", (coin,)).fetchall()

    def levels(self, coin):
        """5 ta kirish narxi. Birinchi xariddan keyin haqiqiy narx va o'sha kungi ATR asos bo'ladi."""
        first = self.buys(coin)[:1]
        price, atr = first[0] if first else PLAN[coin][1:]
        step = STEP_MULT * atr / price
        return [price * (1 - step) ** i for i in range(ENTRIES)]

    def amount(self, coin):
        return self.capital * PLAN[coin][0] / ENTRIES

    def tick(self):
        """Vaqti kelgan bo'lsa narxlarni tekshiradi va yangi signallarni bitta xabarda yuboradi."""
        if time.monotonic() < self.next_check:
            return
        self.next_check = time.monotonic() + self.every
        try:
            prices = self.prices(list(PLAN))
        except (OSError, ValueError, KeyError) as e:
            print("Narx olinmadi, keyingi safar qayta uriniladi:", e)
            return
        blocks, marks = [], []
        for coin, price in prices.items():
            sent = {r[0] for r in self.db.execute("SELECT level FROM crypto_sent WHERE coin=?", (coin,))}
            done = max(sent | {len(self.buys(coin))})
            hit = [i for i, lv in enumerate(self.levels(coin), 1) if price <= lv and i > done]
            if hit:
                blocks.append(self.describe(coin, hit, price))
                marks += [(coin, i) for i in hit]
        if not blocks:
            return
        self.send("🔔 Kripto signal\n\n" + "\n\n".join(blocks) +
                  "\n\nBu reja bo'yicha eslatma, sotib olish qarori sizniki. "
                  "Olsangiz, yozib qo'ying. Masalan: /olindi %s %s" % (marks[0][0], ("%.6g" % prices[marks[0][0]])))
        self.db.executemany("INSERT OR IGNORE INTO crypto_sent VALUES(?,?)", marks)  # faqat yuborilgach belgilanadi
        self.db.commit()

    def describe(self, coin, hit, price):
        n, amount = hit[-1], self.amount(coin)
        lines = ["%s: %d-kirish darajasiga tushdi" % (coin, n),
                 "Hozir %s $, daraja %s $" % (num(price), num(self.levels(coin)[n - 1])),
                 "Rejadagi summa: %s USDT" % num(amount)]
        if len(hit) > 1:
            lines.append("Narx tez tushdi: %s-kirishlar ham o'tib ketdi" % ", ".join(map(str, hit[:-1])))
        if amount < MIN_ORDER:
            lines.append("Diqqat: summa %d USDT dan kichik, Binance orderni qabul qilmasligi mumkin" % MIN_ORDER)
        if coin in RISKY:
            lines.append("Diqqat: " + RISKY[coin])
        return "\n".join(lines)

    # ---------- Buyruqlar ----------
    def handle(self, text):
        """Buyruqqa javob matni yoki None (buyruq kriptoga tegishli emas)."""
        if (text or "").strip() == BUTTON:
            return self.table()
        parts = (text or "").split()
        if not parts:
            return None
        cmd, args = parts[0].split("@")[0].lower(), parts[1:]
        if cmd not in ("/kripto", "/olindi", "/bekor"):
            return None
        coin = args[0].upper() if args else None
        if coin and coin not in PLAN:
            return "%s rejada yo'q. Rejadagilar: %s" % (coin, ", ".join(PLAN))
        if cmd == "/kripto":
            return self.one(coin) if coin else self.table()
        if cmd == "/bekor":
            return self.undo(coin) if coin else HELP
        try:
            price = float("".join(args[1:]).replace(",", ".").rstrip("$"))
        except ValueError:
            price = 0
        if not coin or not 0 < price < float("inf"):
            return "Aktiv va narxni yozing. Masalan: /olindi BTC 45000"
        return self.bought(coin, price)

    def live(self, coins):
        try:
            return self.prices(coins)
        except (OSError, ValueError, KeyError) as e:
            print("Narx olinmadi:", e)
            return {}

    def table(self):
        prices, lines = self.live(list(PLAN)), []
        if not prices:
            return "Binance narxlari hozir olinmadi, birozdan keyin qayta urinib ko'ring."
        for coin in PLAN:
            if coin not in prices:
                lines.append("%s: narx yo'q" % coin)
                continue
            n = len(self.buys(coin))
            if n >= ENTRIES:
                lines.append("%s: %s $, 5 ta kirish ham olingan" % (coin, num(prices[coin])))
                continue
            target = self.levels(coin)[n]
            gap = (target / prices[coin] - 1) * 100
            lines.append("%s: %s $, %d-kirish %s $ (%s)" % (
                coin, num(prices[coin]), n + 1, num(target), "%.1f%%" % gap if gap < 0 else "yetib keldi"))
        return "Hozirgi narx va keyingi kirish:\n" + "\n".join(lines) + "\n\n" + HELP

    def one(self, coin):
        price, n = self.live([coin]).get(coin), len(self.buys(coin))
        lines = ["%s, hozir %s" % (coin, num(price) + " $" if price else "narx olinmadi")]
        for i, lv in enumerate(self.levels(coin), 1):
            lines.append("%d-kirish: %s $%s" % (i, num(lv), " ✅ olingan" if i <= n else ""))
        lines.append("Har kirishga: %s USDT" % num(self.amount(coin)))
        if coin in RISKY:
            lines.append("Diqqat: " + RISKY[coin])
        return "\n".join(lines)

    def bought(self, coin, price):
        n = len(self.buys(coin))
        if n >= ENTRIES:
            return "%s bo'yicha 5 ta kirish ham yozilgan. Xato bo'lsa: /bekor %s" % (coin, coin)
        now = self.live([coin]).get(coin)
        if now and not 0.5 < price / now < 2:
            return "%s hozir %s $. Siz yozgan narx (%s $) juda farq qiladi, tekshirib qayta yozing." % (
                coin, num(now), num(price))
        atr, note = None, ""
        if n == 0:
            try:
                atr = self.atr(coin)
            except (OSError, ValueError, KeyError, IndexError) as e:
                print("ATR olinmadi:", e)
                atr, note = PLAN[coin][2], "\nBugungi ATR olinmadi, qadam 22-dekabrdagi ATR bilan hisoblandi."
            if STEP_MULT * atr >= price:
                return "%s uchun qadam hisoblanmadi, narxni tekshirib qayta yozing." % coin
        self.db.execute("INSERT INTO crypto_buys(coin,price,atr,at) VALUES(?,?,?,?)",
                        (coin, price, atr, int(time.time())))
        if n == 0:  # darajalar o'zgardi, eski signal belgilari endi to'g'ri emas
            self.db.execute("DELETE FROM crypto_sent WHERE coin=?", (coin,))
        self.db.commit()
        head = "Yozib qo'ydim: %s, %d-xarid, %s $." % (coin, n + 1, num(price))
        return head + (" Keyingi darajalar shu narxdan hisoblandi." if n == 0 else "") + note + "\n\n" + self.one(coin)

    def undo(self, coin):
        n = len(self.buys(coin))
        if not n:
            return "%s bo'yicha yozilgan xarid yo'q." % coin
        self.db.execute("DELETE FROM crypto_buys WHERE id=(SELECT MAX(id) FROM crypto_buys WHERE coin=?)", (coin,))
        if n == 1:
            self.db.execute("DELETE FROM crypto_sent WHERE coin=?", (coin,))
        self.db.commit()
        return "Oxirgi yozuv o'chirildi.\n\n" + self.one(coin)


# ---------- Alohida bot ----------
class Telegram:
    def __init__(self, token):
        self.base = "https://api.telegram.org/bot%s/" % token

    def call(self, method, **params):
        req = urllib.request.Request(
            self.base + method, json.dumps(params).encode(), {"content-type": "application/json"})
        with urllib.request.urlopen(req, timeout=70) as r:
            return json.load(r)["result"]

    def send(self, chat_id, text):
        for i in range(0, len(text), 4000):
            self.call("sendMessage", chat_id=chat_id, text=text[i:i + 4000])


def run():
    token, owner = os.environ.get("BOT_TOKEN", "").strip(), os.environ.get("OWNER_ID", "").strip()
    if not token:
        raise SystemExit("BOT_TOKEN yo'q.")
    tg = Telegram(token)
    db = open_db(os.path.join(os.environ.get("DATA_DIR") or HERE, "crypto.db"))
    signal = Signal(db, lambda text: tg.send(owner, text))
    row = db.execute("SELECT value FROM crypto_state WHERE key='offset'").fetchone()
    offset = int(row[0]) if row else 0
    print("Kripto bot ishga tushdi", flush=True)
    while True:
        try:
            for upd in tg.call("getUpdates", offset=offset, timeout=30, allowed_updates=["message"]):
                offset = upd["update_id"] + 1
                db.execute("INSERT OR REPLACE INTO crypto_state VALUES('offset',?)", (str(offset),))
                db.commit()
                m = upd.get("message") or {}
                if (m.get("chat") or {}).get("type") != "private":
                    continue
                uid = str(m["from"]["id"])
                if uid == owner:
                    tg.send(uid, signal.handle(m.get("text")) or HELP)
                elif not owner:
                    tg.send(uid, "Sizning ID raqamingiz: %s\nUni OWNER_ID ga yozing." % uid)
            if owner:
                signal.tick()
        except (OSError, ValueError, KeyError) as e:
            # xato matnida token bo'lishi mumkin emas: urllib faqat kod va sababni yozadi
            print("Aloqa xatosi, 5 soniyadan keyin qayta uriniladi:", e, flush=True)
            time.sleep(5)


if __name__ == "__main__":
    run()
