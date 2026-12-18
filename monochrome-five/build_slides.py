#!/usr/bin/env python3
"""Build a 5-slide monochrome Instagram carousel (1080×1350) from one portrait."""

from __future__ import annotations

from pathlib import Path

from PIL import Image, ImageDraw, ImageEnhance, ImageFilter, ImageFont, ImageOps

ROOT = Path(__file__).resolve().parent
ASSETS = ROOT / "assets"
FONTS = ROOT / "fonts"
OUT = ROOT / "slides"
ART = Path("/opt/cursor/artifacts/monochrome-five")
DESK = Path.home() / "Desktop" / "инста"

W, H = 1080, 1350
MARGIN = 48
SOURCE = ASSETS / "source.jpg"


def font(name: str, size: int) -> ImageFont.FreeTypeFont:
    return ImageFont.truetype(str(FONTS / name), size)


def to_mono(im: Image.Image) -> Image.Image:
    """True monochrome with a slight film contrast curve."""
    g = ImageOps.grayscale(im)
    g = ImageOps.autocontrast(g, cutoff=0.4)
    g = ImageEnhance.Contrast(g).enhance(1.12)
    g = ImageEnhance.Brightness(g).enhance(0.98)
    return g.convert("RGB")


def zoom_crop(
    path: Path,
    size: tuple[int, int],
    focus=(0.5, 0.4),
    zoom: float = 1.0,
) -> Image.Image:
    """Cover-crop into size with optional zoom (>1 = tighter)."""
    im = Image.open(path).convert("RGB")
    tw, th = size
    # Effective canvas before cover: zoom shrinks the usable source window
    scale = max(tw / im.width, th / im.height) * zoom
    nw, nh = int(im.width * scale), int(im.height * scale)
    im = im.resize((nw, nh), Image.Resampling.LANCZOS)
    cx, cy = int(nw * focus[0]), int(nh * focus[1])
    left = max(0, min(nw - tw, cx - tw // 2))
    top = max(0, min(nh - th, cy - th // 2))
    return im.crop((left, top, left + tw, top + th))


def polish(im: Image.Image, contrast=1.08, sharp=1.25) -> Image.Image:
    im = ImageEnhance.Contrast(im).enhance(contrast)
    im = ImageEnhance.Sharpness(im).enhance(sharp)
    return im


def vignette(im: Image.Image, strength=140, soft=44) -> Image.Image:
    w, h = im.size
    mask = Image.new("L", (w, h), 0)
    d = ImageDraw.Draw(mask)
    for i in range(soft):
        a = int(strength * ((i + 1) / soft) ** 1.75)
        d.rectangle([i, i, w - 1 - i, h - 1 - i], outline=a)
    mask = mask.filter(ImageFilter.GaussianBlur(soft))
    dark = Image.new("RGB", (w, h), (6, 6, 6))
    return Image.composite(dark, im, mask)


def frame(im: Image.Image, pad=28, width=2) -> Image.Image:
    d = ImageDraw.Draw(im)
    d.rectangle(
        [pad, pad, im.width - pad - 1, im.height - pad - 1],
        outline=(255, 255, 255),
        width=width,
    )
    return im


def index_label(im: Image.Image, n: int, total: int = 5) -> Image.Image:
    d = ImageDraw.Draw(im)
    f = font("SpaceMono-Regular.ttf", 20)
    text = f"{n:02d} — {total:02d}"
    # soft shadow then white
    d.text((MARGIN + 1, H - 56), text, fill=(0, 0, 0), font=f)
    d.text((MARGIN, H - 57), text, fill=(255, 255, 255), font=f)
    return im


def grain(im: Image.Image, amount: float = 0.018) -> Image.Image:
    """Subtle film grain via a downscaled noise overlay."""
    import random

    w, h = im.size
    sw, sh = max(1, w // 3), max(1, h // 3)
    noise = Image.new("L", (sw, sh))
    px = noise.load()
    rnd = random.Random(17)
    amp = max(1, int(40 * amount / 0.018))
    for y in range(sh):
        for x in range(sw):
            px[x, y] = 128 + rnd.randint(-amp, amp)
    noise = noise.resize((w, h), Image.Resampling.BILINEAR)
    noise_rgb = Image.merge("RGB", (noise, noise, noise))
    return Image.blend(im, noise_rgb, min(0.12, amount * 4))


def finish(im: Image.Image, n: int, add_grain: bool = True) -> Image.Image:
    im = to_mono(im)
    im = polish(im)
    im = vignette(im)
    if add_grain:
        im = grain(im, 0.016)
    frame(im)
    return index_label(im, n)


def slide_01() -> Image.Image:
    # Establishing — waist-up, hands + face in frame
    im = zoom_crop(SOURCE, (W, H), focus=(0.48, 0.52), zoom=1.05)
    return finish(im, 1)


def slide_02() -> Image.Image:
    # Classic head & shoulders
    im = zoom_crop(SOURCE, (W, H), focus=(0.49, 0.30), zoom=1.55)
    return finish(im, 2)


def slide_03() -> Image.Image:
    # Extreme face — eyes looking up
    im = zoom_crop(SOURCE, (W, H), focus=(0.50, 0.22), zoom=2.55)
    return finish(im, 3, add_grain=True)


def slide_04() -> Image.Image:
    # Detail — Amor tattoo + clasped hands / ring
    im = zoom_crop(SOURCE, (W, H), focus=(0.34, 0.70), zoom=1.95)
    return finish(im, 4)


def slide_05() -> Image.Image:
    # Atmospheric three-quarter — gaze + space toward amp side
    im = zoom_crop(SOURCE, (W, H), focus=(0.55, 0.38), zoom=1.35)
    im = finish(im, 5)
    # Minimal lockup: quiet serif word from the tattoo motif
    d = ImageDraw.Draw(im)
    serif = font("InstrumentSerif-Italic.ttf", 54)
    label = "amor"
    bbox = d.textbbox((0, 0), label, font=serif)
    tw = bbox[2] - bbox[0]
    x = W - MARGIN - tw - 8
    y = MARGIN + 18
    d.text((x + 1, y + 1), label, fill=(0, 0, 0), font=serif)
    d.text((x, y), label, fill=(240, 240, 240), font=serif)
    return im


def preview_sheet(slides: list[Image.Image]) -> Image.Image:
    """Horizontal contact sheet of all five slides."""
    gap = 16
    thumb_w = 320
    thumb_h = int(thumb_w * H / W)
    sheet_w = gap + len(slides) * (thumb_w + gap)
    sheet_h = gap * 2 + thumb_h + 48
    sheet = Image.new("RGB", (sheet_w, sheet_h), (12, 12, 12))
    d = ImageDraw.Draw(sheet)
    title_f = font("SpaceMono-Regular.ttf", 18)
    d.text((gap, 14), "MONOCHROME FIVE  ·  1080×1350", fill=(200, 200, 200), font=title_f)
    y0 = 48
    for i, s in enumerate(slides):
        t = s.resize((thumb_w, thumb_h), Image.Resampling.LANCZOS)
        x = gap + i * (thumb_w + gap)
        sheet.paste(t, (x, y0))
    return sheet


def save_jpeg(im: Image.Image, path: Path, quality: int = 92) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    rgb = im.convert("RGB")
    rgb.save(path, "JPEG", quality=quality, optimize=True, progressive=True)


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    ART.mkdir(parents=True, exist_ok=True)
    DESK.mkdir(parents=True, exist_ok=True)

    builders = [slide_01, slide_02, slide_03, slide_04, slide_05]
    slides: list[Image.Image] = []
    for i, fn in enumerate(builders, start=1):
        im = fn()
        slides.append(im)
        name = f"carousel_{i:02d}.jpg"
        save_jpeg(im, OUT / name)
        save_jpeg(im, ART / name)
        save_jpeg(im, DESK / f"monochrome_five_{i:02d}.jpg")
        print(f"wrote {name} {im.size}")

    sheet = preview_sheet(slides)
    save_jpeg(sheet, OUT / "carousel_preview.jpg", quality=90)
    save_jpeg(sheet, ART / "carousel_preview.jpg", quality=90)
    save_jpeg(sheet, DESK / "monochrome_five_preview.jpg", quality=90)
    print("wrote carousel_preview.jpg", sheet.size)

    # Mirror individual files already written to ART above.


if __name__ == "__main__":
    main()
