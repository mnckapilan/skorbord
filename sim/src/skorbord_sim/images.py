"""Test photos, generated on the fly (no stock images, nothing to license or download).

Price tags are drawn from real catalogue items (name, type, price, article number) in IKEA's
tag layout, then photographed: tilted, lit unevenly, a little noisy, JPEG like a phone sends.
Everything else (a logo, a team selfie, a person sitting) is a plain illustration: the vision
model may well refuse those, which is useful too: it exercises the host's review.
"""

import io
import random
from functools import cache

from PIL import Image, ImageDraw, ImageFilter, ImageFont
from skorbord.catalogue import format_item_no

Font = ImageFont.FreeTypeFont | ImageFont.ImageFont

W, H = 1600, 1200  # what phones send after resizing (lib/photo.ts)


# A system font with a £ sign; Pillow's built-in one lacks it (then prices read "GBP 5").
_FONTS = (
    "/System/Library/Fonts/Supplemental/Arial Bold.ttf",
    "/System/Library/Fonts/Supplemental/Arial.ttf",
    "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
    "DejaVuSans-Bold.ttf",
)


@cache
def _font(size: int) -> Font:
    for path in _FONTS:
        try:
            return ImageFont.truetype(path, size)
        except OSError:
            continue
    return ImageFont.load_default(size=size)


def _has_pound() -> bool:
    return not isinstance(_font(20), ImageFont.ImageFont) and _font(20).getbbox("£") != (0, 0, 0, 0)


def _jpeg(img: Image.Image, quality: int = 70) -> bytes:
    out = io.BytesIO()
    img.convert("RGB").save(out, "JPEG", quality=quality)
    return out.getvalue()


def _photograph(tag: Image.Image, rng: random.Random, blur: float = 0.6) -> Image.Image:
    """Put a flat tag in front of a shelf, tilt it, add light falloff and sensor noise."""
    scene = Image.new("RGB", (W, H), (rng.randint(150, 190),) * 3)
    d = ImageDraw.Draw(scene)
    for y in range(0, H, 140):  # shelf edges
        d.rectangle((0, y, W, y + 18), fill=(110, 105, 100))
    tilted = tag.rotate(rng.uniform(-6, 6), expand=True, fillcolor=(0, 0, 0, 0))
    x = (W - tilted.width) // 2 + rng.randint(-60, 60)
    y = (H - tilted.height) // 2 + rng.randint(-40, 40)
    scene.paste(tilted, (x, y), tilted)
    shade = Image.radial_gradient("L").resize((W, H)).point(lambda v: 255 - v // 3)
    scene = Image.composite(scene, Image.new("RGB", (W, H), (40, 40, 40)), shade)
    noise = Image.effect_noise((W, H), 18).convert("RGB")
    scene = Image.blend(scene, noise, 0.06)
    return scene.filter(ImageFilter.GaussianBlur(blur))


def _price(price: float) -> str:
    pound = "£" if _has_pound() else "GBP "
    return f"{pound}{price:,.0f}" if float(price).is_integer() else f"{pound}{price:,.2f}"


def price_tag(
    *,
    name: str,
    type_: str,
    measure: str | None,
    price: float,
    item_no: str,
    previous: float | None = None,
    seed: int = 0,
    blur: float = 0.6,
) -> bytes:
    """A photo of an IKEA price tag for this item."""
    rng = random.Random(seed)
    tag = Image.new("RGBA", (900, 620), (255, 255, 255, 255))
    d = ImageDraw.Draw(tag)
    d.rectangle((0, 0, 899, 619), outline=(30, 30, 30), width=4)
    d.text((40, 30), name, font=_font(96), fill=(0, 0, 0))
    d.text((40, 150), type_, font=_font(40), fill=(0, 0, 0))
    if measure:
        d.text((40, 200), measure, font=_font(34), fill=(60, 60, 60))
    if previous is not None:
        d.rectangle((40, 270, 470, 330), fill=(255, 219, 0))
        d.text((52, 278), "New lower price", font=_font(40), fill=(0, 0, 0))
        d.text((520, 280), f"was {_price(previous)}", font=_font(38), fill=(80, 80, 80))
    d.text((40, 360), _price(price), font=_font(150), fill=(0, 0, 0))
    d.text((40, 545), f"Article number {format_item_no(item_no)}", font=_font(34), fill=(0, 0, 0))
    return _jpeg(_photograph(tag, rng, blur))


def blurry_tag(**kwargs: object) -> bytes:
    """The same tag, shot with a shaking hand: unreadable."""
    return price_tag(**kwargs, blur=22)  # type: ignore[arg-type]


def logo(seed: int = 0) -> bytes:
    """The IKEA logo on a sign: a blue box, a yellow oval, the name in blue."""
    rng = random.Random(seed)
    sign = Image.new("RGBA", (1000, 520), (0, 81, 186, 255))
    d = ImageDraw.Draw(sign)
    d.ellipse((60, 60, 940, 460), fill=(255, 218, 26))
    d.text((500, 260), "IKEA", font=_font(260), fill=(0, 81, 186), anchor="mm")
    return _jpeg(_photograph(sign, rng, 0.8))


def people(caption: str, seed: int = 0, sitting: bool = False) -> bytes:
    """A drawing of a few people (a 'team selfie', or someone sitting on a sofa)."""
    rng = random.Random(seed)
    img = Image.new("RGB", (W, H), (rng.randint(200, 240), 220, 200))
    d = ImageDraw.Draw(img)
    if sitting:
        d.rounded_rectangle((300, 650, 1300, 1000), 60, fill=(120, 90, 160))
        d.rounded_rectangle((300, 480, 1300, 700), 60, fill=(100, 75, 140))
    for i in range(1 if sitting else 4):
        cx = 800 if sitting else 300 + i * 330
        top = 330 if sitting else 300
        d.ellipse((cx - 80, top, cx + 80, top + 160), fill=(240, 200, 160))
        d.rectangle(
            (cx - 90, top + 170, cx + 90, top + 450),
            fill=rng.choice([(220, 60, 60), (60, 120, 220), (60, 180, 90), (230, 180, 40)]),
        )
    d.text((W // 2, 80), caption, font=_font(64), fill=(0, 0, 0), anchor="mm")
    return _jpeg(img)


def plain(seed: int = 0) -> bytes:
    """A photo of nothing in particular (a blurry floor)."""
    rng = random.Random(seed)
    img = Image.new("RGB", (W, H), (rng.randint(90, 140),) * 3)
    noise = Image.effect_noise((W, H), 40).convert("RGB")
    return _jpeg(Image.blend(img, noise, 0.3).filter(ImageFilter.GaussianBlur(8)))


def png(seed: int = 0) -> bytes:
    img = Image.new("RGB", (800, 600), (seed % 255, 120, 200))
    out = io.BytesIO()
    img.save(out, "PNG")
    return out.getvalue()


# Files a phone shouldn't send but someone will.
TOO_BIG = b"\xff\xd8\xff\xe0" + b"\0" * (10 * 1024 * 1024 + 10)
NOT_AN_IMAGE = b"%PDF-1.7 definitely not a photo"
TRUNCATED_JPEG = b"\xff\xd8\xff\xe0\x00\x10JFIF\x00" + b"\x13\x37" * 500  # header, then junk
