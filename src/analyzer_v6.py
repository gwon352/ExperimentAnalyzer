import cv2
import json
import numpy as np
import pandas as pd
import matplotlib.pyplot as plt

from pathlib import Path
from analyzer_v2 import load_image

BASE = Path(__file__).resolve().parent.parent

INPUT = BASE / "images/processed/dataset02/v5"
OUTPUT = BASE / "images/processed/dataset02/v6"
CONFIG = BASE / "config/roi.json"

OUTPUT.mkdir(parents=True, exist_ok=True)

TESTS = {
    "B_no_change": 221,
    "C_object": 217,
    "D_lighting": 213,
    "E_combined": 215,
    "C_object_repeat": 219
}


def select_roi(ref):

    h, w = ref.shape[:2]

    fig, ax = plt.subplots(figsize=(10, 9))

    ax.imshow(cv2.cvtColor(ref, cv2.COLOR_BGR2RGB))
    ax.set_title("Click top-left and bottom-right of ROI")

    points = plt.ginput(2, timeout=0)
    plt.close(fig)

    if len(points) != 2:
        raise ValueError("ROI selection cancelled")

    xs = sorted([int(p[0]) for p in points])
    ys = sorted([int(p[1]) for p in points])

    x1, x2 = np.clip(xs, 0, w)
    y1, y2 = np.clip(ys, 0, h)

    if x2 - x1 < 10 or y2 - y1 < 10:
        raise ValueError("ROI is too small")

    roi = {
        "x": int(x1),
        "y": int(y1),
        "width": int(x2 - x1),
        "height": int(y2 - y1),
        "image_width": w,
        "image_height": h
    }

    with open(CONFIG, "w") as f:
        json.dump(roi, f, indent=4)

    print(f"ROI saved: {roi}")

    return roi


def rate(mask):
    return cv2.countNonZero(mask) / mask.size * 100


def analyze(name, mid, roi):

    cur = load_image(mid)

    folder = INPUT / name

    v4_mask = cv2.imread(
        str(folder / "02_v4_mask.png"), 0
    )

    v5_mask = cv2.imread(
        str(folder / "06_v5_mask.png"), 0
    )

    if v4_mask is None or v5_mask is None:
        raise ValueError(f"Missing masks: {name}")

    expected = (
        roi["image_height"],
        roi["image_width"]
    )

    if (v4_mask.shape != expected
        or v5_mask.shape != expected
        or cur.shape[:2] != expected):
        raise ValueError(f"Image size mismatch: {name}")

    x = roi["x"]
    y = roi["y"]
    w = roi["width"]
    h = roi["height"]

    # ROI mask
    roi_mask = np.zeros_like(v5_mask)
    roi_mask[y:y+h, x:x+w] = 255

    # Keep detections inside ROI
    final_mask = cv2.bitwise_and(
        v5_mask, roi_mask
    )

    # Quantitative analysis
    full_rate = rate(v5_mask)

    v4_roi_rate = rate(
        v4_mask[y:y+h, x:x+w]
    )

    v5_roi_rate = rate(
        v5_mask[y:y+h, x:x+w]
    )

    outside_pixels = np.count_nonzero(
        (v5_mask > 0) & (roi_mask == 0)
    )

    # Visualization
    overlay = cur.copy()
    overlay[final_mask > 0] = [0, 0, 255]

    overlay = cv2.addWeighted(
        cur, 0.6, overlay, 0.4, 0
    )

    cv2.rectangle(
        overlay,
        (x, y),
        (x+w-1, y+h-1),
        (0, 255, 0),
        5
    )

    out = OUTPUT / name
    out.mkdir(parents=True, exist_ok=True)

    cv2.imwrite(
        str(out / "01_roi_mask.png"), roi_mask
    )

    cv2.imwrite(
        str(out / "02_change_mask.png"), final_mask
    )

    cv2.imwrite(
        str(out / "03_overlay.jpg"), overlay
    )

    cv2.imwrite(
        str(out / "04_roi_crop.jpg"),
        overlay[y:y+h, x:x+w]
    )

    return {
        "experiment": name,
        "v5_full_rate": full_rate,
        "v4_roi_rate": v4_roi_rate,
        "v5_roi_rate": v5_roi_rate,
        "roi_changed_pixels":
            cv2.countNonZero(final_mask),
        "excluded_changed_pixels":
            int(outside_pixels)
    }


def main():

    ref = load_image(211)
    roi = select_roi(ref)

    rows = []

    for name, mid in TESTS.items():
        rows.append(analyze(name, mid, roi))

    df = pd.DataFrame(rows)

    df.to_csv(
        BASE / "results/dataset02_v6_comparison.csv",
        index=False
    )

    print("\n===== ROI Analysis Results =====")
    print(df.to_string(index=False))


if __name__ == "__main__":
    main()
