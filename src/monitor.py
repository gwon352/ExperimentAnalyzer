import time
import cv2
import numpy as np
import pandas as pd

import analyzer_v8 as v8

CHECK_INTERVAL = 2

CSV_PATH = (
    v8.RESULTS / f"timeline_{v8.REFERENCE_ID}.csv"
)


def process_photo(photo, baseline, previous, start):

    timestamp, mid, path = photo

    row = {
        "timestamp": timestamp.isoformat(sep=" "),
        "message_id": mid,
        "filename": path.name,
        "elapsed_seconds":
            (timestamp - start).total_seconds(),
        "baseline_rate": np.nan,
        "previous_rate": np.nan,
        "status": "OK"
    }

    print(f"\nNew photo: {path.name}")

    try:
        current = v8.load(path)

        aligned, matrix = v8.align_image(
            baseline, current
        )

        folder = v8.OUT / path.stem
        folder.mkdir(parents=True, exist_ok=True)

        cv2.imwrite(
            str(folder / "aligned.jpg"), aligned
        )

        row["baseline_rate"] = v8.save_comparison(
            baseline, aligned, folder, "baseline"
        )

        if previous is not None:

            row["previous_rate"] = v8.save_comparison(
                previous, aligned, folder, "previous"
            )

        else:
            row["status"] = "NO_VALID_PREVIOUS"

        previous = aligned

    except (ValueError, cv2.error, OSError) as e:

        row["status"] = f"FAILED: {e}"
        row["baseline_rate"] = np.nan
        row["previous_rate"] = np.nan
        previous = None

    print(f"Baseline: {row['baseline_rate']:.4f}%")
    print(f"Previous: {row['previous_rate']:.4f}%")
    print(f"Status: {row['status']}")

    return row, previous


def update_results(rows):

    df = pd.DataFrame(rows)

    temp = CSV_PATH.with_suffix(".tmp")
    df.to_csv(temp, index=False)
    temp.replace(CSV_PATH)

    v8.create_graph(df)

    print(f"CSV updated: {CSV_PATH}")
    print(f"Total frames: {len(rows)}")


def main():

    photos = v8.get_photos()

    start, mid, path = photos[0]

    baseline = v8.load(path)
    previous = baseline

    baseline_row = {
        "timestamp": start.isoformat(sep=" "),
        "message_id": mid,
        "filename": path.name,
        "elapsed_seconds": 0.0,
        "baseline_rate": 0.0,
        "previous_rate": np.nan,
        "status": "BASELINE"
    }

    rows = [baseline_row.copy()]
    processed = [path]

    print("=" * 50)
    print("ExperimentAnalyzer V9")
    print(f"Baseline: {path.name}")
    print(f"Check interval: {CHECK_INTERVAL} seconds")
    print("Automatic monitoring started.")
    print("Press Ctrl+C to stop.")
    print("=" * 50)

    update_results(rows)

    while True:

        photos = v8.get_photos()
        paths = [photo[2] for photo in photos]

        if paths[:len(processed)] != processed:

            print("Photo sequence changed. Rebuilding.")

            baseline = v8.load(photos[0][2])
            previous = baseline

            rows = [baseline_row.copy()]
            processed = [photos[0][2]]

            update_results(rows)

        for photo in photos[len(processed):]:

            row, previous = process_photo(
                photo, baseline, previous, start
            )

            rows.append(row)
            processed.append(photo[2])

            update_results(rows)

            print("Waiting for new photos...")

        time.sleep(CHECK_INTERVAL)


if __name__ == "__main__":

    try:
        main()

    except KeyboardInterrupt:
        print("\nExperimentAnalyzer stopped.")
