"""Instagram uchun rasm (1080x1350): kanal postining matnidan bitta yoki bir nechta varaq chizadi.

Telegramga bog'liq emas: kirishi post matni (HTML), chiqishi PNG baytlari. Sayt yoki mobil ilovada ham shu holicha ishlaydi.
"""
from __future__ import annotations

import html
import io
import re
from functools import lru_cache
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont, ImageOps

W, H, PAD = 1080, 1350, 84
TOP, BOTTOM = 236, 1168             # matn turadigan joyning chegarasi
SLIDES = 6                          # bitta postdan ko'pi bilan shuncha varaq (grafik alohida)
WHITE, SOFT, GOLD, GREEN, RED = "#f4f6f3", "#c4d1ca", "#dfbd74", "#4cc38a", "#ff7a70"
SIZES = ((82, 48), (74, 44), (66, 40), (58, 37))         # (sarlavha, matn): birinchi sig'gani olinadi, sig'masa varaqlarga bo'linadi
FONT = Path(__file__).resolve().parent / "manrope.ttf"
DOTS = {"✅": GREEN, "🟢": GREEN, "🛑": RED, "🔴": RED, "❌": RED, "⚠": GOLD, "🥇": "1.", "🥈": "2.", "🥉": "3."}
KINDS = (       # sarlavhadan post turi: (andoza, yuqoridagi yozuv). Guruh bo'lsa, sarlavha o'sha qismi
    (r"Kunlik bilim: (.+)", "KUNLIK BILIM"), (r"TRENDIQ SIGNALI #(\d+)$", "SIGNAL #{}"), (r"(.+): tahlil$", "AKSIYA TAHLILI"), (r"(Bugun kuzatamiz.*)", "KUZATUVDA"),
    (r"TRENDIQ: (HAFTALIK HISOBOT)", "SIGNALLAR NATIJASI"), (r"(.+: .+), signal #\d+", "SIGNAL NATIJASI"), (r"(Yangi iqtisodiy ma'lumot.*)", "IQTISODIYOT"))
FOOT, REPLY = "moliyaviy maslahat emas", "shu postga javob"       # shu so'zli qatorlar olinmaydi: birinchisi rasm pastida turadi, ikkinchisi Instagram'da ma'nosiz

JOIN = "\x00"
Word = tuple[str, bool]             # (so'z, qalinmi). JOIN bilan boshlangani oldingi so'zga yopishadi: "$10" va ","


@lru_cache(maxsize=64)
def font(size: int, bold: bool = False) -> ImageFont.FreeTypeFont:
    if not FONT.exists():           # shrift fayli yuklanmagan bo'lsa ham rasm chiqsin
        import matplotlib
        return ImageFont.truetype(str(Path(matplotlib.get_data_path()) / "fonts" / "ttf" / f"DejaVuSans{'-Bold' if bold else ''}.ttf"), int(size * 0.88))
    f = ImageFont.truetype(str(FONT), size)
    f.set_variation_by_axes([800 if bold else 500])
    return f


@lru_cache(maxsize=1)
def glyphs() -> frozenset[int]:
    from fontTools.ttLib import TTFont
    return frozenset(TTFont(font(20).path).getBestCmap())


def clean(text: str) -> str:
    """Shriftda yo'q belgilar (emoji) tushib qoladi."""
    return "".join(c for c in text.replace("‘", "'").replace("’", "'").replace("ʻ", "'") if ord(c) in glyphs())


def parse(post: str) -> list[tuple[str, list[Word]]]:
    """HTML post -> qatorlar: (oldidagi belgi, so'zlar). Faqat havoladan iborat qator va ogohlantirish (rasmda pastda turadi) olinmaydi."""
    out = []
    for line in post.split("\n"):
        bare = re.sub(r"<a [^>]*>.*?</a>", "", line)
        if "<a " in line and not re.search(r"\w", html.unescape(re.sub(r"<[^>]+>", "", bare))) or FOOT in line or REPLY in line:
            continue
        words, bold, mark, tail = [], False, "", False
        for part in re.split(r"(</?b>)", line):
            if part in ("<b>", "</b>"):
                bold = part == "<b>"
                continue
            text = html.unescape(re.sub(r"<[^>]+>", "", part))
            if not words and not mark and (m := re.match(r"\s*([^\w\s\"'(\[#$+\-•<>=%.,:]+)\s*", text)):
                mark = m[1]
            if m := re.match(r"\s*[^\w\s\"'(\[#$+\-•<>=%.,:]+(?=\s)", text) if not words else None:
                text = text[m.end():]
            got = clean(text).split()
            if got and words and not text[0].isspace() and not tail:
                got[0] = JOIN + got[0]
            words += [(w, bold) for w in got]
            tail = text[-1:].isspace() or not text and tail
        out.append((mark if words else "", words))
    while out and not out[-1][1]:
        out.pop()
    while out and not out[0][1]:
        out.pop(0)
    return out


def join(words: list[Word]) -> str:
    return " ".join(w for w, _ in words).replace(" " + JOIN, "")


def split(post: str) -> tuple[str, str, list[tuple[str, list[Word]]]]:
    """(turi, sarlavha, matn qatorlari)."""
    rows = parse(post)
    if not rows:
        return "TRENDIQ", "", []
    title, body, kind = join(rows[0][1]), rows[1:], "BOZOR YANGILIGI" if rows[0][0].startswith("📊") else "FOYDALI"
    if len(title) > 160:            # sarlavhasiz oddiy matn
        return kind, "", rows
    for pat, name in KINDS:
        if m := re.fullmatch(pat, title):
            kind, title = name.format(m[1]), m[1]
            if "{}" in name:        # signal raqami yuqorida, sarlavha esa keyingi qatordagi aksiya
                while body and not body[0][1]:
                    body = body[1:]
                title, body = join(body[0][1]) if body else "", body[1:]
            break
    while body and not body[0][1]:
        body = body[1:]
    return kind, title, body


def wrap(words: list[Word], size: int, width: int) -> list[list[Word]]:
    out, cur, x = [], [], 0.0
    space = font(size).getlength(" ")
    for w, b in words:
        glue, w = w.startswith(JOIN), w.lstrip(JOIN)
        n = font(size, b).getlength(w)
        while n > width and len(w) > 1:         # bo'sh joysiz uzun yozuv
            k = next(i for i in range(len(w) - 1, 0, -1) if i == 1 or font(size, b).getlength(w[:i]) <= width)
            out += [cur] if cur else []
            out.append([(w[:k], b)])
            w, cur, x = w[k:], [], 0.0
            n = font(size, b).getlength(w)
        gap = 0 if glue else space
        if cur and x + gap + n > width:
            out.append(cur)
            cur, x, glue = [], 0.0, False
        cur.append((JOIN * glue + w, b))
        x += n + (gap if len(cur) > 1 else 0)
    return out + [cur] if cur else out


def blocks(body: list[tuple[str, list[Word]]], size: int) -> list[tuple[str, list[list[Word]], int]]:
    """Har qator: (belgi, o'ralgan satrlar, balandligi). Bo'sh qator: oraliq."""
    out = []
    for mark, words in body:
        lines = wrap(words, size, W - 2 * PAD - (52 if mark else 0)) if words else []
        out.append((mark, lines, round(len(lines) * size * 1.42 + size * 0.3) if lines else round(size * 0.6)))
    return out


def pages(title: str, body: list[tuple[str, list[Word]]]) -> tuple[int, int, list[list]]:
    """O'lcham va varaqlar. Bitta varaqqa sig'adigan eng katta o'lcham olinadi."""
    room = BOTTOM - TOP
    head = lambda big: len(wrap([(w, True) for w in title.split()], big, W - 2 * PAD)) * big * 1.2 + 40 if title else 0  # noqa: E731
    for big, size in SIZES:
        bs = blocks(body, size)
        if head(big) + sum(b[2] for b in bs) <= room:
            return big, size, [bs]
    out, left = [[]], room - head(big)
    for mark, lines, h in bs:
        while lines and h > left and (h > room or not out[-1] and len(out) > 1):          # bitta varaqqa sig'maydigan uzun qator bo'linadi
            n = max(int((left - size * 0.3) / (size * 1.42)), 0)
            if n:
                out[-1].append((mark, lines[:n], round(n * size * 1.42)))
                mark, lines = "", lines[n:]
            h = round(len(lines) * size * 1.42 + size * 0.3)
            out.append([])
            left = room
        if h > left:
            out.append([])
            left = room
        if lines or out[-1]:            # varaq bo'sh joydan boshlanmaydi
            out[-1].append((mark, lines, h))
            left -= h
    return big, size, [p for p in out if any(b[1] for b in p)]


@lru_cache(maxsize=1)
def ground() -> Image.Image:
    """Fon: to'q yashil, pastida xira shamlar."""
    im = Image.new("RGB", (1, H))
    a, b = (15, 58, 47), (5, 19, 15)
    for y in range(H):
        im.putpixel((0, y), tuple(round(p + (q - p) * min(1, y / H * 1.15)) for p, q in zip(a, b)))
    im = im.resize((W, H))
    d = ImageDraw.Draw(im, "RGBA")
    for i, (lo, hi) in enumerate(((60, 120), (90, 170), (70, 140), (110, 210), (160, 250), (130, 230), (190, 300), (240, 350), (210, 330), (280, 410), (340, 470))):
        x = 40 + i * 96
        d.line((x + 22, H - lo + 34, x + 22, H - hi - 34), fill=(223, 189, 116, 16), width=5)
        d.rounded_rectangle((x, H - hi, x + 44, H - lo), 8, fill=(223, 189, 116, 16))
    return im


def frame(kind: str, day: str, foot: str, logo: bytes | None, n: int, of: int) -> tuple[Image.Image, ImageDraw.ImageDraw]:
    im = ground().copy()
    d = ImageDraw.Draw(im)
    x = PAD
    if logo:
        mark = ImageOps.fit(ImageOps.exif_transpose(Image.open(io.BytesIO(logo))).convert("RGBA"), (92, 92))
        mask = Image.new("L", (368, 368))
        ImageDraw.Draw(mask).ellipse((0, 0, 367, 367), fill=255)
        im.paste(mark, (x, 62), Image.composite(mark.getchannel("A"), Image.new("L", (92, 92)), mask.resize((92, 92))))
        x += 112
    d.text((x, 108), "Trend", WHITE, font(50, True), anchor="lm")
    d.text((x + font(50, True).getlength("Trend"), 108), "IQ", GOLD, font(50, True), anchor="lm")
    d.text((W - PAD, 108), day, SOFT, font(30), anchor="rm")
    d.text((PAD, 200), clean(kind), GOLD, font(30, True), anchor="lm")
    d.line((PAD, 1212, W - PAD, 1212), fill="#2c5a4b", width=2)
    d.text((PAD, 1252), clean(foot), GOLD, font(32, True), anchor="lm")
    d.text((PAD, 1296), "Bu ma'lumot, moliyaviy maslahat emas", SOFT, font(24), anchor="lm")
    if of > 1:
        d.text((W - PAD, 1252), f"{n}/{of}", WHITE, font(32, True), anchor="rm")
        if n < of:
            d.text((W - PAD, 1296), "davomi keyingi rasmda", SOFT, font(24), anchor="rm")
    return im, d


def png(im: Image.Image) -> bytes:
    buf = io.BytesIO()
    im.save(buf, "PNG")
    return buf.getvalue()


def slides(post: str, day: str, foot: str = "TrendIQ", logo: bytes | None = None, chart: bytes = b"") -> list[bytes]:
    """post: kanal posti (HTML), foot: pastdagi manzil, chart: postning grafigi, alohida varaq bo'ladi."""
    kind, title, body = split(post)
    big, size, parts = pages(title, body)
    parts = parts or [[]]
    cut, parts = len(parts) > SLIDES, parts[:SLIDES]
    of, out = len(parts) + bool(chart), []
    for i, part in enumerate(parts, 1):
        im, d = frame(kind, day, foot, logo, i, of)
        y = float(TOP)
        lines = wrap([(w, True) for w in title.split()], big, W - 2 * PAD) if i == 1 else []
        if of == 1:                 # qisqa post varaq tepasiga yopishib qolmasin
            y += max(0, BOTTOM - TOP - sum(b[2] for b in part) - len(lines) * big * 1.2 - 40) * 0.3
        for line in lines:
            d.text((PAD, y + big * 0.6), " ".join(w for w, _ in line), WHITE, font(big, True), anchor="lm")
            y += big * 1.2
        y += 40 if lines else 0
        for mark, rows, h in part:
            left, top = PAD, y
            if mark and rows:
                sign = DOTS.get(mark[0], GOLD)
                if sign[0] == "#":
                    r, c = size * 0.2, top + size * 0.71
                    d.ellipse((left + 4, c - r, left + 4 + 2 * r, c + r), fill=sign)
                else:
                    d.text((left, top + size * 0.71), sign, GOLD, font(size, True), anchor="lm")
                left += 52
            for row in rows:
                x = left
                for k, (w, b) in enumerate(row):
                    x -= font(size).getlength(" ") if k and w.startswith(JOIN) else 0
                    w = w.lstrip(JOIN)
                    d.text((x, top + size * 0.71), w, WHITE if b else SOFT, font(size, b), anchor="lm")
                    x += font(size, b).getlength(w) + font(size).getlength(" ")
                top += size * 1.42
            y += h
        if cut and i == len(parts):
            d.text((W - PAD, 1296), "to'liq matn Telegramda", SOFT, font(24), anchor="rm")
        out.append(png(im))
    if chart:
        im, d = frame(kind, day, foot, logo, of, of)
        pic = Image.open(io.BytesIO(chart)).convert("RGB")
        pic.thumbnail((W - 2 * 48, 800), Image.LANCZOS)
        x, y = (W - pic.width) // 2, 400
        d.rounded_rectangle((x - 16, y - 16, x + pic.width + 16, y + pic.height + 16), 26, fill="#ffffff")
        im.paste(pic, (x, y))
        for k, line in enumerate(wrap([(w, True) for w in title.split()], 48, W - 2 * PAD)[:2]):
            d.text((PAD, 272 + k * 58), " ".join(w for w, _ in line), WHITE, font(48, True), anchor="lm")
        out.append(png(im))
    return out


def logo(blob: bytes) -> bytes:
    """Yuborilgan rasmdan kvadrat logotip. Rasm bo'lmasa, xato chiqadi."""
    im = Image.open(io.BytesIO(blob))
    if im.width * im.height > 40_000_000:
        raise ValueError("rasm juda katta")
    return png(ImageOps.fit(ImageOps.exif_transpose(im).convert("RGBA"), (512, 512)))


TAGS = "#investitsiya #aksiya #moliyaviysavodxonlik #fondbozori"


def caption(post: str, foot: str = "") -> str:
    """Instagram izohi: havolasiz oddiy matn, 2200 belgidan oshmaydi."""
    rows = []
    for line in post.split("\n"):
        bare = re.sub(r"<a [^>]*>.*?</a>", "", line)
        if "<a " in line and not re.search(r"\w", html.unescape(re.sub(r"<[^>]+>", "", bare))) or REPLY in line:
            continue
        rows.append(html.unescape(re.sub(r"<[^>]+>", "", line)).strip())
    text = re.sub(r"\n{3,}", "\n\n", "\n".join(rows)).strip()
    end = (f"\n\nTelegram: {foot}" if foot.startswith("@") else "") + f"\n\n{TAGS}"
    room = 2100 - len(end)
    return (text if len(text) <= room else text[:room].rsplit(" ", 1)[0] + "...") + end
