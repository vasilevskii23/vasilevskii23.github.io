#!/usr/bin/env python3
"""Grade night photos toward cold cyan/black cinematic street reference."""

from __future__ import annotations

from pathlib import Path

import cv2
import numpy as np
from PIL import Image, ImageOps

ROOT = Path(__file__).resolve().parent
INPUT = ROOT / "input"
OUT = ROOT / "output"
REF_PATH = INPUT / "reference_cyan.jpg"
ARTIFACTS = Path("/opt/cursor/artifacts")
DESKTOP = Path.home() / "Desktop" / "инста"


def load_bgr(path: Path) -> np.ndarray:
    pil = ImageOps.exif_transpose(Image.open(path)).convert("RGB")
    return cv2.cvtColor(np.array(pil), cv2.COLOR_RGB2BGR)


def save_bgr(path: Path, bgr: np.ndarray, quality: int = 92) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    rgb = cv2.cvtColor(bgr, cv2.COLOR_BGR2RGB)
    Image.fromarray(rgb).save(path, quality=quality, optimize=True)


def match_histogram_channel(source: np.ndarray, reference: np.ndarray) -> np.ndarray:
    src = source.ravel()
    ref = reference.ravel()
    src_values, src_idx, src_counts = np.unique(src, return_inverse=True, return_counts=True)
    ref_values, ref_counts = np.unique(ref, return_counts=True)
    src_cdf = np.cumsum(src_counts).astype(np.float64)
    src_cdf /= src_cdf[-1]
    ref_cdf = np.cumsum(ref_counts).astype(np.float64)
    ref_cdf /= ref_cdf[-1]
    interp = np.interp(src_cdf, ref_cdf, ref_values)
    return interp[src_idx].reshape(source.shape).astype(source.dtype)


def soft_lab_match(src_bgr: np.ndarray, ref_bgr: np.ndarray, mix: float = 0.55) -> np.ndarray:
    src_lab = cv2.cvtColor(src_bgr, cv2.COLOR_BGR2LAB)
    ref_lab = cv2.cvtColor(ref_bgr, cv2.COLOR_BGR2LAB)
    matched = np.empty_like(src_lab)
    for c in range(3):
        matched[..., c] = match_histogram_channel(src_lab[..., c], ref_lab[..., c])
    blended = cv2.addWeighted(matched, mix, src_lab, 1.0 - mix, 0)
    return cv2.cvtColor(blended, cv2.COLOR_LAB2BGR)


def crush_curve(bgr: np.ndarray) -> np.ndarray:
    lab = cv2.cvtColor(bgr, cv2.COLOR_BGR2LAB).astype(np.float32)
    l = lab[..., 0] / 255.0
    # Harder S: crush blacks, keep crisp cyan whites
    y = np.power(np.clip(l, 0, 1), 1.28)
    y = 1.14 * y - 0.06
    y = np.clip(y, 0, 1)
    hi = np.clip((y - 0.72) / 0.28, 0, 1)
    y = y * (1 - 0.18 * hi) + (0.72 + 0.28 * np.sqrt(np.clip((y - 0.72) / 0.28, 0, 1))) * hi
    lab[..., 0] = np.clip(y * 255.0, 0, 255)
    return cv2.cvtColor(lab.astype(np.uint8), cv2.COLOR_LAB2BGR)


def cyan_black_grade(bgr: np.ndarray) -> np.ndarray:
    """Cold monochrome-cyan: kill warm, push cyan highlights, blue-black shadows."""
    img = bgr.astype(np.float32) / 255.0
    b, g, r = cv2.split(img)
    lum = 0.114 * b + 0.587 * g + 0.299 * r

    # Desaturate warm channels hard
    warm = np.clip((r - b) * 2.2 + (r - g) * 1.0, 0, 1)
    r = np.clip(r - 0.22 * warm, 0, 1)
    g = np.clip(g - 0.08 * warm, 0, 1)

    # Pull global toward cyan via luminance mix
    cyan_r = lum * 0.55
    cyan_g = lum * 0.92
    cyan_b = np.clip(lum * 1.15, 0, 1)
    mix = 0.62
    r = r * (1 - mix) + cyan_r * mix
    g = g * (1 - mix) + cyan_g * mix
    b = b * (1 - mix) + cyan_b * mix

    # Extra cyan lift on bright architecture / lights
    hi = np.clip((lum - 0.35) / 0.55, 0, 1)
    b = np.clip(b + 0.10 * hi, 0, 1)
    g = np.clip(g + 0.06 * hi, 0, 1)
    r = np.clip(r - 0.04 * hi, 0, 1)

    # Shadows: near-black with slight blue
    shadow = np.clip(1.0 - lum * 1.9, 0, 1)
    r = np.clip(r * (1 - 0.55 * shadow), 0, 1)
    g = np.clip(g * (1 - 0.45 * shadow), 0, 1)
    b = np.clip(b * (1 - 0.28 * shadow) + 0.02 * shadow, 0, 1)

    # Controlled cyan saturation only
    mean = (r + g + b) / 3.0
    sat = 0.72 + 0.35 * hi
    r = np.clip(mean + (r - mean) * sat, 0, 1)
    g = np.clip(mean + (g - mean) * sat, 0, 1)
    b = np.clip(mean + (b - mean) * sat, 0, 1)

    return (cv2.merge([b, g, r]) * 255.0).astype(np.uint8)


def cyan_bloom(bgr: np.ndarray) -> np.ndarray:
    hsv = cv2.cvtColor(bgr, cv2.COLOR_BGR2HSV).astype(np.float32)
    h, s, v = cv2.split(hsv)
    bright = np.clip((v - 95.0) / 110.0, 0, 1)
    bloom = cv2.GaussianBlur((v * bright).astype(np.uint8), (0, 0), 10).astype(np.float32)
    v = np.clip(v + 0.32 * bloom, 0, 255)
    # Soft cyan cast on bloomed lights
    s = np.clip(s * (1 - 0.25 * bright) + 40.0 * bright, 0, 255)
    # Hue pull toward cyan (~90 in OpenCV HSV)
    h = h * (1 - 0.35 * bright) + 90.0 * 0.35 * bright
    return cv2.cvtColor(cv2.merge([h, s, v]).astype(np.uint8), cv2.COLOR_HSV2BGR)


def guided_sharpen(bgr: np.ndarray) -> np.ndarray:
    denoise = cv2.bilateralFilter(bgr, d=5, sigmaColor=30, sigmaSpace=5)
    blur = cv2.GaussianBlur(denoise, (0, 0), 1.5)
    sharp = cv2.addWeighted(denoise, 1.42, blur, -0.42, 0)
    return sharp


def lower_motion_haze(bgr: np.ndarray) -> np.ndarray:
    """Subtle horizontal streak in lower third — reference drive-by feel, light touch."""
    h, w = bgr.shape[:2]
    y0 = int(h * 0.62)
    band = bgr[y0:].copy()
    streak = cv2.GaussianBlur(band, (21, 1), 0)
    # Only blend dark/mid motion areas, keep bright architecture
    lum = cv2.cvtColor(band, cv2.COLOR_BGR2GRAY).astype(np.float32) / 255.0
    mask = np.clip(1.0 - (lum - 0.25) / 0.45, 0, 1)[..., None]
    blended = (band.astype(np.float32) * (1 - 0.28 * mask) + streak.astype(np.float32) * (0.28 * mask))
    out = bgr.copy()
    out[y0:] = np.clip(blended, 0, 255).astype(np.uint8)
    return out


def deepen_dark(bgr: np.ndarray) -> np.ndarray:
    lab = cv2.cvtColor(bgr, cv2.COLOR_BGR2LAB).astype(np.float32)
    l = lab[..., 0]
    dark = np.clip((85.0 - l) / 85.0, 0, 1)
    l = l - 28.0 * dark
    lab[..., 0] = np.clip(l, 0, 255)
    return cv2.cvtColor(lab.astype(np.uint8), cv2.COLOR_LAB2BGR)


def vignette(bgr: np.ndarray, strength: float = 0.45) -> np.ndarray:
    h, w = bgr.shape[:2]
    y, x = np.ogrid[:h, :w]
    cy, cx = h / 2.0, w / 2.0
    dist = np.sqrt(((x - cx) / (cx * 0.98)) ** 2 + ((y - cy) / (cy * 0.98)) ** 2)
    mask = 1.0 - strength * np.clip(dist ** 1.65, 0, 1)
    return np.clip(bgr.astype(np.float32) * mask[..., None], 0, 255).astype(np.uint8)


def film_grain(bgr: np.ndarray, amount: float = 2.0, seed: int = 42) -> np.ndarray:
    noise = np.random.default_rng(seed).normal(0, amount, bgr.shape[:2]).astype(np.float32)
    return np.clip(bgr.astype(np.float32) + noise[..., None], 0, 255).astype(np.uint8)


def match_brightness(final: np.ndarray, ref: np.ndarray) -> np.ndarray:
    fl = cv2.cvtColor(final, cv2.COLOR_BGR2LAB).astype(np.float32)
    rl = cv2.cvtColor(ref, cv2.COLOR_BGR2LAB).astype(np.float32)
    scale = (0.50 * float(rl[..., 0].mean()) / max(float(fl[..., 0].mean()), 1.0)) + 0.50
    fl[..., 0] = np.clip(fl[..., 0] * scale, 0, 255)
    return cv2.cvtColor(fl.astype(np.uint8), cv2.COLOR_LAB2BGR)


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
        cv2.putText(combo, text, (x, 48), cv2.FONT_HERSHEY_SIMPLEX, 1.0, (200, 255, 255), 2, cv2.LINE_AA)
    return combo


def process_one(src: np.ndarray, ref: np.ndarray, seed: int) -> np.ndarray:
    exposed = cv2.convertScaleAbs(src, alpha=0.78, beta=-18)
    matched = soft_lab_match(exposed, ref, mix=0.52)
    sharp = guided_sharpen(matched)
    toned = crush_curve(sharp)
    graded = cyan_black_grade(toned)
    bloomed = cyan_bloom(graded)
    haze = lower_motion_haze(bloomed)
    deep = deepen_dark(haze)
    vign = vignette(deep, strength=0.42)
    grainy = film_grain(vign, amount=1.8, seed=seed)
    return match_brightness(grainy, ref)


def resize_max(bgr: np.ndarray, max_side: int = 2400) -> np.ndarray:
    if max(bgr.shape[:2]) <= max_side:
        return bgr
    s = max_side / max(bgr.shape[:2])
    return cv2.resize(bgr, None, fx=s, fy=s, interpolation=cv2.INTER_AREA)


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    ARTIFACTS.mkdir(parents=True, exist_ok=True)
    DESKTOP.mkdir(parents=True, exist_ok=True)

    ref = load_bgr(REF_PATH)
    rh, rw = ref.shape[:2]
    ref_core = ref[int(rh * 0.05) : int(rh * 0.95), int(rw * 0.08) : int(rw * 0.92)]

    sources = sorted(INPUT.glob("source_*.jpg"))
    if not sources:
        raise SystemExit("no source_*.jpg")

    thumbs = []
    for i, path in enumerate(sources, start=1):
        print(f"[{i}/{len(sources)}] {path.name}")
        src = load_bgr(path)
        final = process_one(src, ref_core, seed=100 + i)
        web = resize_max(final, 2400)
        cmp = make_side_by_side(src, final, "Before", "After (cyan night)")

        stem = f"cyan_night_{i:02d}"
        save_bgr(OUT / f"{stem}_full.jpg", final, quality=93)
        save_bgr(OUT / f"{stem}_web.jpg", web, quality=90)
        save_bgr(OUT / f"{stem}_compare.jpg", cmp, quality=86)
        save_bgr(ARTIFACTS / f"{stem}.jpg", web, quality=90)
        save_bgr(DESKTOP / f"{stem}.jpg", web, quality=90)
        thumbs.append(resize_max(final, 900))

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
    rows = [np.hstack(padded[r * 3 : (r + 1) * 3]) for r in range(4)]
    sheet = np.vstack(rows)
    save_bgr(OUT / "cyan_contact_sheet.jpg", sheet, quality=88)
    save_bgr(ARTIFACTS / "cyan_night_contact_sheet.jpg", sheet, quality=88)
    save_bgr(DESKTOP / "cyan_night_contact_sheet.jpg", sheet, quality=88)
    print("done", len(sources))


if __name__ == "__main__":
    main()
