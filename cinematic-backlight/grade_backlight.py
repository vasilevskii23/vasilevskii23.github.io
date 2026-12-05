#!/usr/bin/env python3
"""Cinematic grade tuned for backlight / contre-jour macro photos.

Enhances translucent glow, rim-light bloom, soft film contrast,
warm highlight spill and gentle teal-cooled shadows.
"""
from __future__ import annotations

import argparse
from pathlib import Path

import numpy as np
from PIL import Image, ImageEnhance, ImageFilter, ImageOps

ROOT = Path(__file__).resolve().parent
IN_DIR = ROOT / "input"
OUT_DIR = ROOT / "output"


def soft_bloom(arr: np.ndarray, strength: float = 0.42) -> np.ndarray:
    """Halation: blur bright regions and screen-blend back."""
    img = Image.fromarray((np.clip(arr, 0, 1) * 255).astype(np.uint8))
    # Extract highlight mask
    luma = 0.2126 * arr[..., 0] + 0.7152 * arr[..., 1] + 0.0722 * arr[..., 2]
    mask = np.clip((luma - 0.55) / 0.35, 0, 1) ** 1.35
    # Large soft glow
    glow = img.filter(ImageFilter.GaussianBlur(radius=max(8, min(img.size) // 90)))
    glow2 = img.filter(ImageFilter.GaussianBlur(radius=max(18, min(img.size) // 45)))
    g1 = np.asarray(glow, dtype=np.float32) / 255.0
    g2 = np.asarray(glow2, dtype=np.float32) / 255.0
    bloom = g1 * 0.55 + g2 * 0.45
    m = mask[..., None]
    # Screen blend of bloom into original, weighted by highlight mask
    screened = 1.0 - (1.0 - arr) * (1.0 - bloom)
    return np.clip(arr * (1 - strength * m) + screened * (strength * m) + bloom * 0.08 * m, 0, 1)


def grade(src: Image.Image) -> Image.Image:
    src = ImageOps.exif_transpose(src).convert("RGB")
    # Mild denoise before grade — keeps petal texture, softens noise in shadows
    src = src.filter(ImageFilter.MedianFilter(size=3))

    arr = np.asarray(src, dtype=np.float32) / 255.0
    r, g, b = arr[..., 0].copy(), arr[..., 1].copy(), arr[..., 2].copy()
    luma = 0.2126 * r + 0.7152 * g + 0.0722 * b

    # Slight saturation lift in midtones, protect extreme highlights
    sat = 1.08 - 0.18 * np.clip((luma - 0.7) / 0.3, 0, 1)
    mean = (r + g + b) / 3.0
    r = mean + (r - mean) * sat
    g = mean + (g - mean) * sat
    b = mean + (b - mean) * sat

    # Warm golden spill in bright translucent zones (rim / backlight)
    hi = np.clip((luma - 0.42) / 0.48, 0, 1) ** 1.15
    r = r + hi * 0.055
    g = g + hi * 0.022
    b = b - hi * 0.035

    # Preserve / gently boost lime-green cores without neon clipping
    greenish = np.clip((g - r) * 2.2 + (g - b) * 1.4, 0, 1) * np.clip(luma, 0, 1)
    g = g + greenish * 0.06
    r = r - greenish * 0.015
    b = b - greenish * 0.04

    # Soft pink petal midtones
    mid = np.clip(1.0 - np.abs(luma - 0.52) * 2.6, 0, 1)
    pink = np.clip((r - g) * 1.8 + (r - b) * 0.6, 0, 1)
    r = r + mid * pink * 0.04
    b = b - mid * pink * 0.02

    # Cooler, lifted shadows (film toe) — avoid crushed blacks
    sw = np.clip(1.0 - luma * 1.55, 0, 1) ** 1.2
    r = r + sw * (-0.02) + sw * 0.035  # lift
    g = g + sw * (0.01) + sw * 0.035
    b = b + sw * (0.055) + sw * 0.04

    x = np.clip(np.stack([r, g, b], axis=-1), 0, 1)

    # Soft S-curve: deeper presence, open translucent mids
    x = np.clip((x - 0.5) * 1.18 + 0.5, 0, 1)
    # Highlight shoulder — keep glow without hard clip
    over = np.clip(x - 0.78, 0, None)
    x = np.clip(x - over * 0.32, 0, 1)
    # Lift blacks slightly for cinematic haze
    x = x * 0.96 + 0.025

    # Backlight bloom / Pro-Mist style halation
    x = soft_bloom(x, strength=0.48)

    img = Image.fromarray((np.clip(x, 0, 1) * 255).astype(np.uint8), "RGB")
    img = ImageEnhance.Contrast(img).enhance(1.08)
    img = ImageEnhance.Color(img).enhance(1.04)
    img = ImageEnhance.Brightness(img).enhance(1.02)

    # Soft vignette — frames the glowing center
    w, h = img.size
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    rx = (xx - w / 2) / (w * 0.78)
    ry = (yy - h / 2) / (h * 0.82)
    dist = np.sqrt(rx * rx + ry * ry)
    vig = 1.0 - np.clip((dist - 0.45) / 0.95, 0, 1) * 0.38
    arr2 = np.asarray(img, dtype=np.float32) * vig[..., None]
    img = Image.fromarray(np.clip(arr2, 0, 255).astype(np.uint8))

    # Fine film grain — stronger in midtones/shadows
    rng = np.random.default_rng(23)
    grain = rng.normal(0, 6.5, size=(h, w, 1)).astype(np.float32)
    chroma = rng.normal(0, 1.6, size=(h, w, 3)).astype(np.float32)
    lum = np.asarray(img.convert("L"), dtype=np.float32) / 255.0
    gs = (1.15 - lum * 0.55)[..., None]
    arr3 = np.asarray(img, dtype=np.float32) + grain * gs + chroma * 0.45
    img = Image.fromarray(np.clip(arr3, 0, 255).astype(np.uint8))

    # Micro-contrast on petal texture without crunching glow
    return img.filter(ImageFilter.UnsharpMask(radius=1.2, percent=55, threshold=4))


def process_one(src: Path, dst: Path, quality: int = 92) -> None:
    out = grade(Image.open(src))
    dst.parent.mkdir(parents=True, exist_ok=True)
    out.save(dst, "JPEG", quality=quality, optimize=True, progressive=True)


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--input", type=Path, default=IN_DIR)
    p.add_argument("--output", type=Path, default=OUT_DIR)
    p.add_argument("--quality", type=int, default=92)
    args = p.parse_args()

    files = sorted(args.input.glob("*.jpg")) + sorted(args.input.glob("*.jpeg"))
    if not files:
        raise SystemExit(f"No JPEG files in {args.input}")

    for i, src in enumerate(files, 1):
        dst = args.output / f"cinematic_{i:02d}.jpg"
        print(f"{src.name} → {dst.name}")
        process_one(src, dst, quality=args.quality)
        # Also keep web-sized preview
        im = Image.open(dst)
        im.thumbnail((1600, 1600), Image.Resampling.LANCZOS)
        im.save(args.output / f"cinematic_{i:02d}_web.jpg", "JPEG", quality=85, optimize=True)

    print(f"Done: {len(files)} photos → {args.output}")


if __name__ == "__main__":
    main()
