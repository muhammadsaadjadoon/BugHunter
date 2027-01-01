"""Which kinds of rows does the model get wrong more often? Every simple rule and every pair of rules is tried."""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd
from scipy.stats import norm

from .data import is_text, show


@dataclass(frozen=True)
class Test:
    column: str
    kind: str  # is, from, upto, between, empty
    a: object = None
    b: float | None = None

    def hits(self, X: pd.DataFrame) -> np.ndarray:
        s = X[self.column]
        if self.kind == "empty":
            return s.isna().to_numpy()
        if self.kind == "is":
            return (s.map(show, na_action="ignore") == self.a).to_numpy(bool)
        v = pd.to_numeric(s, errors="coerce").to_numpy(float)
        with np.errstate(invalid="ignore"):
            return (v >= self.a) if self.kind == "from" else (v < self.a) if self.kind == "upto" else (v >= self.a) & (v < self.b)

    def say(self) -> str:
        n = self.column.replace("_", " ")
        q = lambda v: f"{v:,.4g}" if abs(v) < 10000 else f"{v:,.0f}"  # noqa: E731
        return {"empty": lambda: f"{n} is empty", "is": lambda: f"{n} is {self.a}", "from": lambda: f"{n} from {q(self.a)}", "upto": lambda: f"{n} below {q(self.a)}", "between": lambda: f"{n} {q(self.a)} to {q(self.b)}"}[self.kind]()


@dataclass(frozen=True)
class Rule:
    tests: tuple[Test, ...]

    def hits(self, X: pd.DataFrame) -> np.ndarray:
        return np.logical_and.reduce([t.hits(X) for t in self.tests])

    def say(self) -> str:
        return " and ".join(t.say() for t in self.tests)


def atoms(X: pd.DataFrame, least: int, codes: dict[str, float]) -> list[Test]:
    out = []
    for c in X:
        s = X[c]
        if s.isna().sum() >= least:
            out.append(Test(c, "empty"))
        if is_text(s) or s.nunique() <= 6:
            n = s.map(show, na_action="ignore").value_counts()
            out += [Test(c, "is", v) for v in n[(n >= least) & (n <= len(X) - least)].index[:25]]
            continue
        v = s.to_numpy(float)
        v = v[np.isfinite(v)]
        if c in codes:
            out.append(Test(c, "is", show(codes[c])))
            v = v[v != codes[c]]
        cuts = np.unique(np.quantile(v, [0.1, 0.25, 0.5, 0.75, 0.9]))
        out += [Test(c, "upto", float(q)) for q in cuts] + [Test(c, "from", float(q)) for q in cuts]
        out += [Test(c, "between", float(a), float(b)) for a, b in zip(cuts[:-1], cuts[1:])]
    return out


def measure(hit: np.ndarray, wrong: np.ndarray, expected: np.ndarray) -> dict:
    """The error inside and outside. ``expected`` is how often the model itself thinks it is wrong."""
    n, m = int(hit.sum()), len(hit) - int(hit.sum())
    a, b = float(wrong[hit].mean()) if n else 0.0, float(wrong[~hit].mean()) if m else 0.0
    p = (wrong[hit].sum() + wrong[~hit].sum()) / max(1, len(hit))
    z = (a - b) / max(1e-12, (p * (1 - p) * (1 / max(1, n) + 1 / max(1, m))) ** 0.5)
    return {"rows": n, "share": n / len(hit), "wrong": int(round(float(wrong[hit].sum()))), "error": a, "rest": b, "extra": float((a - b) * n), "expected": float(expected[hit].mean()) if n else 0.0, "p": float(norm.sf(z)), "z": float(z)}


def find(X: pd.DataFrame, wrong: np.ndarray, expected: np.ndarray, codes: dict[str, float], most: int = 6) -> list[tuple[Rule, dict]]:
    least = int(max(40, 0.02 * len(X)))
    single = atoms(X, least, codes)
    hits = np.array([t.hits(X) for t in single]) if single else np.zeros((0, len(X)), bool)
    wrong = wrong.astype(float)
    total, n_all = wrong.sum(), len(wrong)

    def scores(H: np.ndarray) -> np.ndarray:
        n, w = H.sum(1).astype(float), H @ wrong
        ok = (n >= least) & (n <= n_all - least)
        a, b = w / np.maximum(n, 1), (total - w) / np.maximum(n_all - n, 1)
        z = (a - b) / np.sqrt(max(1e-12, total / n_all * (1 - total / n_all)) * (1 / np.maximum(n, 1) + 1 / np.maximum(n_all - n, 1)))
        return np.where(ok, z, -9)

    z1 = scores(hits)
    found = [(z, (i,)) for i, z in enumerate(z1)]
    for i in np.argsort(-z1)[:30]:
        if z1[i] < 1.5:
            continue
        for j, z in enumerate(scores(hits & hits[i])):
            if single[j].column != single[i].column and z > max(z1[i], z1[j]) + 0.5:  # a second condition must add something
                found.append((z, tuple(sorted((int(i), j)))))
    tried = len(single) + 30 * len(single)
    found = sorted(set(found), key=lambda q: (-q[0], len(q[1])))
    limit = norm.isf(0.05 / max(1, tried))  # Bonferroni: many rules are tried, so a find must be very clear
    out, taken = [], []
    for z, ids in found:
        if z < limit or len(out) == most:
            break
        h = np.logical_and.reduce(hits[list(ids)])
        if any((h & t).sum() / min(h.sum(), t.sum()) > 0.6 for t in taken):
            continue
        taken.append(h)
        rule = Rule(tuple(single[i] for i in ids))
        out.append((rule, measure(h, wrong, expected)))
    return out
