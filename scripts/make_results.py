"""Computes every number of docs/REPORT.md and writes docs/results.json. Run it inside the folder backend."""

import json
import sys
import time
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path += [str(ROOT / "backend"), str(ROOT / "scripts")]

from prepare_data import parcels

from bughunter.config import SAMPLES
from bughunter.engine.data import tidy
from bughunter.engine.models import Model
from bughunter.engine.study import SURE, run

TARGETS = {"jobs": "run_time", "credit": "status", "telecom": "churn", "parcels": "result"}

if __name__ == "__main__":
    out, start = {"line": {}, "boost": {}}, time.time()
    for family in ("line", "boost"):
        for name, target in TARGETS.items():
            d = tidy(pd.read_parquet(SAMPLES / f"{name}.parquet"))
            r, k = run(d, {"target": target, "leave": [], "family": family, "score": "right", "size": "normal"}, lambda p, t: None, lambda e: None, lambda: False)
            r.pop("points")
            out[family][name] = r
            print(family, name, round(r["sealed"]["before"], 4), round(r["sealed"]["after"], 4), r["recipe_text"], round(time.time() - start), "s", flush=True)
            if name == "parcels" and family == "line":  # here the truth is known
                _, bugs = parcels()
                wrong, flag = bugs["labels"][k.table.row[k.work]], k.doubt > SURE
                s, right = k.sealed, parcels()[0].result.to_numpy()
                flip = bugs["labels"][k.table.row[s]]
                names = np.array(k.table.classes)
                real = np.where(flip, np.where(right[k.table.row[s]] == "late", "on time", "late"), right[k.table.row[s]])
                m = Model(k.recipe, k.k, k.table.codes, False, k.rules).fit(k.table.X.iloc[k.work], k.table.y[k.work])
                g = names[m.chance(k.table.X.iloc[s]).argmax(1)]
                out["truth"] = {
                    "flagged": int(flag.sum()), "flagged_wrong": int((flag & wrong).sum()), "all_wrong": int(wrong.sum()), "work": len(k.work), "shares": {b: float(v.mean()) for b, v in bugs.items()},
                    "after_against_table": float(np.mean(g == right[k.table.row[s]])), "after_against_truth": float(np.mean(g == real)),
                    "karachi": int((flag & (k.table.X.depot.iloc[k.work] == "Karachi").to_numpy()).sum()),
                }  # fmt: skip
                print(out["truth"])
    (ROOT / "docs" / "results.json").write_text(json.dumps(out, indent=1))
