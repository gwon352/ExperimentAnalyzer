import cv2
import numpy as np
import csv
from pathlib import Path

BASE = Path(__file__).resolve().parent.parent
RAW = BASE / "images/raw"
OUT = BASE / "images/processed/v2"
OUT.mkdir(parents=True, exist_ok=True)

THRESHOLD = 30

TESTS = {
    "B_no_change": 194,
    "C_object": 197,
    "D_lighting": 199,
    "E_combined": 209
}


def load_image(message_id):
    paths = list(RAW.glob(f"*_{message_id}.jpg"))

    if len(paths) != 1:
        raise ValueError(f"Image {message_id} not found")

    img = cv2.imread(str(paths[0]))

    if img is None:
        raise ValueError("Image loading failed")

    return img


def rate(mask):
    return cv2.countNonZero(mask) / mask.size * 100


def analyze(ref, cur, name):

    if ref.shape != cur.shape:
        raise ValueError("Image sizes do not match")

    # 1. Grayscale
    ref_gray = cv2.cvtColor(ref, cv2.COLOR_BGR2GRAY)
    cur_gray = cv2.cvtColor(cur, cv2.COLOR_BGR2GRAY)

    # 2. V1 baseline
    raw_diff = cv2.absdiff(ref_gray, cur_gray)

    _, raw_mask = cv2.threshold(
        raw_diff, THRESHOLD, 255, cv2.THRESH_BINARY
    )

    # 3. Gaussian filtering
    ref_blur = cv2.GaussianBlur(ref_gray, (5, 5), 0)
    cur_blur = cv2.GaussianBlur(cur_gray, (5, 5), 0)

    # 4. Difference
    diff = cv2.absdiff(ref_blur, cur_blur)

    # 5. Thresholding
    _, mask = cv2.threshold(
        diff, THRESHOLD, 255, cv2.THRESH_BINARY
    )

    filtered_rate = rate(mask)

    # 6. Morphology opening
    kernel_open = cv2.getStructuringElement(
        cv2.MORPH_ELLIPSE, (5, 5)
    )

    opened = cv2.morphologyEx(
        mask, cv2.MORPH_OPEN, kernel_open
    )

    # 7. Morphology closing
    kernel_close = cv2.getStructuringElement(
        cv2.MORPH_ELLIPSE, (7, 7)
    )

    closed = cv2.morphologyEx(
        opened, cv2.MORPH_CLOSE, kernel_close
    )

    # 8. Visualization
    overlay = cur.copy()
    overlay[closed > 0] = [0, 0, 255]

    overlay = cv2.addWeighted(
        cur, 0.6, overlay, 0.4, 0
    )

    # 9. Save every processing stage
    folder = OUT / name
    folder.mkdir(parents=True, exist_ok=True)

    cv2.imwrite(str(folder / "01_v1_mask.png"), raw_mask)
    cv2.imwrite(str(folder / "02_difference.png"), diff)
    cv2.imwrite(str(folder / "03_gaussian_mask.png"), mask)
    cv2.imwrite(str(folder / "04_opening.png"), opened)
    cv2.imwrite(str(folder / "05_closing.png"), closed)
    cv2.imwrite(str(folder / "06_overlay.jpg"), overlay)

    # 10. Quantitative results
    print(f"\n[{name}]")
    print(f"V1           : {rate(raw_mask):.5f}%")
    print(f"Gaussian     : {filtered_rate:.5f}%")
    print(f"Opening      : {rate(opened):.5f}%")
    print(f"Closing (V2) : {rate(closed):.5f}%")

    return [
        name,
        rate(raw_mask),
        filtered_rate,
        rate(opened),
        rate(closed)
    ]


def main():

    ref = load_image(192)
    rows = []

    for name, message_id in TESTS.items():
        cur = load_image(message_id)
        rows.append(analyze(ref, cur, name))

    csv_path = BASE / "results/v2_comparison.csv"

    with open(csv_path, "w", newline="") as f:
        writer = csv.writer(f)
        writer.writerow([
            "experiment",
            "v1_rate",
            "gaussian_rate",
            "opening_rate",
            "v2_rate"
        ])
        writer.writerows(rows)

    print(f"\nResults saved: {csv_path}")


if __name__ == "__main__":
    main()
