import cv2
import numpy as np
from pathlib import Path

BASE = Path(__file__).resolve().parent.parent
RAW_DIR = BASE / "images/raw"
OUTPUT_DIR = BASE / "images/processed"

OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

THRESHOLD = 30


def compare_images(ref_path, cur_path, name):

    ref = cv2.imread(str(ref_path))
    cur = cv2.imread(str(cur_path))

    if ref is None or cur is None:
        raise ValueError("Image loading failed.")

    # Orientation normalization
    if ref.shape[0] > ref.shape[1]:
        ref = cv2.rotate(ref, cv2.ROTATE_90_CLOCKWISE)

    if cur.shape[0] > cur.shape[1]:
        cur = cv2.rotate(cur, cv2.ROTATE_90_CLOCKWISE)

# Resolution normalization
    h, w = ref.shape[:2]
    ch, cw = cur.shape[:2]

    if not np.isclose(w / h, cw / ch, rtol=0.01):
        raise ValueError("Image aspect ratios do not match.")

    if ref.shape != cur.shape:
        cur = cv2.resize(
        cur, (w, h),
        interpolation=cv2.INTER_LINEAR
    )
    # 1. Grayscale conversion
    ref_gray = cv2.cvtColor(ref, cv2.COLOR_BGR2GRAY)
    cur_gray = cv2.cvtColor(cur, cv2.COLOR_BGR2GRAY)

    # 2. Absolute difference
    diff = cv2.absdiff(ref_gray, cur_gray)

    # 3. Thresholding
    _, mask = cv2.threshold(
        diff, THRESHOLD, 255, cv2.THRESH_BINARY
    )

    # 4. Quantitative analysis
    changed = cv2.countNonZero(mask)
    total = mask.size
    change_rate = changed / total * 100
    mean_difference = np.mean(diff)

    # 5. Change visualization
    overlay = cur.copy()
    overlay[mask > 0] = [0, 0, 255]

    result = cv2.addWeighted(
        cur, 0.6, overlay, 0.4, 0
    )

    # 6. Save results
    output = OUTPUT_DIR / cur_path.stem / name
    output.mkdir(parents=True, exist_ok=True)

    cv2.imwrite(str(output / "difference.png"), diff)
    cv2.imwrite(str(output / "mask.png"), mask)
    cv2.imwrite(str(output / "overlay.jpg"), result)

    print(f"\n[{name}]")
    print(f"Reference: {ref_path.name}")
    print(f"Current: {cur_path.name}")
    print(f"Changed pixels: {changed}/{total}")
    print(f"Change rate: {change_rate:.2f}%")
    print(f"Mean difference: {mean_difference:.2f}")

    return change_rate


def analyze_latest():

    photos = sorted(
        p for p in RAW_DIR.glob("*.jpg")
        if not p.name.endswith(".part.jpg")
    )

    if not photos:
        print("No photos found.")
        return

    print(f"Collected photos: {len(photos)}")
    print(f"Baseline: {photos[0].name}")

    if len(photos) < 2:
        print("Baseline registered.")
        print("Waiting for second photo.")
        return

    compare_images(
        photos[0], photos[-1], "baseline"
    )

    compare_images(
        photos[-2], photos[-1], "previous"
    )


if __name__ == "__main__":
    analyze_latest()
