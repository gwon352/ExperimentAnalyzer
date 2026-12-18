import cv2
import numpy as np
import pandas as pd
import matplotlib

matplotlib.use("Agg")

import matplotlib.pyplot as plt
import matplotlib.dates as mdates

from pathlib import Path
from datetime import datetime

from analyzer_v7 import (
    align_image,
    detect_change,
    roi_rate,
    make_overlay,
    ROI
)

BASE = Path(__file__).resolve().parent.parent
RAW = BASE / "images/raw"
RESULTS = BASE / "results"

import os
REFERENCE_ID = int(os.environ.get(
    "EXPERIMENT_REFERENCE_ID", "211"
))

OUT = BASE / "images/processed" / f"timeline_{REFERENCE_ID}"
OUT.mkdir(parents=True, exist_ok=True)
RESULTS.mkdir(parents=True, exist_ok=True)


def get_photos():

    photos = []

    for path in RAW.glob("*.jpg"):

        if path.name.endswith(".part.jpg"):
            continue

        try:
            date, time, mid = path.stem.split("_")

            timestamp = datetime.strptime(
                date + time, "%Y%m%d%H%M%S"
            )

            photos.append(
                (timestamp, int(mid), path)
            )

        except ValueError:
            continue

    photos.sort(key=lambda p: (p[0], p[1]))

    for i, photo in enumerate(photos):
        if photo[1] == REFERENCE_ID:
            return photos[i:]

    raise ValueError("Reference image not found")


def load(path):

    img = cv2.imread(str(path))

    if img is None:
        raise ValueError(f"Cannot load {path.name}")

    if img.shape[:2] != (
        ROI["image_height"], ROI["image_width"]
    ):
        raise ValueError("Image size or ROI mismatch")

    return img


def save_comparison(ref, cur, folder, name):

    mask = detect_change(ref, cur)
    value = roi_rate(mask)
    overlay = make_overlay(cur, mask)

    cv2.imwrite(
        str(folder / f"{name}_mask.png"), mask
    )

    cv2.imwrite(
        str(folder / f"{name}_overlay.jpg"), overlay
    )

    return value


def create_graph(df):

    times = pd.to_datetime(df["timestamp"])

    fig, ax = plt.subplots(figsize=(14, 6))

    ax.plot(
        times,
        df["baseline_rate"],
        "o-",
        label="Baseline change"
    )

    ax.plot(
        times,
        df["previous_rate"],
        "s-",
        label="Previous frame change"
    )

    ax.set_title("ExperimentAnalyzer - Change Timeline")
    ax.set_xlabel("Time (KST)")
    ax.set_ylabel("ROI Change Rate (%)")
    ax.set_ylim(bottom=0)

    ax.xaxis.set_major_formatter(
        mdates.DateFormatter("%m/%d %H:%M:%S")
    )

    ax.grid(True, alpha=0.3)
    ax.legend()

    fig.autofmt_xdate()
    fig.tight_layout()

    path = RESULTS / f"timeline_{REFERENCE_ID}.png"

    fig.savefig(path, dpi=150)
    plt.close(fig)

    print(f"Graph saved: {path}")


def main():

    photos = get_photos()

    baseline = load(photos[0][2])
    previous = baseline

    rows = []

    for i, (timestamp, mid, path) in enumerate(photos):

        print(f"\n[{timestamp}] ID: {mid}")

        row = {
            "timestamp": timestamp.isoformat(sep=" "),
            "message_id": mid,
            "filename": path.name,
            "elapsed_seconds":
                (timestamp - photos[0][0]).total_seconds(),
            "baseline_rate": np.nan,
            "previous_rate": np.nan,
            "status": "OK"
        }

        if i == 0:

            row["baseline_rate"] = 0.0
            row["status"] = "BASELINE"

            rows.append(row)
            continue

        try:

            current = load(path)

            # Align every frame to the baseline
            aligned, matrix = align_image(
                baseline, current
            )

            folder = OUT / path.stem
            folder.mkdir(parents=True, exist_ok=True)

            cv2.imwrite(
                str(folder / "aligned.jpg"), aligned
            )

            # Compare with initial image
            row["baseline_rate"] = save_comparison(
                baseline, aligned, folder, "baseline"
            )

            # Compare with previous aligned image
            if previous is not None:

                row["previous_rate"] = save_comparison(
                    previous, aligned, folder, "previous"
                )

            else:
                row["status"] = "NO_VALID_PREVIOUS"

            previous = aligned

        except (ValueError, cv2.error) as e:

            row["status"] = f"FAILED: {e}"

            # Do not compare across a failed frame
            previous = None

        print(
            f"Baseline: {row['baseline_rate']:.4f}%"
        )

        print(
            f"Previous: {row['previous_rate']:.4f}%"
        )

        print(f"Status: {row['status']}")

        rows.append(row)

    df = pd.DataFrame(rows)

    path = RESULTS / f"timeline_{REFERENCE_ID}.csv"

    df.to_csv(path, index=False)

    create_graph(df)

    print("\n===== Time Series Results =====")

    print(df[[
        "timestamp",
        "message_id",
        "baseline_rate",
        "previous_rate",
        "status"
    ]].to_string(index=False))

    print(f"\nCSV saved: {path}")


if __name__ == "__main__":
    main()
