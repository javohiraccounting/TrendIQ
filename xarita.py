"""32-versiya: bozor xaritasi (Finviz'dagi S&P 500 xaritasi ko'rinishida).

Finviz xaritasining API'si yo'q va sayti boshqa sahifa ichida ochilmaydi, shuning uchun xaritani bot o'zi chizadi: narx va kapital Yahoo'dan,
bitta so'rovda 170 tadan aksiya. Maydon - kompaniya kapitali, rang - kunlik o'zgarish. Ilova ham, /xarita rasmi ham bitta `layout` dan chiqadi.
"""
from __future__ import annotations

import asyncio
import datetime as dt
import io
import json
import logging
import time

from telegram import InlineKeyboardButton as Btn, InlineKeyboardMarkup as Kb, Update
from telegram.constants import ParseMode

from . import app as A, data, rasm
from .til import tr

log = logging.getLogger(__name__)
SITE = "https://finviz.com/map"
PART, OPEN_TTL, SHUT_TTL, REST = 170, 60, 900, 60      # bitta so'rovdagi aksiya; soniya: birja ochiq va yopiq paytda saqlash, xatodan keyin kutish
ENOUGH = 0.8            # narxi kelgan aksiyalar shundan kam bo'lsa, xarita chala: ko'rsatilmaydi
HEAD = 16               # soha nomi yoziladigan qator balandligi
# S&P 500 tarkibi (github.com/datasets/s-and-p-500-companies, 2027-01-01) va Yahoo sohalari. Ikki xil aksiyasi bor kompaniya bir marta: GOOG, FOX, NWS olinmagan
LIST = """\
# Basic Materials
Agricultural Inputs: CF
Building Materials: CRH MLM VMC
Chemicals: DOW
Copper: FCX
Gold: NEM
Specialty Chemicals: ALB APD DD ECL IFF LIN LYB PPG SHW
Steel: NUE STLD
# Communication Services
Advertising Agencies: APP OMC
Electronic Gaming & Multimedia: TTWO
Entertainment: DIS FOXA LYV NFLX NWSA SKYD TKO
Internet Content & Information: GOOGL META RDDT
Telecom Services: CHTR CMCSA ECHO T TMUS VZ
# Consumer Cyclical
Apparel Manufacturing: RL
Apparel Retail: LULU ROST TJX
Auto & Truck Dealerships: CVNA
Auto Manufacturers: F GM TSLA
Auto Parts: APTV AZO GPC ORLY
Footwear & Accessories: DECK NKE
Furnishings, Fixtures & Appliances: SN
Home Improvement Retail: HD LOW
Internet Retail: AMZN DASH EBAY
Leisure: HAS
Lodging: HLT MAR
Luxury Goods: TPR
Packaging & Containers: AMCR AVY BALL IP PKG SW
Personal Services: ROL
Residential Construction: DHI LEN NVR PHM
Resorts & Casinos: LVS MGM WYNN
Restaurants: CMG DPZ DRI MCD SBUX YUM
Specialty Retail: BBY CASY TSCO ULTA WSM
Travel Services: ABNB BKNG CCL EXPE NCLH RCL
# Consumer Defensive
Beverages - Brewers: STZ
Beverages - Non-Alcoholic: KDP KO MNST PEP
Beverages - Wineries & Distilleries: BF-B
Confectioners: HSY MDLZ
Discount Stores: COST DG DLTR TGT WMT
Farm Products: ADM BG TSN
Food Distribution: SYY
Grocery Stores: KR
Household & Personal Products: CHD CL CLX EL KMB PG
Packaged Foods: GIS HRL KHC MKC SJM
Tobacco: MO PM
# Energy
Oil & Gas E&P: APA COP DVN EOG EQT EXE FANG OXY TPL
Oil & Gas Equipment & Services: BKR HAL SLB
Oil & Gas Integrated: CVX XOM
Oil & Gas Midstream: KMI LNG OKE TRGP WMB
Oil & Gas Refining & Marketing: MPC PSX VLO
# Financial Services
Asset Management: AMP APO ARES BEN BLK BX IVZ KKR NTRS PFG RJF STT TROW
Banks - Diversified: BAC BNY C JPM WFC
Banks - Regional: CFG FITB HBAN KEY MTB PNC RF TFC USB
Capital Markets: GS HOOD IBKR MS SCHW
Credit Services: AXP COF MA PYPL SYF V
Financial Data & Stock Exchanges: CBOE CME COIN FDS ICE MCO MSCI NDAQ SPGI
Insurance - Diversified: ACGL AIG BRK-B HIG
Insurance - Life: AFL GL MET PRU
Insurance - Property & Casualty: AIZ ALL CB CINF L PGR TRV WRB
Insurance - Reinsurance: EG
Insurance Brokers: AJG AON BRO ERIE MRSH WTW
Mortgage Finance: RKT
Shell Companies: VYLR
# Healthcare
Biotechnology: INCY MRNA REGN ROIV VRTX
Diagnostics & Research: A CRL DGX DHR IDXX ILMN IQV LH MTD RVTY TMO WAT
Drug Manufacturers - General: ABBV AMGN BIIB BMY GILD JNJ LLY MRK PFE
Drug Manufacturers - Specialty & Generic: VTRS ZTS
Health Information Services: VEEV
Healthcare Plans: CI CNC CVS ELV HUM UNH
Medical Care Facilities: DVA HCA UHS
Medical Devices: ABT BSX DXCM EW GEHC MDT PODD STE SYK ZBH
Medical Distribution: CAH COR HSIC MCK
Medical Instruments & Supplies: ALGN BAX BDX COO ISRG RMD SOLV WST
# Industrials
Aerospace & Defense: AXON BA GD GE HII HONA HWM LHX LMT NOC RTX TDG TXT
Airlines: DAL LUV UAL
Building Products & Equipment: CARR JCI LII MAS TT
Conglomerates: HON MMM
Consulting Services: EFX VRSK
Electrical Equipment & Parts: BE HUBB VRT
Engineering & Construction: EME FIX J PWR
Farm & Heavy Construction Machinery: CAT DE PCAR
Industrial Distribution: FAST FERG GWW
Integrated Freight & Logistics: CHRW EXPD FDX FDXF JBHT UPS
Pollution & Treatment Controls: VLTO
Railroads: CSX NSC UNP WAB
Rental & Leasing Services: URI
Security & Protection Services: ALLE
Specialty Business Services: CPRT CTAS GPN
Specialty Industrial Machinery: AME AOS CMI DOV EMR ETN GEV GNRC IEX IR ITW NDSN OTIS PH PNR ROK XYL
Tools & Accessories: SNA SWK
Trucking: ODFL
Waste Management: RSG WM
# Real Estate
REIT - Diversified: VICI
REIT - Healthcare Facilities: DOC VTR WELL
REIT - Hotel & Motel: HST
REIT - Industrial: EXR PLD PSA
REIT - Office: BXP
REIT - Residential: CPT ESS INVH MAA UDR VMRK
REIT - Retail: FRT KIM O REG SPG
REIT - Specialty: AMT CCI DLR EQIX IRM SBAC WY
Real Estate Services: CBRE CSGP
# Technology
Communication Equipment: CIEN CSCO HPE LITE MSI ZBRA
Computer Hardware: ANET DELL HPQ P SMCI SNDK STX WDC
Consumer Electronics: AAPL
Electronic Components: APH FLEX GLW JBL TEL
Information Technology Services: FISV ACN BR CDW CTSH FIS IBM IT JKHY LDOS
Scientific & Technical Instruments: COHR FTV GRMN KEYS TDY TRMB
Semiconductor Equipment & Materials: AMAT KLAC LRCX Q TER
Semiconductors: ADI AMD AVGO INTC MCHP MPWR MRVL MU NVDA NXPI ON QCOM SWKS TXN
Software - Application: ADBE ADP ADSK CDNS CRM DDOG FICO INTU NOW PAYX PTC ROP TYL UBER WDAY
Software - Infrastructure: AKAM CPAY CRWD FFIV FTNT GDDY GEN MSFT NTAP OKTA ORCL PANW PLTR SNPS TWLO VRSN XYZ
Solar: FSLR
# Utilities
Utilities - Diversified: SRE
Utilities - Independent Power Producers: CEG NRG VST
Utilities - Regulated Electric: AEE AEP CMS CNP D DTE DUK ED EIX ES ETR EVRG EXC FE LNT NEE PCG PEG PNW PPL SO WEC XEL
Utilities - Regulated Gas: ATO NI
Utilities - Regulated Water: AWK
"""


def parse(text: str) -> dict[str, tuple[str, str]]:
    """{ticker: (soha, tarmoq)}."""
    out, sector = {}, ""
    for line in text.strip().splitlines():
        if line.startswith("# "):
            sector = line[2:]
        else:
            name, _, ts = line.rpartition(": ")
            out.update({t: (sector, name) for t in ts.split()})
    return out


FIRMS = parse(LIST)


# ---------- narxlar ----------
def ask_yahoo(tickers: list[str]) -> dict[str, dict]:
    """{ticker: {cap, chg, p, at}}. Kapitali yoki o'zgarishi kelmaganlari tushib qoladi."""
    from yfinance.data import YfData
    out = {}
    for i in range(0, len(tickers), PART):
        r = YfData().get_raw_json("https://query1.finance.yahoo.com/v7/finance/quote", params={"symbols": ",".join(tickers[i:i + PART]), "formatted": "false"})
        for x in r["quoteResponse"]["result"]:
            cap, chg, p = (data.f(x.get(k)) for k in ("marketCap", "regularMarketChangePercent", "regularMarketPrice"))
            if cap and cap > 0 and chg is not None:
                out[x["symbol"]] = {"cap": cap, "chg": chg / 100, "p": p, "at": x.get("regularMarketTime") or 0}
    return out


async def quotes(bd: dict) -> dict:
    """{"q": narxlar, "at": oxirgi savdo vaqti, "late": yangilanmay qoldimi, "open": birja ochiqmi}. Ko'p odam ochsa ham so'rov bitta."""
    from .miniapp import session
    x = bd.setdefault("xarita", {"lock": asyncio.Lock(), "q": {}, "at": 0, "late": False, "next": 0.0})
    live = session(dt.datetime.now(dt.timezone.utc))["open"]
    async with x["lock"]:
        now = time.monotonic()
        if now >= x["next"] or live and not x.get("open"):
            try:
                got = await asyncio.to_thread(ask_yahoo, list(FIRMS))
                if len(got) < len(FIRMS) * ENOUGH:
                    raise ValueError(f"{len(got)} ta narx keldi")
                x.update(q=got, at=max(v["at"] for v in got.values()), late=False, next=now + (OPEN_TTL if live else SHUT_TTL))
            except Exception as e:      # yfinance har xil xato chiqaradi; xarita oxirgi holatida qoladi
                log.warning("xarita: %s", e)
                x.update(late=True, next=now + (REST if x["q"] else 10))
        x["open"] = live
    if not x["q"]:
        raise data.DataError("Xarita narxlari olinmadi, birozdan keyin urinib ko'ring")
    return x


def lawful(bd: dict) -> set[str]:
    """Oxirgi skanerda "dastlab mos" chiqqanlari."""
    return {r["t"] for r in json.loads(bd["store"].get("web_rows", "{}")).get("rows", []) if r.get("halal") == "mos"}


# ---------- joylash ----------
def squarify(sizes: list[float], x: float, y: float, w: float, h: float) -> list[tuple[float, float, float, float]]:
    """Maydoni sizes ga mutanosib to'rtburchaklar, iloji boricha kvadratga yaqin. sizes kattadan kichikka tartiblangan bo'lsin."""
    total, out, i = sum(sizes), [], 0
    if not total or w <= 0 or h <= 0:
        return [(x, y, 0.0, 0.0)] * len(sizes)
    a = [s * w * h / total for s in sizes]
    while i < len(a):
        side, best, n, acc = min(w, h), float("inf"), 0, 0.0
        while i + n < len(a):           # qatorga yana bittasi qo'shilsa, eng cho'zilgani yaxshilansa qo'shiladi
            s = acc + a[i + n]
            worst = max(side * side * a[i] / (s * s), s * s / (side * side * a[i + n]))
            if worst > best:
                break
            best, acc, n = worst, s, n + 1
        thick, at = acc / side, 0.0
        for v in a[i:i + n]:
            out.append((x + at, y, v / thick, thick) if w < h else (x, y + at, thick, v / thick))
            at += v / thick
        if w < h:
            y, h = y + thick, h - thick
        else:
            x, w = x + thick, w - thick
        i += n
    return out


def mean(q: dict, ts: list[str]) -> float:
    """Guruhning o'zgarishi, kapital bo'yicha o'rtacha: bugungi jami kapital kechagisiga nisbatan."""
    return sum(q[t]["cap"] for t in ts) / sum(q[t]["cap"] / (1 + q[t]["chg"]) for t in ts) - 1


def layout(q: dict, w: float, h: float, only: set[str] | None = None, sector: str = "", head: float = HEAD) -> list[dict]:
    """Guruhlar: [{k, chg, n, box, tiles: [(ticker, x, y, w, h)]}]. sector berilsa, shu sohaning tarmoqlari."""
    groups: dict[str, list[str]] = {}
    for t, (s, i) in FIRMS.items():
        if t in q and (only is None or t in only) and (not sector or s == sector):
            groups.setdefault(i if sector else s, []).append(t)
    size = {k: sum(q[t]["cap"] for t in ts) for k, ts in groups.items()}
    order, out = sorted(groups, key=lambda k: -size[k]), []
    for k, (x, y, bw, bh) in zip(order, squarify([size[k] for k in order], 0, 0, w, h)):
        ts = sorted(groups[k], key=lambda t: -q[t]["cap"])
        top = head if bh > head * 2 else 0
        out.append({"k": k, "chg": mean(q, ts), "n": len(ts), "box": (x, y, bw, bh), "head": top,
                    "tiles": [(t, *b) for t, b in zip(ts, squarify([q[t]["cap"] for t in ts], x, y + top, bw, bh - top))]})
    return out


# ---------- ilova ----------
async def xarita(bot: object, bd: dict, uid: str, q: dict) -> dict:
    """q: {w, h: joy o'lchami, sec: soha, mos: faqat dastlab moslar}."""
    w, h, sec = min(max(float(q["w"]), 200), 1600), min(max(float(q["h"]), 200), 2000), str(q.get("sec") or "")
    if w != w or h != h or sec and sec not in {s for s, _ in FIRMS.values()}:
        raise ValueError(sec)
    x, ok = await quotes(bd), lawful(bd)
    only = ok if q.get("mos") else None
    name = lambda k: k if sec else tr(A.qulaylik.SECTORS.get(k, k))  # noqa: E731
    g = layout(x["q"], w, h, only, sec)
    shown = [t for t in x["q"] if only is None or t in only]
    return {"w": w, "h": h, "sec": sec, "mos": bool(only is not None), "at": x["at"], "late": x["late"], "live": x["open"], "can": bool(ok & set(x["q"])), "site": SITE,
            "chg": round(mean(x["q"], shown), 5) if shown else None, "up": sum(x["q"][t]["chg"] > 0 for t in shown), "down": sum(x["q"][t]["chg"] < 0 for t in shown),
            "secs": [[k, tr(v)] for k, v in A.qulaylik.SECTORS.items()],
            "g": [{"k": v["k"], "n": name(v["k"]), "chg": round(v["chg"], 5), "head": v["head"], "box": [round(z, 1) for z in v["box"]],
                   "tiles": [[t, *(round(z, 1) for z in b), round(x["q"][t]["chg"], 4)] for t, *b in v["tiles"]]} for v in g]}


API = {"xarita": xarita}


# ---------- rasm ----------
SCALE = ((-0.03, (246, 53, 56)), (-0.02, (191, 64, 69)), (-0.01, (139, 68, 78)), (0.0, (65, 69, 84)), (0.01, (53, 118, 78)), (0.02, (47, 158, 79)), (0.03, (48, 190, 86)))


def color(chg: float) -> tuple[int, int, int]:
    """-3% qizil, 0 kulrang, +3% yashil. Ilovadagi MC bilan bir xil."""
    c = min(max(chg, -0.03), 0.03)
    for (a, x), (b, y) in zip(SCALE, SCALE[1:]):
        if c <= b:
            k = (c - a) / (b - a)
            return tuple(round(m + (n - m) * k) for m, n in zip(x, y))
    return SCALE[-1][1]


def when(at: float) -> str:
    return dt.datetime.fromtimestamp(at, A.TASHKENT).strftime("%d.%m.%Y %H:%M")


def png(q: dict, at: float, only: set[str] | None = None) -> bytes:
    """1600x1000 rasm."""
    from PIL import Image, ImageDraw
    W, H, TOP, LOW, PAD = 1600, 1000, 70, 44, 16
    im = Image.new("RGB", (W, H), "#14181f")
    d = ImageDraw.Draw(im)
    shown = [t for t in q if only is None or t in only]
    title = "S&P 500" + (f" · {tr('dastlab mos')}" if only is not None else "")
    d.text((PAD, 16), title, font=rasm.font(32, True), fill="white")
    d.text((PAD + d.textlength(title, font=rasm.font(32, True)) + 16, 24), f"{mean(q, shown):+.2%}", font=rasm.font(24, True), fill=tuple(min(255, c + 60) for c in color(mean(q, shown) * 3)))
    for k, (v, c) in enumerate(SCALE):
        x = W - PAD - (7 - k) * 62
        d.rectangle((x, 24, x + 60, 50), fill=c)
        d.text((x + 30, 37), f"{v:+.0%}" if v else "0%", font=rasm.font(15, True), fill="white", anchor="mm")
    for g in layout(q, W - 2 * PAD, H - TOP - LOW, only, head=24):
        x, y, w, h = g["box"]
        if g["head"]:
            name, f = tr(A.qulaylik.SECTORS.get(g["k"], g["k"])).upper(), rasm.font(15, True)
            s = f"{name}  {g['chg']:+.2%}"
            if d.textlength(s, font=f) > w - 6:
                s = next((c for c in (name, *(name[:n].rstrip() + "…" for n in range(len(name) - 1, 2, -1))) if d.textlength(c, font=f) <= w - 6), "")
            d.text((PAD + x + 3, TOP + y + 12), s, font=f, fill="#e6e9ee", anchor="lm")
        for t, x, y, w, h in g["tiles"]:
            x, y = PAD + x, TOP + y
            if w < 2 or h < 2:
                continue
            d.rectangle((x, y, x + w - 1.5, y + h - 1.5), fill=color(q[t]["chg"]))
            size = int(min(w / (0.72 * len(t) + 0.5), h / 2.1, 62))
            if size >= 9:
                text, small = f"{q[t]['chg']:+.2%}", rasm.font(max(9, int(min(size * 0.55, w / 4.6))), True)
                two = h > size * 2 and d.textlength(text, font=small) < w - 3
                d.text((x + w / 2, y + h / 2 - (size * 0.36 if two else 0)), t, font=rasm.font(size, True), fill="white", anchor="mm")
                if two:
                    d.text((x + w / 2, y + h / 2 + size * 0.55), text, font=small, fill="white", anchor="mm")
    d.text((PAD, H - 22), f"TrendIQ · {tr('Narxlar: Yahoo Finance')} · {when(at)}", font=rasm.font(17), fill="#aab2bd", anchor="lm")
    d.text((W - PAD, H - 22), tr("Maydon: kapital, rang: kunlik o'zgarish"), font=rasm.font(17), fill="#aab2bd", anchor="rm")
    out = io.BytesIO()
    im.save(out, "PNG")
    return out.getvalue()


async def xarita_cmd(update: Update, ctx: A.Ctx) -> None:
    """/xarita: S&P 500 xaritasi rasmi. /xarita halol: faqat dastlab moslar."""
    bd = ctx.bot_data
    x = await quotes(bd)
    only = lawful(bd) & set(x["q"]) if ctx.args and ctx.args[0].lower() in ("halol", "mos") else None
    if only is not None and not only:
        await A.say(update, "Dastlab mos aksiyalar ro'yxati skanerdan keyin tayyor bo'ladi.")
        return
    q = {t: v for t, v in x["q"].items() if only is None or t in only}
    best = sorted(q, key=lambda t: -q[t]["chg"])
    row = lambda ts: ", ".join(f"{t} {q[t]['chg']:+.1%}" for t in ts)  # noqa: E731
    up, down = sum(v["chg"] > 0 for v in q.values()), sum(v["chg"] < 0 for v in q.values())
    L = ["🗺 <b>Bozor xaritasi: S&amp;P 500</b>", f"O'sgan: {up} ta, tushgan: {down} ta", f"🟢 {row(best[:3])}", f"🔴 {row(best[:-4:-1])}"]
    from . import kunlik, miniapp
    kb = [[Btn(tr("🌐 Finviz'da ochish"), url=SITE)]]
    if miniapp.url(A.view(bd)):
        kb.insert(0, [kunlik.app_btn(A.view(bd), "🗺 Ilovada ochish", go="home:h_map")])
    await update.effective_message.reply_photo(await asyncio.to_thread(png, x["q"], x["at"], only), caption=tr("\n".join(L)), parse_mode=ParseMode.HTML, reply_markup=Kb(kb))
