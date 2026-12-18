import cv2
import json
import numpy as np
import pandas as pd

from pathlib import Path
from analyzer_v2 import load_image
from analyzer_v3 import histogram_matching, create_mask
from analyzer_v4 import local_correction
from analyzer_v5 import color_difference

BASE = Path(__file__).resolve().parent.parent
OUT = BASE / "images/processed/dataset02/v7"
OUT.mkdir(parents=True, exist_ok=True)

TESTS = {
    "B_no_change": 221,
    "C_object": 217,
    "D_lighting": 213,
    "E_combined": 215,
    "C_object_repeat": 219
}

import os

session_id = os.environ.get("EXPERIMENT_REFERENCE_ID")

roi_file = (
    f"roi_{session_id}.json"
    if session_id else "roi.json"
)

with open(BASE / "config" / roi_file) as f:
    ROI = json.load(f)

X = ROI["x"]
Y = ROI["y"]
W = ROI["width"]
H = ROI["height"]


def align_image(ref, cur):

    if ref.shape != cur.shape:
        raise ValueError("Image size mismatch")

    h, w = ref.shape[:2]

    # Exclude ROI from feature detection
    background = np.full((h, w), 255, np.uint8)
    background[
        max(0, Y-40):min(h, Y+H+40),
        max(0, X-40):min(w, X+W+40)
    ] = 0

    ref_gray = cv2.cvtColor(ref, cv2.COLOR_BGR2GRAY)
    cur_gray = cv2.cvtColor(cur, cv2.COLOR_BGR2GRAY)

    # Feature extraction
    orb = cv2.ORB_create(nfeatures=4000)

    kp1, des1 = orb.detectAndCompute(
        ref_gray, background
    )

    kp2, des2 = orb.detectAndCompute(
        cur_gray, background
    )

    if des1 is None or des2 is None:
        raise ValueError("Insufficient features")

    # Feature matching
    matcher = cv2.BFMatcher(cv2.NORM_HAMMING)

    matches = matcher.knnMatch(des2, des1, k=2)

    good = []

    for pair in matches:
        if len(pair) == 2:
            m, n = pair
            if m.distance < 0.75 * n.distance:
                good.append(m)

    if len(good) < 15:
        raise ValueError("Insufficient matches")

    src = np.float32([
        kp2[m.queryIdx].pt for m in good
    ])

    dst = np.float32([
        kp1[m.trainIdx].pt for m in good
    ])

    # Estimate affine transformation
    matrix, inliers = cv2.estimateAffinePartial2D(
        src, dst,
        method=cv2.RANSAC,
        ransacReprojThreshold=3.0
    )

    if matrix is None or inliers is None:
        raise ValueError("Alignment failed")

    count = int(inliers.sum())
    confidence = count / len(good)

    scale = np.hypot(matrix[0, 0], matrix[1, 0])

    angle = np.degrees(np.arctan2(
        matrix[1, 0], matrix[0, 0]
    ))

    tx = matrix[0, 2]
    ty = matrix[1, 2]

    # Reject unreliable transformations
    if (
        count < 12
        or confidence < 0.5
        or not 0.97 <= scale <= 1.03
        or abs(angle) > 2
        or abs(tx) > 60
        or abs(ty) > 60
    ):
        raise ValueError(
            f"Unreliable alignment: "
            f"inliers={count}, "
            f"ratio={confidence:.3f}, "
            f"scale={scale:.5f}, "
            f"angle={angle:.3f}, "
            f"tx={tx:.2f}, ty={ty:.2f}"
        )

    aligned = cv2.warpAffine(
        cur, matrix, (w, h),
        flags=cv2.INTER_LINEAR
    )

    valid = cv2.warpAffine(
        np.full((h, w), 255, np.uint8),
        matrix, (w, h),
        flags=cv2.INTER_LINEAR
    )

    # Do not analyze uncovered image borders
    valid = valid == 255

    if not valid[Y:Y+H, X:X+W].all():
        raise ValueError("ROI contains invalid borders")

    aligned[~valid] = ref[~valid]

    print(f"Matches: {len(good)}")
    print(f"Inliers: {count}")
    print(f"Inlier ratio: {confidence:.3f}")
    print(f"Translation: ({tx:.2f}, {ty:.2f}) px")
    print(f"Rotation: {angle:.3f} deg")
    print(f"Scale: {scale:.5f}")

    return aligned, matrix


def detect_change(ref, cur):

    ref_gray = cv2.cvtColor(ref, cv2.COLOR_BGR2GRAY)
    cur_gray = cv2.cvtColor(cur, cv2.COLOR_BGR2GRAY)

    ref_blur = cv2.GaussianBlur(ref_gray, (5, 5), 0)
    cur_blur = cv2.GaussianBlur(cur_gray, (5, 5), 0)

    corrected = histogram_matching(cur_blur, ref_blur)

    corrected, _ = local_correction(
        ref_blur, corrected
    )

    _, brightness_mask = create_mask(
        ref_blur, corrected
    )

    _, color_mask = color_difference(ref, cur)

    mask = cv2.bitwise_or(
        brightness_mask, color_mask
    )

    roi_mask = np.zeros_like(mask)

    roi_mask[Y:Y+H, X:X+W] = mask[
        Y:Y+H, X:X+W
    ]

    return roi_mask


def roi_rate(mask):

    return cv2.countNonZero(mask) / (W * H) * 100


def make_overlay(img, mask):

    overlay = img.copy()
    overlay[mask > 0] = [0, 0, 255]

    result = cv2.addWeighted(
        img, 0.6, overlay, 0.4, 0
    )

    cv2.rectangle(
        result,
        (X, Y),
        (X+W-1, Y+H-1),
        (0, 255, 0),
        5
    )

    return result


def analyze(ref, cur, name):

    print(f"\n[{name}]")

    before = detect_change(ref, cur)
    before_rate = roi_rate(before)

    folder = OUT / name
    folder.mkdir(parents=True, exist_ok=True)

    cv2.imwrite(
        str(folder / "01_before.jpg"),
        make_overlay(cur, before)
    )

    try:
        aligned, matrix = align_image(ref, cur)
    except ValueError as e:
        print(f"Alignment rejected: {e}")

        return {
            "experiment": name,
            "v6_rate": before_rate,
            "v7_rate": np.nan,
            "status": str(e)
        }

    after = detect_change(ref, aligned)
    after_rate = roi_rate(after)

    cv2.imwrite(
        str(folder / "02_aligned.jpg"), aligned
    )

    cv2.imwrite(
        str(folder / "03_mask.png"), after
    )

    cv2.imwrite(
        str(folder / "04_after.jpg"),
        make_overlay(aligned, after)
    )

    print(f"V6 ROI rate: {before_rate:.5f}%")
    print(f"V7 ROI rate: {after_rate:.5f}%")

    return {
        "experiment": name,
        "v6_rate": before_rate,
        "v7_rate": after_rate,
        "status": "OK"
    }


def main():

    ref = load_image(211)

    if ref.shape[:2] != (
        ROI["image_height"], ROI["image_width"]
    ):
        raise ValueError("ROI size mismatch")

    rows = []

    for name, mid in TESTS.items():
        rows.append(
            analyze(ref, load_image(mid), name)
        )

    # Synthetic camera movement test
    h, w = ref.shape[:2]

    shift = np.float32([
        [1, 0, 12],
        [0, 1, -8]
    ])

    moved = cv2.warpAffine(
        ref, shift, (w, h),
        borderMode=cv2.BORDER_REFLECT_101
    )

    rows.append(
        analyze(ref, moved, "F_synthetic_shift")
    )

    df = pd.DataFrame(rows)

    df.to_csv(
        BASE / "results/dataset02_v7_comparison.csv",
        index=False
    )

    print("\n===== V6 vs V7 =====")
    print(df.to_string(index=False))


if __name__ == "__main__":
    main()
