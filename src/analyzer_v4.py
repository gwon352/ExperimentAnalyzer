import cv2
import numpy as np
import pandas as pd
from pathlib import Path

from analyzer_v2 import load_image, TESTS, rate
from analyzer_v3 import histogram_matching, create_mask

BASE = Path(__file__).resolve().parent.parent
OUT = BASE / "images/processed/v4"
OUT.mkdir(parents=True, exist_ok=True)

SIGMA = 80.0
DOWNSAMPLE = 8


def local_correction(ref, cur):

    # 1. Log transformation
    ref_log = np.log1p(ref.astype(np.float32))
    cur_log = np.log1p(cur.astype(np.float32))

    # 2. Log intensity difference
    log_ratio = ref_log - cur_log

    h, w = ref.shape

    # 3. Downsampling for efficient filtering
    small = cv2.resize(
        log_ratio,
        (max(1, w // DOWNSAMPLE),
         max(1, h // DOWNSAMPLE)),
        interpolation=cv2.INTER_AREA
    )

    # 4. Low-frequency illumination estimation
    low_freq = cv2.GaussianBlur(
        small,
        (0, 0),
        sigmaX=SIGMA / DOWNSAMPLE
    )

    illumination = cv2.resize(
        low_freq,
        (w, h),
        interpolation=cv2.INTER_LINEAR
    )

    # 5. Limit excessive correction
    illumination = np.clip(
        illumination,
        -np.log(2.0),
        np.log(2.0)
    )

    # 6. Illumination compensation
    corrected_log = cur_log + illumination

    corrected = np.expm1(corrected_log)

    corrected = np.clip(
        corrected, 0, 255
    ).astype(np.uint8)

    return corrected, illumination


def analyze(ref, cur, name):

    if ref.shape != cur.shape:
        raise ValueError("Image sizes do not match")

    ref_gray = cv2.cvtColor(
        ref, cv2.COLOR_BGR2GRAY
    )

    cur_gray = cv2.cvtColor(
        cur, cv2.COLOR_BGR2GRAY
    )

    # Gaussian filtering
    ref_blur = cv2.GaussianBlur(
        ref_gray, (5, 5), 0
    )

    cur_blur = cv2.GaussianBlur(
        cur_gray, (5, 5), 0
    )

    # V3: Global histogram matching
    global_corrected = histogram_matching(
        cur_blur, ref_blur
    )

    v3_diff, v3_mask = create_mask(
        ref_blur, global_corrected
    )

    # V4: Local illumination correction
    local_corrected, illumination = local_correction(
        ref_blur, global_corrected
    )

    v4_diff, v4_mask = create_mask(
        ref_blur, local_corrected
    )

    # Visualization
    overlay = cur.copy()
    overlay[v4_mask > 0] = [0, 0, 255]

    overlay = cv2.addWeighted(
        cur, 0.6, overlay, 0.4, 0
    )

    illumination_map = np.clip(
        (illumination / np.log(2.0) + 1) * 127.5,
        0, 255
    ).astype(np.uint8)

    # Save processing results
    folder = OUT / name
    folder.mkdir(parents=True, exist_ok=True)

    outputs = {
        "01_reference.png": ref_blur,
        "02_current.png": cur_blur,
        "03_global_corrected.png": global_corrected,
        "04_illumination_map.png": illumination_map,
        "05_local_corrected.png": local_corrected,
        "06_v3_mask.png": v3_mask,
        "07_v4_difference.png": v4_diff,
        "08_v4_mask.png": v4_mask,
        "09_overlay.jpg": overlay
    }

    for filename, image in outputs.items():
        cv2.imwrite(str(folder / filename), image)

    v3 = rate(v3_mask)
    v4 = rate(v4_mask)

    print(f"\n[{name}]")
    print(f"V3 : {v3:.5f}%")
    print(f"V4 : {v4:.5f}%")
    print(f"V3 mean difference: {np.mean(v3_diff):.2f}")
    print(f"V4 mean difference: {np.mean(v4_diff):.2f}")

    return {
        "experiment": name,
        "v4_rate": v4,
        "v4_mean_diff": np.mean(v4_diff)
    }


def main():

    ref = load_image(192)
    rows = []

    for name, message_id in TESTS.items():

        cur = load_image(message_id)
        rows.append(analyze(ref, cur, name))

    old = pd.read_csv(
        BASE / "results/v3_comparison.csv"
    )

    new = pd.DataFrame(rows)

    result = old.merge(
        new, on="experiment"
    )

    path = BASE / "results/v4_comparison.csv"

    result.to_csv(path, index=False)

    print("\n===== V1 ~ V4 Comparison =====")

    print(result[[
        "experiment",
        "v1_rate",
        "v2_rate",
        "v3_rate",
        "v4_rate"
    ]].to_string(index=False))

    print(f"\nResults saved: {path}")


if __name__ == "__main__":
    main()
