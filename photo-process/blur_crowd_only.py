#!/usr/bin/env python3
"""Blur people only — keep original colors/exposure. Default: source_03 (Kazan)."""

from __future__ import annotations

from pathlib import Path

import cv2
import numpy as np

from process_christmas import (
    ARTIFACTS,
    DESKTOP,
    INPUT,
    OUT,
    cinema_crop_239,
    get_yolo,
    load_bgr,
    make_side_by_side,
    resize_max,
    save_bgr,
)


def detect_people_boxes(bgr: np.ndarray, conf: float = 0.08) -> list[list[int]]:
    rgb = cv2.cvtColor(bgr, cv2.COLOR_BGR2RGB)
    res = get_yolo().predict(rgb, classes=[0], conf=conf, imgsz=1280, verbose=False)[0]
    raw: list[list[float]] = []
    if res.boxes is None:
        return []
    h, w = bgr.shape[:2]
    for b in res.boxes:
        x1, y1, x2, y2 = (int(v) for v in b.xyxy.cpu().numpy().ravel()[:4])
        x1, y1 = max(0, x1), max(0, y1)
        x2, y2 = min(w - 1, x2), min(h - 1, y2)
        if (x2 - x1) < w * 0.012 or (y2 - y1) < h * 0.02:
            continue
        raw.append([x1, y1, x2, y2, float(b.conf)])
    if not raw:
        return []
    rects = [[int(x1), int(y1), int(x2 - x1), int(y2 - y1)] for x1, y1, x2, y2, _ in raw]
    scores = [float(s) for *_, s in raw]
    idx = cv2.dnn.NMSBoxes(rects, scores, score_threshold=conf, nms_threshold=0.55)
    idx = np.array(idx).reshape(-1).tolist()
    # Keep overlapping mid-conf boxes if they still add coverage (crowd)
    boxes = [[int(raw[i][0]), int(raw[i][1]), int(raw[i][2]), int(raw[i][3])] for i in idx]
    return boxes


def h_blur(img: np.ndarray, ksize: int) -> np.ndarray:
    ksize = max(3, ksize | 1)
    ker = np.zeros((1, ksize), np.float32)
    ker[:] = 1.0 / ksize
    return cv2.filter2D(img, -1, ker)


def blur_crowd_only(bgr: np.ndarray) -> np.ndarray:
    h, w = bgr.shape[:2]
    boxes = detect_people_boxes(bgr)
    if not boxes:
        return bgr

    mask = np.zeros((h, w), dtype=np.float32)
    for x1, y1, x2, y2 in boxes:
        pad_x = int((x2 - x1) * 0.35)
        pad_y = int((y2 - y1) * 0.10)
        xa, ya = max(0, x1 - pad_x), max(0, y1 - pad_y)
        xb, yb = min(w, x2 + pad_x), min(h, y2 + pad_y)
        cx, cy = (xa + xb) // 2, (ya + yb) // 2
        axes = (max(1, (xb - xa) // 2), max(1, (yb - ya) // 2))
        cv2.ellipse(mask, (cx, cy), axes, 0, 0, 360, 1.0, -1)

    k = max(61, int(min(h, w) * 0.06)) | 1
    mask = cv2.GaussianBlur(mask, (k, k), 0)
    mask = np.clip(mask * 1.35, 0, 1)

    base = cv2.GaussianBlur(bgr, (0, 0), 6)
    streak = h_blur(base, int(w * 0.09) | 1)
    streak = h_blur(streak, int(w * 0.05) | 1)
    streak = cv2.GaussianBlur(streak, (0, 0), 4)

    m = mask[..., None]
    out = bgr.astype(np.float32) * (1.0 - m) + streak.astype(np.float32) * m
    return np.clip(out, 0, 255).astype(np.uint8)


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    ARTIFACTS.mkdir(parents=True, exist_ok=True)
    DESKTOP.mkdir(parents=True, exist_ok=True)

    src_path = INPUT / "source_03.jpg"
    src = load_bgr(src_path)
    boxes = detect_people_boxes(src)
    print(f"{src_path.name}: {len(boxes)} people", boxes)

    final = blur_crowd_only(src)
    web = resize_max(final, 2400)
    cinema = resize_max(cinema_crop_239(final), 2400)
    cmp = make_side_by_side(src, final, "Before", "After (crowd blur)")

    stem = "crowd_blur_03"
    for folder in (OUT, ARTIFACTS, DESKTOP):
        save_bgr(folder / f"{stem}_full.jpg", final, 93)
        save_bgr(folder / f"{stem}_web.jpg", web, 90)
        save_bgr(folder / f"{stem}_cinema.jpg", cinema, 90)
        save_bgr(folder / f"{stem}_compare.jpg", cmp, 86)

    print("done", stem)


if __name__ == "__main__":
    main()
