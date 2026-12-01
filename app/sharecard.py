"""Share-card image generator (Pillow). Auto-generated verdict image for
WhatsApp Status / X / Telegram. Every share doubles as an ad for CheckAm."""
import io

from fastapi.responses import Response
from PIL import Image, ImageDraw, ImageFont

from app.coingecko import check_token

_COLORS = {
    "green": (34, 197, 94), "amber": (245, 158, 11), "red": (239, 68, 68),
    "bg": (11, 18, 32), "card": (19, 28, 48), "line": (35, 48, 79),
    "text": (233, 238, 252), "muted": (159, 176, 208), "faint": (107, 125, 163),
}


def _font(size):
    try:
        return ImageFont.load_default(size)
    except TypeError:
        return ImageFont.load_default()


async def make_card(mint: str, currency: str = "USD") -> bytes | None:
    res = await check_token(mint, 50, currency)
    if not res:
        return None
    W, H = 1200, 630
    img = Image.new("RGB", (W, H), _COLORS["bg"])
    d = ImageDraw.Draw(img)
    d.rounded_rectangle([40, 40, W - 40, H - 40], radius=28, fill=_COLORS["card"], outline=_COLORS["line"])
    c = _COLORS.get(res.verdict_color, _COLORS["text"])
    d.rectangle([40, 40, 54, H - 40], fill=c)  # left accent bar

    d.text((90, 80), "CheckAm — before you buy, check am", font=_font(34), fill=_COLORS["muted"])
    d.text((90, 140), res.symbol, font=_font(64), fill=_COLORS["text"])
    d.text((W - 360, 90), f"{res.score}/95", font=_font(110), fill=c)
    d.text((W - 360, 230), res.verdict, font=_font(36), fill=c)

    y = 320
    top3 = [f for f in res.flags if f.status != "ok"][:3]
    if top3:
        for f in top3:
            d.text((90, y), f"• {f.label}", font=_font(26), fill=_COLORS["muted"]); y += 46
    else:
        d.text((90, y), "• No major red flags", font=_font(26), fill=_COLORS["green"]); y += 46

    d.text((90, H - 90), "Data by CoinGecko API", font=_font(24), fill=_COLORS["faint"])
    buf = io.BytesIO()
    img.save(buf, "PNG")
    return buf.getvalue()


async def sharecard_response(address: str, currency: str = "USD") -> Response:
    png = await make_card(address, currency)
    if not png:
        from fastapi import HTTPException
        raise HTTPException(status_code=404, detail="Token not found for share card.")
    return Response(content=png, media_type="image/png")
