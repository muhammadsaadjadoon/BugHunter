"""Builds the sample tables in backend/samples.

python scripts/prepare_data.py wa_churn.parquet credit_data.parquet hpc_data.parquet

The three files are data sets of the R package modeldata (MIT licence): https://github.com/tidymodels/modeldata
"""

import sys
from pathlib import Path

import numpy as np
import pandas as pd

OUT = Path(__file__).resolve().parents[1] / "backend" / "samples"


def plain(d: pd.DataFrame) -> pd.DataFrame:
    d = d.drop(columns="rownames", errors="ignore").rename(columns=str.lower)
    for c in d:
        if isinstance(d[c].dtype, pd.CategoricalDtype):
            d[c] = d[c].astype(object)
    return d


def telecom(path: str) -> pd.DataFrame:
    d = plain(pd.read_parquet(path))
    for c in d:
        if set(d[c].dropna().unique()) <= {0, 1}:
            d[c] = d[c].map({0: "No", 1: "Yes"})
    return d[[c for c in d if c != "churn"] + ["churn"]]


def credit(path: str) -> pd.DataFrame:
    d = plain(pd.read_parquet(path))
    return d[[c for c in d if c != "status"] + ["status"]]


def jobs(path: str) -> pd.DataFrame:
    d = plain(pd.read_parquet(path)).rename(columns={"class": "run_time"})
    d["run_time"] = d.run_time.map({"VF": "very fast", "F": "fast", "M": "medium", "L": "long"})
    return d


def parcels(n: int = 7000, seed: int = 19) -> tuple[pd.DataFrame, dict[str, np.ndarray]]:
    """Invented parcels with four hidden bugs. The second value marks the rows of every bug.

    labels   in the depot Karachi, one in four answers was noted the wrong way round
    scale    the carrier Swift sends the weight 999 when its scale is broken, in half of its rows
    blind    express parcels to islands are late for reasons that no column shows
    rare     customs is a rare outcome, and looks a little like late"""
    r = np.random.default_rng(seed)
    depot = r.choice(["Karachi", "Lahore", "Multan", "Quetta"], n, p=[0.2, 0.35, 0.25, 0.2])
    carrier = r.choice(["Swift", "Eagle", "Metro"], n, p=[0.25, 0.4, 0.35])
    service = r.choice(["normal", "express"], n, p=[0.65, 0.35])
    region = r.choice(["city", "village", "island"], n, p=[0.55, 0.3, 0.15])
    weight, distance, stops, hour = r.gamma(3, 2.2, n), r.uniform(5, 900, n), r.poisson(4, n), r.integers(6, 22, n)
    z = 1.5 * (weight - 6.6) / 3.8 + 1.4 * (distance - 450) / 258 + 0.9 * (stops - 4) / 2 + 0.7 * (hour > 17) - 0.9 * (service == "express") + 0.5 * (region == "village") - 0.3
    late = r.random(n) < 1 / (1 + np.exp(-2.4 * z))
    out = np.where(late, "late", "on time").astype(object)
    bug = {"blind": (service == "express") & (region == "island")}
    out[bug["blind"]] = np.where(r.random(int(bug["blind"].sum())) < 0.5, "late", "on time")
    bug["rare"] = r.random(n) < np.where((distance > 600) & (weight > 7), 0.16, 0.004)
    out[bug["rare"]] = "customs"
    bug["labels"] = (depot == "Karachi") & (r.random(n) < 0.25) & ~bug["rare"]
    out[bug["labels"]] = np.where(out[bug["labels"]] == "late", "on time", "late")
    bug["scale"] = (carrier == "Swift") & (r.random(n) < 0.5)
    weight = np.where(bug["scale"], 999.0, weight.round(1))
    d = pd.DataFrame({"depot": depot, "carrier": carrier, "service": service, "region": region, "weight_kg": weight, "distance_km": distance.round(0), "stops": stops, "hour": hour, "result": out})
    return d, bug


if __name__ == "__main__":
    OUT.mkdir(parents=True, exist_ok=True)
    for name, t in (("telecom", telecom(sys.argv[1])), ("credit", credit(sys.argv[2])), ("jobs", jobs(sys.argv[3])), ("parcels", parcels()[0])):
        t.to_parquet(OUT / f"{name}.parquet", index=False, compression="zstd")
        print(name, t.shape, t.iloc[:, -1].value_counts(normalize=True).round(3).to_dict(), dict(t.isna().sum()[lambda s: s > 0]))
