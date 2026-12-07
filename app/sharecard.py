"""Share-card image (Pillow), 1200x630 for X / WhatsApp / Telegram previews.
Matches the site: paper background, ink text, colour only on the verdict.
Drawn at 2x and downscaled for smooth edges. Fonts are bundled (DejaVu, free licence)
because serverless hosts ship without system fonts."""
import io
from pathlib import Path

from fastapi.responses import Response
from PIL import Image, ImageDraw, ImageFont

from app.coingecko import check_token

S = 2  # supersample factor
W, H = 1200, 630
FONTS = Path(__file__).parent / "fonts"
PAPER, SHEET, INK = (243, 240, 232), (251, 250, 246), (22, 21, 15)
INK2, INK3, LINE = (93, 90, 80), (140, 135, 123), (201, 195, 180)
VERDICT = {"green": (29, 122, 76), "amber": (165, 98, 10), "red": (192, 50, 26)}


def _f(size: int, kind: str = "bold") -> ImageFont.FreeTypeFont:
    name = {"bold": "DejaVuSans-Bold.ttf", "reg": "DejaVuSans.ttf", "mono": "DejaVuSansMono-Bold.ttf"}[kind]
    try:
        return ImageFont.truetype(str(FONTS / name), size * S)
    except OSError:
        return ImageFont.load_default(size * S)


def _p(*xy):  # scale design coordinates
    return [v * S for v in xy]


def _mark(d: ImageDraw.ImageDraw, x: int, y: int, size: int) -> None:
    """The CheckAm 'wink' mark (same geometry as static/logo.svg, 64-unit grid)."""
    k = size / 64
    P = lambda a, b: ((x + a * k) * S, (y + b * k) * S)
    d.rounded_rectangle([*P(0, 0), *P(64, 64)], radius=15 * k * S, fill=INK)
    r = 4.4 * k * S; cx, cy = P(21.5, 20.5)
    d.ellipse([cx - r, cy - r, cx + r, cy + r], fill=PAPER)
    d.arc([*P(37.5, 17.6), *P(47, 27.4)], start=200, end=340, fill=PAPER, width=round(4 * k * S))
    w = round(7 * k * S)
    pts = [P(16, 37.5), P(26.5, 48), P(48, 30)]
    d.line(pts, fill=PAPER, width=w, joint="curve")
    for px, py in (pts[0], pts[2]):  # round caps
        d.ellipse([px - w / 2, py - w / 2, px + w / 2, py + w / 2], fill=PAPER)


def _stamp(img: Image.Image, text: str, color, right: int, y: int) -> None:
    f = _f(40)
    tw = f.getbbox(text.upper())[2]
    pad_x, pad_y = 22 * S, 12 * S
    box = Image.new("RGBA", (tw + 2 * pad_x + 10 * S, f.size + 2 * pad_y + 10 * S), (0, 0, 0, 0))
    bd = ImageDraw.Draw(box)
    bd.rounded_rectangle([5 * S, 5 * S, box.width - 5 * S, box.height - 5 * S], radius=8 * S, outline=color, width=5 * S)
    bd.text((5 * S + pad_x, 5 * S + pad_y - 3 * S), text.upper(), font=f, fill=color)
    box = box.rotate(3, resample=Image.BICUBIC, expand=True)
    img.paste(box, (right * S - box.width, y * S), box)


def _fit(d, text, font, max_w):
    while d.textlength(text, font=font) > max_w * S and len(text) > 1:
        text = text[:-2] + "…"
    return text


async def make_card(mint: str, currency: str = "USD") -> bytes | None:
    res = await check_token(mint, 50, currency)
    if not res:
        return None
    c = VERDICT.get(res.verdict_color, INK)
    img = Image.new("RGB", (W * S, H * S), PAPER)
    d = ImageDraw.Draw(img)
    d.rounded_rectangle(_p(36, 36, W - 36, H - 36), radius=12 * S, fill=SHEET, outline=INK, width=3 * S)

    # brand row
    _mark(d, 76, 72, 48)
    d.text(_p(138, 78), "CheckAm", font=_f(34), fill=INK)
    tag = "before you buy, check am"
    d.text(((W - 76) * S - d.textlength(tag, font=_f(24, "reg")), 86 * S), tag, font=_f(24, "reg"), fill=INK3)

    # token + score
    d.text(_p(76, 168), _fit(d, res.symbol, _f(84), 560), font=_f(84), fill=INK)
    d.text(_p(80, 272), _fit(d, res.name, _f(28, "reg"), 560), font=_f(28, "reg"), fill=INK2)
    score, fs = str(res.score), _f(180)
    sw = d.textlength(score, font=fs)
    of_w = d.textlength("/95", font=_f(34, "mono"))
    sx = (W - 80) * S - sw - of_w
    d.text((sx, 128 * S), score, font=fs, fill=c)
    d.text((sx + sw + 4 * S, 280 * S), "/95", font=_f(34, "mono"), fill=INK3)
    _stamp(img, res.verdict, c, W - 72, 336)

    # findings
    bad = [f for f in sorted(res.flags, key=lambda f: f.status != "bad") if f.status in ("bad", "warn")]
    y = 352
    if res.honeypot is True:
        lines = [("bad", "No way to sell. Looks like a honeypot.")]
    elif bad:
        lines = [(f.status, f.label) for f in bad[:3]]
    else:
        lines = [("ok", f"Nothing alarming across {len(res.flags)} checks")]
    for status, label in lines:
        col = {"bad": VERDICT["red"], "warn": VERDICT["amber"], "ok": VERDICT["green"]}[status]
        d.rounded_rectangle(_p(78, y + 9, 92, y + 23), radius=3 * S, fill=col)
        d.text(_p(110, y), _fit(d, label, _f(28, "reg"), 560), font=_f(28, "reg"), fill=INK)
        y += 48

    # footer
    for xx in range(76, W - 76, 14):
        d.line(_p(xx, 520, xx + 7, 520), fill=LINE, width=2 * S)
    d.text(_p(76, 540), "Powered by CoinGecko API", font=_f(22), fill=INK2)
    right = "Not financial advice · checkam-beige.vercel.app"
    d.text(((W - 76) * S - d.textlength(right, font=_f(22, "reg")), 540 * S), right, font=_f(22, "reg"), fill=INK3)

    img = img.resize((W, H), Image.LANCZOS)
    buf = io.BytesIO()
    img.save(buf, "PNG", optimize=True)
    return buf.getvalue()

async def make_square(mint: str) -> bytes | None:
    """1080x1080 verdict card, used as the Blink icon (Blink clients render icons square)."""
    res = await check_token(mint, 50, "USD")
    if not res:
        return None
    Wq = Hq = 1080
    c = VERDICT.get(res.verdict_color, INK)
    img = Image.new("RGB", (Wq * S, Hq * S), PAPER)
    d = ImageDraw.Draw(img)
    d.rounded_rectangle(_p(40, 40, Wq - 40, Hq - 40), radius=16 * S, fill=SHEET, outline=INK, width=4 * S)
    _mark(d, 92, 92, 64)
    d.text(_p(176, 100), "CheckAm", font=_f(44), fill=INK)
    d.text(_p(92, 210), _fit(d, res.symbol, _f(108), 880), font=_f(108), fill=INK)
    d.text(_p(96, 340), _fit(d, res.name, _f(36, "reg"), 880), font=_f(36, "reg"), fill=INK2)
    score, fs = str(res.score), _f(260)
    d.text(_p(84, 380), score, font=fs, fill=c)
    sw = d.textlength(score, font=fs) / S
    d.text(_p(84 + sw + 10, 590), "/95", font=_f(48, "mono"), fill=INK3)
    _stamp(img, res.verdict, c, Wq - 92, 520)
    bad = [f for f in sorted(res.flags, key=lambda f: f.status != "bad") if f.status in ("bad", "warn")]
    if res.honeypot is True:
        lines = [("bad", "No way to sell. Looks like a honeypot.")]
    elif bad:
        lines = [(f.status, f.label) for f in bad[:3]]
    else:
        lines = [("ok", f"Nothing alarming across {len(res.flags)} checks")]
    y = 720
    for status, label in lines:
        col = {"bad": VERDICT["red"], "warn": VERDICT["amber"], "ok": VERDICT["green"]}[status]
        d.rounded_rectangle(_p(94, y + 12, 112, y + 30), radius=4 * S, fill=col)
        d.text(_p(134, y), _fit(d, label, _f(36, "reg"), 850), font=_f(36, "reg"), fill=INK)
        y += 60
    for xx in range(92, Wq - 92, 16):
        d.line(_p(xx, 940, xx + 8, 940), fill=LINE, width=2 * S)
    d.text(_p(92, 962), "Powered by CoinGecko API", font=_f(26), fill=INK2)
    nfa = "Not financial advice"
    d.text(((Wq - 92) * S - d.textlength(nfa, font=_f(26, "reg")), 962 * S), nfa, font=_f(26, "reg"), fill=INK3)
    img = img.resize((Wq, Hq), Image.LANCZOS)
    buf = io.BytesIO()
    img.save(buf, "PNG", optimize=True)
    return buf.getvalue()


async def sharecard_response(address: str, currency: str = "USD", fmt: str = "wide") -> Response:
    png = await (make_square(address) if fmt == "square" else make_card(address, currency))
    if not png:
        from fastapi import HTTPException
        raise HTTPException(status_code=404, detail="Token not found for share card.")
    return Response(content=png, media_type="image/png", headers={"Cache-Control": "public, max-age=300, s-maxage=300", "Access-Control-Allow-Origin": "*"})
