#!/usr/bin/env python3
"""Cinematic Christmas-night grade for St. Petersburg holiday photos.

Look: crushed winter blacks, teal/navy shadows, amber fairy-light punch,
ice-blue LED lift, soft bloom, film grain, vignette.
"""

from __future__ import annotations

from pathlib import Path

import cv2
import numpy as np
from PIL import Image, ImageOps

ROOT = Path(__file__).resolve().parent
INPUT = ROOT / "input"
OUT = ROOT / "output"
ARTIFACTS = Path("/opt/cursor/artifacts")
DESKTOP = Path.home() / "Desktop" / "инста"


def load_bgr(path: Path) -> np.ndarray:
    pil = ImageOps.exif_transpose(Image.open(path)).convert("RGB")
    return cv2.cvtColor(np.array(pil), cv2.COLOR_RGB2BGR)


def save_bgr(path: Path, bgr: np.ndarray, quality: int = 92) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    rgb = cv2.cvtColor(bgr, cv2.COLOR_BGR2RGB)
    Image.fromarray(rgb).save(path, quality=quality, optimize=True)


def guided_sharpen(bgr: np.ndarray) -> np.ndarray:
    denoise = cv2.bilateralFilter(bgr, d=5, sigmaColor=26, sigmaSpace=5)
    blur = cv2.GaussianBlur(denoise, (0, 0), 1.55)
    sharp = cv2.addWeighted(denoise, 1.45, blur, -0.45, 0)
    gray = cv2.cvtColor(sharp, cv2.COLOR_BGR2GRAY).astype(np.float32)
    hp = gray - cv2.GaussianBlur(gray, (0, 0), 2.8)
    out = sharp.astype(np.float32)
    out += 0.16 * hp[..., None]
    return np.clip(out, 0, 255).astype(np.uint8)


def filmic_curve(bgr: np.ndarray) -> np.ndarray:
    """Cinematic S-curve: crush blacks, soft highlight roll-off."""
    lab = cv2.cvtColor(bgr, cv2.COLOR_BGR2LAB).astype(np.float32)
    l = lab[..., 0] / 255.0
    y = np.power(np.clip(l, 0, 1), 1.22)
    y = 1.12 * y - 0.05
    y = np.clip(y, 0, 1)
    hi = np.clip((y - 0.76) / 0.24, 0, 1)
    rolled = 0.76 + 0.24 * np.sqrt(np.clip((y - 0.76) / 0.24, 0, 1))
    y = y * (1 - 0.24 * hi) + rolled * hi
    lab[..., 0] = np.clip(y * 255.0, 0, 255)
    return cv2.cvtColor(lab.astype(np.uint8), cv2.COLOR_LAB2BGR)


def christmas_cinematic_grade(bgr: np.ndarray) -> np.ndarray:
    """Warm fairy lights + ice LEDs + navy winter shadows."""
    img = bgr.astype(np.float32) / 255.0
    b, g, r = cv2.split(img)
    lum = 0.114 * b + 0.587 * g + 0.299 * r

    warm = np.clip((r - b) * 2.8 + (r - g) * 1.35, 0, 1)
    cool = np.clip((b - r) * 2.5 + (g - r) * 0.35, 0, 1)
    white_led = np.clip((lum - 0.42) / 0.45, 0, 1) * np.clip(1.0 - warm * 1.4, 0, 1)

    # Amber / gold punch on warm holiday lights and lit stone
    warm_w = warm * np.clip(lum + 0.18, 0, 1)
    r = np.clip(r + 0.18 * warm_w, 0, 1)
    g = np.clip(g + 0.07 * warm_w, 0, 1)
    b = np.clip(b - 0.12 * warm_w, 0, 1)

    # Ice-blue lift on cool LEDs / blue dome / star toppers
    cool_w = cool * np.clip(lum * 1.15 + 0.05, 0, 1)
    b = np.clip(b + 0.16 * cool_w, 0, 1)
    g = np.clip(g + 0.06 * cool_w, 0, 1)
    r = np.clip(r - 0.07 * cool_w, 0, 1)

    # Soft silver-cyan on bright white Christmas tree lights
    b = np.clip(b + 0.07 * white_led, 0, 1)
    g = np.clip(g + 0.035 * white_led, 0, 1)
    r = np.clip(r - 0.02 * white_led, 0, 1)

    # Deep navy / teal cinematic shadows (winter night)
    shadow = np.clip(1.0 - lum * 1.85, 0, 1)
    b = np.clip(b + 0.065 * shadow, 0, 1)
    g = np.clip(g + 0.018 * shadow, 0, 1)
    r = np.clip(r - 0.045 * shadow, 0, 1)
    r = np.clip(r * (1 - 0.22 * shadow), 0, 1)
    g = np.clip(g * (1 - 0.12 * shadow), 0, 1)

    # Selective saturation: richer lights, quieter mud
    mean = (r + g + b) / 3.0
    sat = 0.92 + 0.38 * np.clip(lum * 1.35, 0, 1) + 0.12 * warm + 0.10 * cool
    r = np.clip(mean + (r - mean) * sat, 0, 1)
    g = np.clip(mean + (g - mean) * sat, 0, 1)
    b = np.clip(mean + (b - mean) * sat, 0, 1)

    return (cv2.merge([b, g, r]) * 255.0).astype(np.uint8)


def fairy_bloom(bgr: np.ndarray) -> np.ndarray:
    """Soft glow on holiday lights — cinematic Christmas sparkle."""
    hsv = cv2.cvtColor(bgr, cv2.COLOR_BGR2HSV).astype(np.float32)
    h, s, v = cv2.split(hsv)
    bright = np.clip((v - 105.0) / 95.0, 0, 1)

    bloom = cv2.GaussianBlur((v * bright).astype(np.uint8), (0, 0), 9).astype(np.float32)
    wide = cv2.GaussianBlur((v * bright).astype(np.uint8), (0, 0), 22).astype(np.float32)
    v = np.clip(v + 0.30 * bloom + 0.12 * wide, 0, 255)
    s = np.clip(s + 22.0 * bright - 8.0 * (1.0 - bright), 0, 255)

    # Slight hue pull: warm lights → gold, cool lights stay icy
    # OpenCV H: gold ~15–25, cyan ~90
    warm_mask = np.clip((s / 255.0) * bright * np.clip(1.0 - np.abs(h - 18.0) / 40.0, 0, 1), 0, 1)
    cool_mask = np.clip(bright * np.clip(1.0 - np.abs(h - 95.0) / 50.0, 0, 1), 0, 1)
    h = h * (1 - 0.25 * warm_mask) + 18.0 * 0.25 * warm_mask
    h = h * (1 - 0.18 * cool_mask) + 95.0 * 0.18 * cool_mask

    return cv2.cvtColor(cv2.merge([h, s, v]).astype(np.uint8), cv2.COLOR_HSV2BGR)


def deepen_winter_dark(bgr: np.ndarray) -> np.ndarray:
    lab = cv2.cvtColor(bgr, cv2.COLOR_BGR2LAB).astype(np.float32)
    l = lab[..., 0]
    dark = np.clip((88.0 - l) / 88.0, 0, 1)
    # Slight mid lift so trees/architecture don't go muddy
    mid = np.clip(1.0 - np.abs(l - 120.0) / 70.0, 0, 1)
    l = l - 24.0 * dark + 6.0 * mid
    lab[..., 0] = np.clip(l, 0, 255)
    # Cool A/B nudge in shadows
    lab[..., 1] = np.clip(lab[..., 1] - 3.0 * dark, 0, 255)  # less red
    lab[..., 2] = np.clip(lab[..., 2] - 5.0 * dark, 0, 255)  # more blue
    return cv2.cvtColor(lab.astype(np.uint8), cv2.COLOR_LAB2BGR)


def vignette(bgr: np.ndarray, strength: float = 0.40) -> np.ndarray:
    h, w = bgr.shape[:2]
    y, x = np.ogrid[:h, :w]
    cy, cx = h / 2.0, w / 2.0
    dist = np.sqrt(((x - cx) / (cx * 1.0)) ** 2 + ((y - cy) / (cy * 1.05)) ** 2)
    mask = 1.0 - strength * np.clip(dist ** 1.55, 0, 1)
    return np.clip(bgr.astype(np.float32) * mask[..., None], 0, 255).astype(np.uint8)


def film_grain(bgr: np.ndarray, amount: float = 2.1, seed: int = 7) -> np.ndarray:
    rng = np.random.default_rng(seed)
    noise = rng.normal(0, amount, bgr.shape[:2]).astype(np.float32)
    chroma = rng.normal(0, amount * 0.22, (*bgr.shape[:2], 3)).astype(np.float32)
    lum = cv2.cvtColor(bgr, cv2.COLOR_BGR2GRAY).astype(np.float32) / 255.0
    gain = (1.15 - 0.4 * lum)[..., None]
    out = bgr.astype(np.float32) + noise[..., None] * gain + chroma * 0.55
    return np.clip(out, 0, 255).astype(np.uint8)


def cinema_crop_239(bgr: np.ndarray) -> np.ndarray:
    """Center crop to ~2.39:1 widescreen."""
    h, w = bgr.shape[:2]
    target = 2.39
    cur = w / h
    if cur >= target:
        new_w = int(round(h * target))
        x0 = (w - new_w) // 2
        return bgr[:, x0 : x0 + new_w]
    new_h = int(round(w / target))
    y0 = (h - new_h) // 2
    return bgr[y0 : y0 + new_h, :]


def make_side_by_side(a: np.ndarray, b: np.ndarray, label_a: str, label_b: str) -> np.ndarray:
    h = 1400

    def fit(img: np.ndarray) -> np.ndarray:
        scale = h / img.shape[0]
        return cv2.resize(img, (int(img.shape[1] * scale), h), interpolation=cv2.INTER_AREA)

    left, right = fit(a), fit(b)
    max_w = max(left.shape[1], right.shape[1])

    def pad(img: np.ndarray) -> np.ndarray:
        if img.shape[1] == max_w:
            return img
        canvas = np.zeros((h, max_w, 3), dtype=np.uint8)
        x0 = (max_w - img.shape[1]) // 2
        canvas[:, x0 : x0 + img.shape[1]] = img
        return canvas

    left, right = pad(left), pad(right)
    combo = np.hstack([left, right])
    for text, x in ((label_a, 24), (label_b, max_w + 24)):
        cv2.putText(combo, text, (x, 48), cv2.FONT_HERSHEY_SIMPLEX, 1.0, (220, 235, 255), 2, cv2.LINE_AA)
    return combo


def process_one(src: np.ndarray, seed: int) -> np.ndarray:
    # Slight underexposure base for night cinema feel
    exposed = cv2.convertScaleAbs(src, alpha=0.90, beta=-8)
    sharp = guided_sharpen(exposed)
    toned = filmic_curve(sharp)
    graded = christmas_cinematic_grade(toned)
    bloomed = fairy_bloom(graded)
    deep = deepen_winter_dark(bloomed)
    vign = vignette(deep, strength=0.38)
    return film_grain(vign, amount=2.0, seed=seed)


def resize_max(bgr: np.ndarray, max_side: int = 2400) -> np.ndarray:
    if max(bgr.shape[:2]) <= max_side:
        return bgr
    s = max_side / max(bgr.shape[:2])
    return cv2.resize(bgr, None, fx=s, fy=s, interpolation=cv2.INTER_AREA)


def build_contact_sheet(thumbs: list[np.ndarray], cols: int = 3) -> np.ndarray:
    cell_h = 720
    cells = []
    for img in thumbs:
        scale = cell_h / img.shape[0]
        resized = cv2.resize(img, (int(img.shape[1] * scale), cell_h), interpolation=cv2.INTER_AREA)
        cells.append(resized)
    max_w = max(c.shape[1] for c in cells)
    padded = []
    for c in cells:
        canvas = np.zeros((cell_h, max_w, 3), dtype=np.uint8)
        x0 = (max_w - c.shape[1]) // 2
        canvas[:, x0 : x0 + c.shape[1]] = c
        padded.append(canvas)
    # Pad to full grid
    while len(padded) % cols:
        padded.append(np.zeros((cell_h, max_w, 3), dtype=np.uint8))
    rows = [np.hstack(padded[r * cols : (r + 1) * cols]) for r in range(len(padded) // cols)]
    return np.vstack(rows)


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    ARTIFACTS.mkdir(parents=True, exist_ok=True)
    DESKTOP.mkdir(parents=True, exist_ok=True)

    sources = sorted(INPUT.glob("source_*.jpg"))
    if not sources:
        raise SystemExit("no source_*.jpg in input/")

    thumbs: list[np.ndarray] = []
    for i, path in enumerate(sources, start=1):
        print(f"[{i}/{len(sources)}] {path.name}", flush=True)
        src = load_bgr(path)
        final = process_one(src, seed=30 + i)
        cinema = cinema_crop_239(final)
        web = resize_max(final, 2400)
        web_cinema = resize_max(cinema, 2400)
        cmp = make_side_by_side(src, final, "Before", "After (Xmas cinematic)")

        stem = f"xmas_cine_{i:02d}"
        save_bgr(OUT / f"{stem}_full.jpg", final, quality=93)
        save_bgr(OUT / f"{stem}_web.jpg", web, quality=90)
        save_bgr(OUT / f"{stem}_cinema.jpg", web_cinema, quality=90)
        save_bgr(OUT / f"{stem}_compare.jpg", cmp, quality=86)
        save_bgr(ARTIFACTS / f"{stem}.jpg", web, quality=90)
        save_bgr(ARTIFACTS / f"{stem}_cinema.jpg", web_cinema, quality=90)
        save_bgr(DESKTOP / f"{stem}.jpg", web, quality=90)
        save_bgr(DESKTOP / f"{stem}_cinema.jpg", web_cinema, quality=90)
        thumbs.append(resize_max(final, 900))

    sheet = build_contact_sheet(thumbs, cols=3)
    save_bgr(OUT / "xmas_contact_sheet.jpg", sheet, quality=88)
    save_bgr(ARTIFACTS / "xmas_contact_sheet.jpg", sheet, quality=88)
    save_bgr(DESKTOP / "xmas_contact_sheet.jpg", sheet, quality=88)
    print("done:", len(sources), "photos")


if __name__ == "__main__":
    main()
