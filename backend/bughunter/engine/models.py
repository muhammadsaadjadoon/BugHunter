"""The model and everything that can be changed about it. A recipe is a small dictionary, so every fix is one changed entry."""

from __future__ import annotations

import warnings

import numpy as np
import pandas as pd
from sklearn.ensemble import HistGradientBoostingClassifier, RandomForestClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.model_selection import StratifiedKFold

from .data import is_text, show

FAMILIES = {"boost": "Boosted trees", "forest": "Random forest", "line": "Logistic regression", "joint": "All three together"}
SIZES = {"simple": "Simple", "normal": "Normal", "deep": "Large"}
BASE = {"family": "boost", "size": "normal", "codes": False, "missing": False, "clean": False, "balance": False, "pairs": False, "focus": [], "cut": False, "reviewed": False}


def right_share(y: np.ndarray, guess: np.ndarray, k: int, fair: bool, w: np.ndarray | None = None) -> float:
    """The share of right answers, or its average over the classes."""
    w = np.ones(len(y)) if w is None else w
    hit = (y == guess) * w
    if not fair:
        return float(hit.sum() / max(w.sum(), 1e-12))
    n = np.bincount(y, w, minlength=k)
    return float(np.mean(np.bincount(y, hit, minlength=k)[n > 0] / n[n > 0]))


class Columns:
    """Turns the table into numbers. Everything is learned from the rows it was fitted on."""

    def fit(self, X: pd.DataFrame, y: np.ndarray, r: dict, codes: dict[str, float]) -> Columns:
        self.r, self.codes = r, codes if r["codes"] else {}
        self.texts = [c for c in X if is_text(X[c])]
        self.nums = [c for c in X if c not in self.texts]
        v = self._raw(X)
        gone = ~np.isfinite(v)
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            self.mid = np.nan_to_num(np.nanmedian(v, axis=0)) if self.nums else np.zeros(0)
        self.levels = {}
        for c in self.texts:
            n = X[c].map(show, na_action="ignore").value_counts()
            self.levels[c] = list(n[n >= max(5, 0.003 * len(X))].index[:40])
        self.gaps = [i for i in range(len(self.nums)) if gone[:, i].mean() > 0.003] if r["missing"] else []
        full = np.where(gone, self.mid, v)
        self.mean, self.size = full.mean(0), np.where(full.std(0) > 1e-9, full.std(0), 1.0)
        self.top = []
        if r["pairs"] and len(self.nums) > 1:  # the numbers that differ most between the classes
            z = (full - self.mean) / self.size
            between = sum((z[y == c].mean(0) ** 2) * np.mean(y == c) for c in np.unique(y))
            self.top = [int(i) for i in np.argsort(-between)[:5]]
        return self

    def _raw(self, X: pd.DataFrame) -> np.ndarray:
        if not self.nums:
            return np.zeros((len(X), 0))
        v = np.column_stack([pd.to_numeric(X[c], errors="coerce").to_numpy(float) for c in self.nums])
        for c, q in self.codes.items():
            if c in self.nums:
                i = self.nums.index(c)
                v[v[:, i] == q, i] = np.nan
        return v

    def turn(self, X: pd.DataFrame, scaled: bool) -> np.ndarray:
        v = self._raw(X)
        gone = ~np.isfinite(v)
        full = np.where(gone, self.mid, v)
        parts = [np.clip((full - self.mean) / self.size, -8, 8) if scaled else v]
        if self.gaps:
            parts.append(gone[:, self.gaps].astype(float))
        for c, lv in self.levels.items():
            code = X[c].map(show, na_action="ignore")
            parts.append(np.column_stack([(code == q).to_numpy(float) for q in lv]) if lv else np.zeros((len(X), 0)))
        for a in range(len(self.top)):
            for b in range(a + 1, len(self.top)):
                p, q = full[:, self.top[a]], full[:, self.top[b]]
                zp, zq = (p - self.mean[self.top[a]]) / self.size[self.top[a]], (q - self.mean[self.top[b]]) / self.size[self.top[b]]
                parts.append(np.column_stack([np.clip(zp * zq, -20, 20), np.clip(zp - zq, -12, 12)]))
                if not scaled:
                    parts.append((p / np.where(np.abs(q) > 1e-9, q, np.nan))[:, None])
        return np.hstack(parts)


def _single(family: str, size: str, seed: int):
    i = ["simple", "normal", "deep"].index(size)
    if family == "boost":
        return HistGradientBoostingClassifier(max_iter=[60, 110, 200][i], learning_rate=[0.1, 0.08, 0.09][i], max_leaf_nodes=[6, 15, 36][i], max_bins=128, min_samples_leaf=[30, 20, 10][i], l2_regularization=[2.0, 1.0, 0.0][i], early_stopping=False, random_state=seed)
    if family == "forest":
        return RandomForestClassifier(150, min_samples_leaf=[12, 4, 1][i], max_features="sqrt", n_jobs=2, random_state=seed)
    return LogisticRegression(C=[0.03, 1.0, 30.0][i], max_iter=400)


class Model:
    """A recipe, trained. ``focus`` holds the tests that find the rows of weak segments."""

    def __init__(self, r: dict, k: int, codes: dict, fair: bool, rules: dict | None = None, seed: int = 0) -> None:
        self.r, self.k, self.codes, self.fair, self.rules, self.seed = BASE | r, k, codes, fair, rules or {}, seed

    def fit(self, X: pd.DataFrame, y: np.ndarray) -> Model:
        self.removed = 0
        if (self.r["clean"] or self.r["cut"]) and len(y) > 60:
            p = self._inside(X, y)
            if self.r["clean"]:
                bad = doubt(p, y) > 0.8
                self.removed = int(bad.sum())
                X, y, p = X[~bad], y[~bad], p[~bad]
        self.factor = np.ones(self.k)
        self._train(X, y)
        if self.r["cut"] and len(y) > 60:
            self.factor = best_cut(p, y, self.k, self.fair)
        return self

    def _inside(self, X: pd.DataFrame, y: np.ndarray) -> np.ndarray:
        """Chances for the training rows from models that did not see them."""
        out = np.zeros((len(y), self.k))
        for a, b in StratifiedKFold(2, shuffle=True, random_state=self.seed + 7).split(X, y):
            m = Model(self.r | {"clean": False, "cut": False}, self.k, self.codes, self.fair, self.rules, self.seed)
            m.factor = np.ones(self.k)
            m._train(X.iloc[a], y[a])
            out[b] = m.chance(X.iloc[b])
        return out

    def _train(self, X: pd.DataFrame, y: np.ndarray) -> None:
        self.cols = Columns().fit(X, y, self.r, self.codes)
        w = np.ones(len(y))
        if self.r["balance"]:
            n = np.bincount(y, minlength=self.k)
            w *= np.sqrt(len(y) / (self.k * np.maximum(n, 1)))[y]  # the square root: rare classes count more, but do not take over
        for f in self.r["focus"]:
            if f in self.rules:
                w[self.rules[f].hits(X)] *= 2.5
        self.parts = []
        for f in ("boost", "forest", "line") if self.r["family"] == "joint" else (self.r["family"],):
            Z = self.cols.turn(X, scaled=f == "line")
            if f == "forest":
                Z = np.nan_to_num(Z, nan=-1e6)
            with warnings.catch_warnings():
                warnings.simplefilter("ignore")
                self.parts.append((f, _single(f, self.r["size"], self.seed).fit(Z, y, sample_weight=w)))

    def chance(self, X: pd.DataFrame) -> np.ndarray:
        out = np.zeros((len(X), self.k))
        for f, m in self.parts:
            Z = self.cols.turn(X, scaled=f == "line")
            out[:, m.classes_] += m.predict_proba(np.nan_to_num(Z, nan=-1e6) if f == "forest" else Z)
        out = out * self.factor
        return out / out.sum(1, keepdims=True)


def doubt(p: np.ndarray, y: np.ndarray) -> np.ndarray:
    """How sure the models are that the given answer is wrong: 0 no doubt, 1 certain. Uses models that did not see the row."""
    own = p[np.arange(len(y)), y]
    q = p.copy()
    q[np.arange(len(y)), y] = -1
    n = np.bincount(y, minlength=p.shape[1])
    rare = n < 0.5 * len(y) / p.shape[1]  # a rare answer always looks unlikely, so that alone is no reason for doubt
    return np.where((q.max(1) > own) & ~rare[y], q.max(1) - own, 0.0)


def best_cut(p: np.ndarray, y: np.ndarray, k: int, fair: bool) -> np.ndarray:
    """A factor for the chance of each class, chosen so that most answers are right."""
    f = np.ones(k)
    steps = np.exp(np.linspace(-1.2, 1.2, 25))
    for _ in range(2 if k > 2 else 1):
        for c in range(k - 1 if k == 2 else k):
            s = [right_share(y, (p * np.where(np.arange(k) == c, q, f)).argmax(1), k, fair) for q in steps]
            # the middle of the best values, so that one lucky row does not decide
            good = np.flatnonzero(np.array(s) >= max(s) - 1e-9)
            f[c] = steps[good[len(good) // 2]]
    return f
