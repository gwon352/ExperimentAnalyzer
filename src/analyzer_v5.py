import cv2
import numpy as np
import pandas as pd
from pathlib import Path

from analyzer_v2 import load_image, rate
from analyzer_v3 import histogram_matching, create_mask
from analyzer_v4 import local_correction

BASE = Path(__file__).resolve().parent.parent
OUT = BASE / "images/processed/dataset02/v5"
OUT.mkdir(parents=True, exist_ok=True)

REFERENCE_ID = 211
COLOR_THRESHOLD = 12.0


def color_difference(ref, cur):

    # 1. Lab color space conversion
    ref_lab = cv2.cvtColor(ref, cv2.COLOR_BGR2LAB)
    cur_lab = cv2.cvtColor(cur, cv2.COLOR_BGR2LAB)

    # 2. Extract a, b channels
    ref_ab = ref_lab[:, :, 1:].astype(np.float32)
    cur_ab = cur_lab[:, :, 1:].astype(np.float32)

    # 3. Gaussian filtering
    ref_ab = cv2.GaussianBlur(ref_ab, (5, 5), 0)
    cur_ab = cv2.GaussianBlur(cur_ab, (5, 5), 0)

    # 4. Euclidean color distance
    delta = ref_ab - cur_ab
    diff = np.sqrt(np.sum(delta ** 2, axis=2))

    # 5. Thresholding
    mask = (
        (diff > COLOR_THRESHOLD) * 255
    ).astype(np.uint8)

    # 6. Morphology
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

    # V1
    ref_gray = cv2.cvtColor(ref, cv2.COLOR_BGR2GRAY)
    cur_gray = cv2.cvtColor(cur, cv2.COLOR_BGR2GRAY)

    diff = cv2.absdiff(ref_gray, cur_gray)

    _, v1_mask = cv2.threshold(
        diff, 30, 255, cv2.THRESH_BINARY
    )

    # V2
    ref_blur = cv2.GaussianBlur(ref_gray, (5, 5), 0)
    cur_blur = cv2.GaussianBlur(cur_gray, (5, 5), 0)

    _, v2_mask = create_mask(ref_blur, cur_blur)

    # V3
    global_corrected = histogram_matching(
        cur_blur, ref_blur
    )

    _, v3_mask = create_mask(
        ref_blur, global_corrected
    )

    # V4
    local_corrected, _ = local_correction(
        ref_blur, global_corrected
    )

    _, v4_mask = create_mask(
        ref_blur, local_corrected
    )

    # V5 color analysis
    color_diff, color_mask = color_difference(
        ref, cur
    )

    # Combine brightness and color masks
    v5_mask = cv2.bitwise_or(
        v4_mask, color_mask
    )

    # Pixels additionally detected by color
    added_mask = cv2.bitwise_and(
        color_mask, cv2.bitwise_not(v4_mask)
    )

    # Visualization
    overlay = cur.copy()
    overlay[v5_mask > 0] = [0, 0, 255]

    overlay = cv2.addWeighted(
        cur, 0.6, overlay, 0.4, 0
    )

    # Red: brightness change
    # Blue: additional color change
    combined = cur.copy()
    combined[v4_mask > 0] = [0, 0, 255]
    combined[added_mask > 0] = [255, 0, 0]

    combined = cv2.addWeighted(
        cur, 0.6, combined, 0.4, 0
    )

    folder = OUT / name
    folder.mkdir(parents=True, exist_ok=True)

    outputs = {
        "01_original.jpg": cur,
        "02_v4_mask.png": v4_mask,
        "03_color_difference.png":
            np.clip(color_diff, 0, 255).astype(np.uint8),
        "04_color_mask.png": color_mask,
        "05_added_color_mask.png": added_mask,
        "06_v5_mask.png": v5_mask,
        "07_overlay.jpg": overlay,
        "08_combined_overlay.jpg": combined
    }

    for filename, image in outputs.items():
        cv2.imwrite(str(folder / filename), image)

    result = {
        "experiment": name,
        "v1_rate": rate(v1_mask),
        "v2_rate": rate(v2_mask),
        "v3_rate": rate(v3_mask),
        "v4_rate": rate(v4_mask),
        "color_rate": rate(color_mask),
        "added_color_rate": rate(added_mask),
        "v5_rate": rate(v5_mask)
    }

    print(f"\n[{name}]")

    for key, value in result.items():
        if key != "experiment":
            print(f"{key:20s}: {value:.5f}%")

    return result


def main():

    b_id = int(input("Enter new B photo ID: "))

    if b_id in (211, 213, 215, 217, 219):
        raise ValueError("Use the newly captured B photo")

    tests = {
        "B_no_change": b_id,
        "C_object": 217,
        "D_lighting": 213,
        "E_combined": 215,
        "C_object_repeat": 219
    }

    ref = load_image(REFERENCE_ID)
    rows = []

    for name, mid in tests.items():
        cur = load_image(mid)
        rows.append(analyze(ref, cur, name))

    df = pd.DataFrame(rows)

    path = BASE / "results/dataset02_v5_comparison.csv"

    df.to_csv(path, index=False)

    print("\n===== V1 ~ V5 Comparison =====")

    print(df[[
        "experiment",
        "v1_rate",
        "v2_rate",
        "v3_rate",
        "v4_rate",
        "v5_rate"
    ]].to_string(index=False))

    print(f"\nSaved: {path}")


if __name__ == "__main__":
    main()
