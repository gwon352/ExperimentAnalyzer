import pandas as pd
from pathlib import Path

import analyzer_v2 as v2
import analyzer_v3 as v3
import analyzer_v4 as v4

BASE = Path(__file__).resolve().parent.parent

DATASETS = {
    "dataset01": {
        "reference": 211,
        "tests": {
            "B_no_change": 217,
            "C_object": 213,
            "D_lighting": 215,
            "E_combined": 219
        }
    },
    "dataset02": {
        "reference": 211,
        "tests": {
            "B_no_change": 219,
            "C_object": 213,
            "D_lighting": 215,
            "E_combined": 217
        }
    }
}


def evaluate(name, dataset):

    print(f"\n===== {name} =====")

    ref = v2.load_image(dataset["reference"])

    v3.OUT = BASE / "images/processed" / name / "v3"
    v4.OUT = BASE / "images/processed" / name / "v4"

    rows = []

    for test, message_id in dataset["tests"].items():

        cur = v2.load_image(message_id)

        if ref.shape != cur.shape:
            raise ValueError(
                f"{test}: Image sizes do not match. "
                f"{ref.shape} vs {cur.shape}"
            )

        r3 = v3.analyze(ref, cur, test)
        r4 = v4.analyze(ref, cur, test)

        rows.append({
            "experiment": test,
            "v1_rate": r3[1],
            "v2_rate": r3[2],
            "v3_rate": r3[3],
            "v4_rate": r4["v4_rate"],
            "v2_mean_diff": r3[4],
            "v3_mean_diff": r3[5],
            "v4_mean_diff": r4["v4_mean_diff"]
        })

    df = pd.DataFrame(rows)

    path = BASE / "results" / f"{name}_comparison.csv"

    df.to_csv(path, index=False)

    print(f"\n===== {name} Results =====")

    print(df[[
        "experiment",
        "v1_rate",
        "v2_rate",
        "v3_rate",
        "v4_rate"
    ]].to_string(index=False))

    print(f"\nSaved: {path}")


if __name__ == "__main__":

    for name, dataset in DATASETS.items():
        evaluate(name, dataset)
