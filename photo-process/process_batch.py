#!/usr/bin/env python3
"""Grade night architecture photos toward Savior on Spilled Blood reference look."""

from __future__ import annotations

from pathlib import Path

import cv2
import numpy as np
from PIL import Image, ImageOps

ROOT = Path(__file__).resolve().parent
INPUT = ROOT / "input"
OUT = ROOT / "output"
REF_PATH = INPUT / "reference.jpg"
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


def soft_lab_match(src_bgr: np.ndarray, ref_bgr: np.ndarray, mix: float = 0.62) -> np.ndarray:
    src_lab = cv2.cvtColor(src_bgr, cv2.COLOR_BGR2LAB)
    ref_lab = cv2.cvtColor(ref_bgr, cv2.COLOR_BGR2LAB)
    matched = np.empty_like(src_lab)
    for c in range(3):
        matched[..., c] = match_histogram_channel(src_lab[..., c], ref_lab[..., c])
    blended = cv2.addWeighted(matched, mix, src_lab, 1.0 - mix, 0)
    return cv2.cvtColor(blended, cv2.COLOR_LAB2BGR)


def guided_sharpen(bgr: np.ndarray) -> np.ndarray:
    denoise = cv2.bilateralFilter(bgr, d=5, sigmaColor=28, sigmaSpace=5)
    blur = cv2.GaussianBlur(denoise, (0, 0), 1.6)
    sharp = cv2.addWeighted(denoise, 1.48, blur, -0.48, 0)
    gray = cv2.cvtColor(sharp, cv2.COLOR_BGR2GRAY).astype(np.float32)
    hp = gray - cv2.GaussianBlur(gray, (0, 0), 3.0)
    out = sharp.astype(np.float32)
    out += 0.18 * hp[..., None]
    return np.clip(out, 0, 255).astype(np.uint8)


def night_curve(bgr: np.ndarray) -> np.ndarray:
    lab = cv2.cvtColor(bgr, cv2.COLOR_BGR2LAB).astype(np.float32)
    l = lab[..., 0] / 255.0
    y = np.power(np.clip(l, 0, 1), 1.18)
    y = 1.10 * y - 0.04
    y = np.clip(y, 0, 1)
    hi = np.clip((y - 0.78) / 0.22, 0, 1)
    y = y * (1 - 0.22 * hi) + (0.78 + 0.22 * np.sqrt(np.clip((y - 0.78) / 0.22, 0, 1))) * hi
    lab[..., 0] = np.clip(y * 255.0, 0, 255)
    return cv2.cvtColor(lab.astype(np.uint8), cv2.COLOR_LAB2BGR)


def spilled_blood_grade(bgr: np.ndarray) -> np.ndarray:
    """Reference palette: deep navy sky, punchy warm lamps, cool ground."""
    img = bgr.astype(np.float32) / 255.0
    b, g, r = cv2.split(img)
    lum = 0.114 * b + 0.587 * g + 0.299 * r

    warm = np.clip((r - b) * 2.6 + (r - g) * 1.2, 0, 1)
    cool = np.clip((b - r) * 2.4 + (g - r) * 0.25, 0, 1)

    # Warm amber/orange lift on lights and brick-like zones
    r = np.clip(r + 0.16 * warm * np.clip(lum + 0.12, 0, 1), 0, 1)
    g = np.clip(g + 0.055 * warm * np.clip(lum + 0.08, 0, 1), 0, 1)
    b = np.clip(b - 0.10 * warm * lum, 0, 1)

    # Cool cyan/navy in shadows and cool lights (domes, LEDs)
    b = np.clip(b + 0.14 * cool, 0, 1)
    g = np.clip(g + 0.05 * cool, 0, 1)
    r = np.clip(r - 0.06 * cool, 0, 1)

    # Deep navy shadows like the reference sky/gates
    shadow = np.clip(1.0 - lum * 1.75, 0, 1)
    b = np.clip(b + 0.055 * shadow, 0, 1)
    g = np.clip(g + 0.01 * shadow, 0, 1)
    r = np.clip(r - 0.035 * shadow, 0, 1)

    # Punchier saturation on mid/high tones
    mean = (r + g + b) / 3.0
    sat = 1.0 + 0.28 * np.clip(lum * 1.4, 0, 1)
    r = np.clip(mean + (r - mean) * sat, 0, 1)
    g = np.clip(mean + (g - mean) * sat, 0, 1)
    b = np.clip(mean + (b - mean) * sat, 0, 1)

    return (cv2.merge([b, g, r]) * 255.0).astype(np.uint8)


def enhance_lights(bgr: np.ndarray) -> np.ndarray:
    hsv = cv2.cvtColor(bgr, cv2.COLOR_BGR2HSV).astype(np.float32)
    h, s, v = cv2.split(hsv)
    bright = np.clip((v - 100.0) / 100.0, 0, 1)

    bloom = cv2.GaussianBlur((v * bright).astype(np.uint8), (0, 0), 8).astype(np.float32)
    v = np.clip(v + 0.26 * bloom, 0, 255)
    s = np.clip(s + 28.0 * bright, 0, 255)
    return cv2.cvtColor(cv2.merge([h, s, v]).astype(np.uint8), cv2.COLOR_HSV2BGR)


def deepen_dark_areas(bgr: np.ndarray) -> np.ndarray:
    lab = cv2.cvtColor(bgr, cv2.COLOR_BGR2LAB).astype(np.float32)
    l = lab[..., 0]
    dark = np.clip((90.0 - l) / 90.0, 0, 1)
    l = l - 22.0 * dark + 5.0 * (1.0 - dark) * np.clip((l - 155) / 85.0, 0, 1)
    lab[..., 0] = np.clip(l, 0, 255)
    return cv2.cvtColor(lab.astype(np.uint8), cv2.COLOR_LAB2BGR)


def vignette(bgr: np.ndarray, strength: float = 0.38) -> np.ndarray:
    h, w = bgr.shape[:2]
    y, x = np.ogrid[:h, :w]
    cy, cx = h / 2.0, w / 2.0
    dist = np.sqrt(((x - cx) / (cx * 1.02)) ** 2 + ((y - cy) / (cy * 1.02)) ** 2)
    mask = 1.0 - strength * np.clip(dist ** 1.55, 0, 1)
    return np.clip(bgr.astype(np.float32) * mask[..., None], 0, 255).astype(np.uint8)


def film_grain(bgr: np.ndarray, amount: float = 2.4, seed: int = 11) -> np.ndarray:
    noise = np.random.default_rng(seed).normal(0, amount, bgr.shape[:2]).astype(np.float32)
    out = bgr.astype(np.float32)
    out += noise[..., None]
    return np.clip(out, 0, 255).astype(np.uint8)


def match_brightness(final: np.ndarray, ref: np.ndarray) -> np.ndarray:
    fl = cv2.cvtColor(final, cv2.COLOR_BGR2LAB).astype(np.float32)
    rl = cv2.cvtColor(ref, cv2.COLOR_BGR2LAB).astype(np.float32)
    scale = (0.55 * float(rl[..., 0].mean()) / max(float(fl[..., 0].mean()), 1.0)) + 0.45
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
        cv2.putText(combo, text, (x, 48), cv2.FONT_HERSHEY_SIMPLEX, 1.0, (255, 255, 255), 2, cv2.LINE_AA)
    return combo


def process_one(src: np.ndarray, ref: np.ndarray, seed: int) -> np.ndarray:
    exposed = cv2.convertScaleAbs(src, alpha=0.88, beta=-10)
    matched = soft_lab_match(exposed, ref, mix=0.58)
    sharp = guided_sharpen(matched)
    toned = night_curve(sharp)
    graded = spilled_blood_grade(toned)
    lights = enhance_lights(graded)
    deep = deepen_dark_areas(lights)
    vign = vignette(deep, strength=0.36)
    grainy = film_grain(vign, amount=2.2, seed=seed)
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
    # Focus match on the lit architecture, avoid heavy black borders skewing hist
    rh, rw = ref.shape[:2]
    ref_core = ref[int(rh * 0.08) : int(rh * 0.92), int(rw * 0.12) : int(rw * 0.88)]

    sources = sorted(INPUT.glob("source_*.jpg"))
    if not sources:
        raise SystemExit("no source_*.jpg in input/")

    contact_rows = []
    for i, path in enumerate(sources, start=1):
        print(f"[{i}/{len(sources)}] {path.name}")
        src = load_bgr(path)
        final = process_one(src, ref_core, seed=20 + i)
        web = resize_max(final, 2400)
        cmp = make_side_by_side(src, final, "Before", "After (Spilled Blood grade)")

        stem = f"spb_night_{i:02d}"
        save_bgr(OUT / f"{stem}_full.jpg", final, quality=93)
        save_bgr(OUT / f"{stem}_web.jpg", web, quality=90)
        save_bgr(OUT / f"{stem}_compare.jpg", cmp, quality=86)
        save_bgr(ARTIFACTS / f"{stem}.jpg", web, quality=90)
        save_bgr(DESKTOP / f"{stem}.jpg", web, quality=90)

        thumb = resize_max(final, 900)
        contact_rows.append(thumb)

    # Contact sheet 3x4 for quick review
    cell_h = 720
    cells = []
    for img in contact_rows:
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
    save_bgr(OUT / "contact_sheet.jpg", sheet, quality=88)
    save_bgr(ARTIFACTS / "spb_night_contact_sheet.jpg", sheet, quality=88)
    save_bgr(DESKTOP / "spb_night_contact_sheet.jpg", sheet, quality=88)
    print("done:", len(sources), "photos")


if __name__ == "__main__":
    main()
