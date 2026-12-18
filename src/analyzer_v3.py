import cv2
import numpy as np
import csv
from pathlib import Path

from analyzer_v2 import load_image, TESTS, rate, THRESHOLD

BASE = Path(__file__).resolve().parent.parent
OUT = BASE / "images/processed/v3"
OUT.mkdir(parents=True, exist_ok=True)


def histogram_matching(source, reference):

    # Histogram
    src_hist = np.bincount(
        source.ravel(), minlength=256
    )

    ref_hist = np.bincount(
        reference.ravel(), minlength=256
    )

    # Cumulative distribution function
    src_cdf = np.cumsum(src_hist) / source.size
    ref_cdf = np.cumsum(ref_hist) / reference.size

    # Intensity mapping table
    lut = np.searchsorted(
        ref_cdf, src_cdf, side="left"
    )

    lut = np.clip(lut, 0, 255).astype(np.uint8)

    return cv2.LUT(source, lut)


def create_mask(ref, cur):

    diff = cv2.absdiff(ref, cur)

    _, mask = cv2.threshold(
        diff, THRESHOLD, 255, cv2.THRESH_BINARY
    )

    kernel_open = cv2.getStructuringElement(
        cv2.MORPH_ELLIPSE, (5, 5)
    )

    kernel_close = cv2.getStructuringElement(
        cv2.MORPH_ELLIPSE, (7, 7)
    )

    mask = cv2.morphologyEx(
        mask, cv2.MORPH_OPEN, kernel_open
    )

    mask = cv2.morphologyEx(
        mask, cv2.MORPH_CLOSE, kernel_close
    )

    return diff, mask


def analyze(ref, cur, name):

    if ref.shape != cur.shape:
        raise ValueError("Image sizes do not match")

    # 1. Grayscale conversion
    ref_gray = cv2.cvtColor(ref, cv2.COLOR_BGR2GRAY)
    cur_gray = cv2.cvtColor(cur, cv2.COLOR_BGR2GRAY)

    # 2. V1 mask
    raw_diff = cv2.absdiff(ref_gray, cur_gray)

    _, v1_mask = cv2.threshold(
        raw_diff, THRESHOLD, 255, cv2.THRESH_BINARY
    )

    # 3. Gaussian filtering
    ref_blur = cv2.GaussianBlur(ref_gray, (5, 5), 0)
    cur_blur = cv2.GaussianBlur(cur_gray, (5, 5), 0)

    # 4. V2 result
    v2_diff, v2_mask = create_mask(
        ref_blur, cur_blur
    )

    # 5. Histogram matching
    corrected = histogram_matching(
        cur_blur, ref_blur
    )

    # 6. V3 difference and morphology
    v3_diff, v3_mask = create_mask(
        ref_blur, corrected
    )

    # 7. Overlay
    overlay = cur.copy()
    overlay[v3_mask > 0] = [0, 0, 255]

    overlay = cv2.addWeighted(
        cur, 0.6, overlay, 0.4, 0
    )

    # 8. Save intermediate results
    folder = OUT / name
    folder.mkdir(parents=True, exist_ok=True)

    outputs = {
        "01_reference.png": ref_blur,
        "02_current.png": cur_blur,
        "03_corrected.png": corrected,
        "04_v2_mask.png": v2_mask,
        "05_v3_difference.png": v3_diff,
        "06_v3_mask.png": v3_mask,
        "07_overlay.jpg": overlay
    }

    for filename, image in outputs.items():
        cv2.imwrite(str(folder / filename), image)

    # 9. Quantitative comparison
    v1 = rate(v1_mask)
    v2 = rate(v2_mask)
    v3 = rate(v3_mask)

    print(f"\n[{name}]")
    print(f"V1 : {v1:.5f}%")
    print(f"V2 : {v2:.5f}%")
    print(f"V3 : {v3:.5f}%")
    print(f"V2 mean difference: {np.mean(v2_diff):.2f}")
    print(f"V3 mean difference: {np.mean(v3_diff):.2f}")

    return [
        name, v1, v2, v3,
        np.mean(v2_diff),
        np.mean(v3_diff)
    ]


def main():

    ref = load_image(192)
    rows = []

    for name, message_id in TESTS.items():

        cur = load_image(message_id)
        rows.append(analyze(ref, cur, name))

    csv_path = BASE / "results/v3_comparison.csv"

    with open(csv_path, "w", newline="") as f:
        writer = csv.writer(f)

        writer.writerow([
            "experiment",
            "v1_rate",
            "v2_rate",
            "v3_rate",
            "v2_mean_diff",
            "v3_mean_diff"
        ])

        writer.writerows(rows)

    print(f"\nResults saved: {csv_path}")


if __name__ == "__main__":
    main()
