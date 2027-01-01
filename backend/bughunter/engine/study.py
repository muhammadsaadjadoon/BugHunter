"""The whole hunt: find mistakes on rows that the model has not seen, name their causes, try fixes, and prove the result on sealed rows.

About a third of the rows is sealed at the start. Nobody looks at them while bugs are hunted and fixes are chosen.
They are opened once, at the end, for the old model and the repaired one."""

from __future__ import annotations

import warnings
from collections.abc import Callable
from dataclasses import dataclass

import numpy as np
import pandas as pd
from scipy.stats import binomtest
from sklearn.model_selection import StratifiedKFold, train_test_split
from sklearn.neighbors import NearestNeighbors

from . import segments
from .data import DataError, Table, is_text, show, table
from .models import BASE, FAMILIES, SIZES, Columns, Model, doubt, right_share

ROWS = {"quick": 3_000, "normal": 8_000, "thorough": 20_000}
REPEATS = {"quick": 1, "normal": 2, "thorough": 2}
FOLDS = 5
SURE = 0.6  # from this doubt on, an answer is called suspicious

CAUSES = {
    "label": ("Suspicious answer", "Two strong models are sure of another answer. The answer in the table may be wrong."),
    "twin": ("Same inputs, other answer", "Another row has exactly the same inputs and a different answer. No model can get both right."),
    "code": ("Hidden or missing value", "A column is empty here, or holds a code such as 999."),
    "class": ("Rare outcome missed", "The true answer is rare, and the model chose a more common one."),
    "odd": ("Unusual row", "Hardly any other row looks like this one."),
    "segment": ("Weak spot", "The row belongs to a group in which the model is often wrong."),
    "close": ("Close call", "Two answers were almost equally likely. The columns do not tell them apart."),
    "other": ("Sure and wrong", "The model was sure, and nothing unusual was found."),
}


class Stopped(Exception):
    pass


@dataclass
class Kept:
    """What is needed after the hunt: for new rows, for single mistakes, and for more experiments."""

    table: Table
    setup: dict
    work: np.ndarray
    sealed: np.ndarray
    folds: list
    oof: np.ndarray  # chances of the first model for the work rows, averaged
    fold_models: list[Model]
    which_fold: np.ndarray
    rules: dict[str, segments.Rule]
    near: NearestNeighbors
    near_cols: Columns
    far: float
    final: Model
    recipe: dict
    doubt: np.ndarray
    reviews: dict[int, int]  # row of the file -> corrected class
    blind: list[segments.Rule]  # where the repaired model is weak and does not know it

    @property
    def k(self) -> int:
        return len(self.table.classes)

    @property
    def fair(self) -> bool:
        return self.setup["score"] == "fair"


def cross(k: Kept, r: dict, check: Callable[[], None] = lambda: None, folds: list | None = None, keep: bool = False) -> tuple[np.ndarray, list[Model]]:
    """Chances for every work row from models that did not see it. Shape: repeats, rows, classes."""
    X, y = k.table.X.iloc[k.work], k.table.y[k.work]
    learn = y.copy()
    if r.get("reviewed"):
        for i, w in enumerate(k.work):
            learn[i] = k.reviews.get(int(k.table.row[w]), learn[i])
    folds = folds or k.folds
    out, models = np.zeros((len(folds), len(y), k.k)), []
    for a, f in enumerate(folds):
        for tr, te in f:
            check()
            m = Model(r, k.k, k.table.codes, k.fair, k.rules).fit(X.iloc[tr], learn[tr])
            out[a, te] = m.chance(X.iloc[te])
            if keep and a == 0:
                models.append(m)
    return out, models


def hits(p: np.ndarray, y: np.ndarray) -> np.ndarray:
    """For each row the share of repeats in which the answer was right."""
    return (p.argmax(-1) == y).mean(0) if p.ndim == 3 else (p.argmax(-1) == y).astype(float)


def score_of(h: np.ndarray, y: np.ndarray, k: int, fair: bool) -> float:
    if not fair:
        return float(h.mean())
    return float(np.mean([h[y == c].mean() for c in range(k) if (y == c).any()]))


def against(a: np.ndarray, b: np.ndarray, y: np.ndarray, k: int, fair: bool, draws: int = 1000, seed: int = 0) -> dict:
    """The gain of b over a on the same rows, with a 95% range from redrawn rows."""
    r = np.random.default_rng(seed)
    d = b - a
    groups = [np.flatnonzero(y == c) for c in range(k)] if fair else [np.arange(len(y))]
    runs = np.mean([d[g[r.integers(0, len(g), (draws, len(g)))]].mean(1) for g in groups if len(g)], axis=0)
    return {"value": float(np.mean([d[g].mean() for g in groups if len(g)])), "low": float(np.quantile(runs, 0.025)), "high": float(np.quantile(runs, 0.975)), "sure": float(np.mean(runs > 0))}


def describe_recipe(r: dict, codes: dict) -> list[str]:
    full, out = BASE | r, []
    out.append(FAMILIES[full["family"]])
    if full["size"] != "normal":
        out.append(f"{SIZES[full['size']]} size")
    names = {"codes": "codes read as missing", "missing": "missing values marked", "clean": "suspicious answers left out", "balance": "rare outcomes count more", "pairs": "pairs of columns added", "cut": "decision limits moved", "reviewed": "your corrections used"}
    out += [v for q, v in names.items() if full[q]]
    if full["focus"]:
        out.append("weak spots count more")
    return out


def _design(X: pd.DataFrame, y: np.ndarray, codes: dict) -> tuple[Columns, np.ndarray]:
    c = Columns().fit(X, y, BASE | {"codes": True}, codes)
    return c, c.turn(X, scaled=True)


def _twins(X: pd.DataFrame, y: np.ndarray) -> np.ndarray:
    """Rows that have a twin with the same inputs and another answer."""
    key = pd.util.hash_pandas_object(X.astype(object).where(X.notna(), "∅").astype(str), index=False).to_numpy()
    d = pd.DataFrame({"k": key, "y": y})
    return (d.groupby("k").y.transform("nunique") > 1).to_numpy()


def run(d: pd.DataFrame, setup: dict, say: Callable[[int, str], None], show_live: Callable[[dict], None], stopped: Callable[[], bool], reviews: dict[int, int] | None = None) -> tuple[dict, Kept]:
    def check() -> None:
        if stopped():
            raise Stopped

    t = table(d, setup["target"], setup["leave"])
    say(2, "Sealing a part of the rows")
    at = np.arange(len(t.y))
    if len(at) > ROWS[setup["size"]]:
        at, _ = train_test_split(at, train_size=ROWS[setup["size"]], stratify=t.y, random_state=0)
        t.notes.append(f"{len(at):,} of {len(t.y):,} rows were used, chosen at random.")
    work, sealed = train_test_split(at, test_size=0.3, stratify=t.y[at], random_state=1)
    X, y, k, fair = t.X.iloc[work].reset_index(drop=True), t.y[work], len(t.classes), setup["score"] == "fair"
    if np.bincount(y, minlength=k).min() < FOLDS:
        raise DataError("One outcome is too rare to be tested. Join it with another one.")
    folds = [[(a, b) for a, b in StratifiedKFold(FOLDS, shuffle=True, random_state=s).split(X, y)] for s in range(REPEATS[setup["size"]])]
    start = {"family": setup["family"], "size": "normal"}
    cols, Z = _design(X, y, t.codes)
    near = NearestNeighbors(n_neighbors=12).fit(Z)
    kept = Kept(t, setup, work, sealed, folds, None, [], np.zeros(len(y), int), {}, near, cols, 0.0, None, start, None, reviews or {}, [])
    guess = 1 / k if fair else float(np.bincount(y).max() / len(y))

    # The model as it is ----------------------------------------------------
    say(5, "Training the first model")
    P, kept.fold_models = cross(kept, start, check, keep=True)
    for i, (_, te) in enumerate(folds[0]):
        kept.which_fold[te] = i
    kept.oof = P.mean(0)
    base = hits(P, y)
    wrong, risk = 1 - base, 1 - P.max(2).mean(0)
    now = score_of(base, y, k, fair)
    show_live({"kind": "start", "score": now, "guess": guess, "rows": len(work), "sealed": len(sealed), "mistakes": int(round(wrong.sum()))})

    # Why is it stuck? ------------------------------------------------------
    say(14, "Asking other kinds of model")
    others = {setup["family"]: P}
    for f in ("boost", "forest", "line"):
        if f not in others:
            others[f], _ = cross(kept, {"family": f}, check, folds)
    first = {f: p[0] for f, p in others.items()}
    miss = {f: p.argmax(1) != y for f, p in first.items()}
    shared = float(np.logical_and.reduce(list(miss.values())).sum() / max(1, miss[setup["family"]].sum()))
    kinds = [{"id": f, "name": FAMILIES[f], "score": score_of(hits(others[f], y), y, k, fair)} for f in ("line", "forest", "boost")]
    say(24, "Would more rows help?")
    curve = []
    for share in (0.15, 0.3, 0.5, 0.75, 1.0):
        seen, held, fit_to = [], np.zeros(len(y)), 0
        for tr, te in folds[0]:
            check()
            part = tr if share == 1 else train_test_split(tr, train_size=share, stratify=y[tr], random_state=3)[0]
            m = Model(start, k, t.codes, fair).fit(X.iloc[part], y[part])
            held[te] = m.chance(X.iloc[te]).argmax(1) == y[te]
            seen.append(right_share(y[part], m.chance(X.iloc[part]).argmax(1), k, fair))
            fit_to = len(part)
        curve.append({"rows": fit_to, "seen": float(np.mean(seen)), "new": score_of(held, y, k, fair)})
        if share == 0.5:
            half = held
        show_live({"kind": "curve", "point": curve[-1]})
    double = against(half, held, y, k, fair)  # what the last doubling of the rows has brought
    say(32, "Is the model too simple or too complex?")
    sizes = []
    for s in SIZES:
        p = P if s == "normal" else cross(kept, {**start, "size": s}, check, folds)[0]
        others[f"size-{s}"] = p
        sizes.append({"id": s, "name": SIZES[s], "score": score_of(hits(p, y), y, k, fair)})

    # Bugs ------------------------------------------------------------------
    say(42, "Looking for weak spots")
    found = segments.find(X, wrong, risk, t.codes)
    kept.rules = {f"spot{i + 1}": rule for i, (rule, _) in enumerate(found)}
    kept.doubt = doubt((first["boost"] + first["forest"]) / 2, y)  # trees are not misled by codes such as 999
    strange = kept.doubt > SURE
    twins = _twins(X, y)
    far = near.kneighbors(Z, n_neighbors=6)[0][:, 1:].mean(1)
    kept.far = float(np.quantile(far, 0.97))
    odd = far > kept.far
    empty = X.isna().to_numpy().any(1)
    for c, q in t.codes.items():
        empty |= (X[c] == q).to_numpy()
    count = np.bincount(y, minlength=k)
    rare = count < 0.5 * len(y) / k
    margin = np.sort(kept.oof, 1)[:, -1] - np.sort(kept.oof, 1)[:, -2]
    guess_of = P[0].argmax(1)
    hole = segments.measure(empty, wrong, risk) if empty.any() and not empty.all() else None
    weird = segments.measure(odd, wrong, risk)
    in_spot = np.logical_or.reduce([ru.hits(X) for ru in kept.rules.values()]) if kept.rules else np.zeros(len(y), bool)
    cause = np.full(len(y), "other", object)
    for name, flag in reversed([("label", strange), ("twin", twins), ("code", empty & (hole is not None and hole["p"] < 0.01)), ("class", rare[y] & (count[guess_of] > count[y])), ("odd", odd & (weird["p"] < 0.05)), ("close", margin < 0.2), ("segment", in_spot)]):
        cause[flag] = name
    mistakes = guess_of != y
    causes = [{"id": c, "name": CAUSES[c][0], "text": CAUSES[c][1], "count": int((cause[mistakes] == c).sum())} for c in CAUSES]
    show_live({"kind": "causes", "causes": causes})

    bugs: list[dict] = []
    for i, (rule, m) in enumerate(found):
        blind = m["error"] > 1.2 * m["expected"]
        bugs.append({"id": f"spot{i + 1}", "kind": "segment", "title": rule.say()[0].upper() + rule.say()[1:], "numbers": m, "blind": blind, "fixes": ["focus", "pairs"], "columns": [q.column for q in rule.tests]})
    if strange.mean() >= 0.003:
        where = segments.find(X, strange, strange.astype(float), t.codes, most=1)
        bugs.append({"id": "labels", "kind": "label", "title": "Answers that may be wrong", "numbers": {"rows": int(strange.sum()), "share": float(strange.mean()), "wrong": int((mistakes & strange).sum()), "extra": float((mistakes & strange).sum())}, "where": {"text": where[0][0].say(), **where[0][1]} if where else None, "fixes": ["clean", "reviewed"]})
    if twins.any():
        bugs.append({"id": "twins", "kind": "twin", "title": "Same inputs, different answers", "numbers": {"rows": int(twins.sum()), "share": float(twins.mean()), "wrong": int((mistakes & twins).sum()), "extra": float((mistakes & twins).sum())}, "fixes": []})
    if t.codes:
        hit = np.logical_or.reduce([(X[c] == q).to_numpy() for c, q in t.codes.items()])
        bugs.append({"id": "codes", "kind": "code", "title": "A code is read as a number", "codes": [{"column": c, "value": show(q), "rows": int((X[c] == q).sum())} for c, q in t.codes.items()], "numbers": segments.measure(hit, wrong, risk), "fixes": ["codes", "missing"]})
    gaps = [{"column": c, "rows": int(X[c].isna().sum())} for c in X if X[c].isna().mean() > 0.003]
    if gaps:
        bugs.append({"id": "gaps", "kind": "gap", "title": "Empty cells", "gaps": sorted(gaps, key=lambda q: -q["rows"])[:6], "numbers": segments.measure(X.isna().to_numpy().any(1), wrong, risk), "fixes": ["missing"]})
    each = [float(base[y == c].mean()) for c in range(k)]
    for c in np.argsort(each)[: 2 if k > 2 else 1]:
        c = int(c)
        if each[c] < np.mean(base) - 0.1:
            to = np.bincount(guess_of[(y == c) & mistakes], minlength=k)
            bugs.append({"id": f"class{c}", "kind": "class", "title": f"“{t.classes[c]}” is often missed", "class": c, "instead": t.classes[int(to.argmax())], "numbers": segments.measure(y == c, wrong, risk), "fixes": ["balance", "cut"]})
    if weird["p"] < 0.01:
        bugs.append({"id": "odd", "kind": "odd", "title": "Unusual rows", "numbers": weird, "fixes": ["simple", "forest"]})
    close = margin < 0.2
    bugs.append({"id": "close", "kind": "close", "title": "Close calls", "numbers": segments.measure(close, wrong, risk), "fixes": ["cut", "pairs"]})
    if max(q["score"] for q in kinds) - now > 0.01:
        top = max(kinds, key=lambda q: q["score"])
        bugs.append({"id": "model", "kind": "model", "title": "This kind of model is too weak", "better": top["name"], "numbers": {"rows": len(y), "share": 1.0, "wrong": int(mistakes.sum()), "extra": (top["score"] - now) * len(y)}, "fixes": ["boost", "forest", "line", "joint"]})
    bugs.sort(key=lambda b: -max(0.0, b["numbers"]["extra"]))
    show_live({"kind": "bugs", "bugs": [{"title": b["title"], "extra": b["numbers"]["extra"]} for b in bugs]})

    # Fixes -----------------------------------------------------------------
    fixes: list[tuple[str, str, str, dict]] = []
    for f in ("boost", "forest", "line"):
        if f != setup["family"]:
            fixes.append((f, FAMILIES[f], {"boost": "Many small trees, each repairs the one before. Finds bent and combined rules.", "forest": "Many independent trees vote.", "line": "Straight rules only. Hard to fool with little data."}[f], {"family": f}))
    fixes.append(("joint", FAMILIES["joint"], "The chances of three kinds of model are averaged.", {"family": "joint"}))
    fixes += [("simple", "Simpler model", "Fewer details are learned, so less noise.", {"size": "simple"}), ("deep", "Larger model", "More details are learned.", {"size": "deep"})]
    if t.codes:
        fixes.append(("codes", "Read codes as missing", f"{', '.join(f'{show(q)} in {c}' for c, q in t.codes.items())} is not a number.", {"codes": True}))
    if gaps or t.codes:
        fixes.append(("missing", "Mark missing values", "An extra column says where a value is missing.", {"missing": True, "codes": bool(t.codes)}))
    if strange.any():
        fixes.append(("clean", "Leave out suspicious answers", "Rows whose answer is probably wrong are not used for training. They still count in every test.", {"clean": True}))
    if kept.reviews:
        fixes.append(("reviewed", "Use your corrections", f"{len(kept.reviews)} answers that you have corrected are used for training.", {"reviewed": True}))
    if rare.any() or count.min() < 0.35 * len(y):
        fixes.append(("balance", "Rare outcomes count more", "Mistakes on rare outcomes cost more during training.", {"balance": True}))
    if sum(not is_text(X[c]) for c in X) > 1:
        fixes.append(("pairs", "Add pairs of columns", "Products, differences and ratios of the five strongest numbers.", {"pairs": True}))
    if kept.rules:
        fixes.append(("focus", "Weak spots count more", "Rows in the weak spots weigh 2.5 times as much during training.", {"focus": list(kept.rules)}))
    fixes.append(("cut", "Move the decision limits", "The chance that is needed for each answer is chosen on training rows.", {"cut": True}))
    done = []
    for i, (key, name, text, change) in enumerate(fixes):
        say(48 + int(30 * i / len(fixes)), f"Trying: {name.lower()}")
        p = others.get(key) if key in others else others.get(f"size-{key}")
        if p is None:
            p = cross(kept, start | change, check)[0]
        h = hits(p, y)
        g = against(base, h, y, k, fair)
        flip = (int(((p[0].argmax(1) == y) & mistakes).sum()), int(((p[0].argmax(1) != y) & ~mistakes).sum()))
        done.append({"id": key, "name": name, "text": text, "change": change, "gain": g, "repaired": flip[0], "broken": flip[1], "helps": "yes" if g["low"] > 0 else "no" if g["high"] < 0 else "open"})
        show_live({"kind": "fix", "fix": {"name": name, "gain": g, "helps": done[-1]["helps"]}})

    gain = {f["id"]: f["score"] for f in kinds}
    spread = max(gain.values()) - gain[setup["family"]]
    code = max((q["gain"]["value"] for q in done if q["id"] in ("codes", "missing") and q["gain"]["low"] > 0), default=0.0) if t.codes else 0.0
    wall = "code" if code > 0.01 and code > 0.9 * spread else "model" if spread > 0.01 else "rows" if double["low"] > 0 and double["value"] > 0.005 else "columns"
    if wall == "code":
        bugs[:] = [b for b in bugs if b["kind"] != "model"]  # the code misleads this model. The others only look stronger

    # Join the fixes that help ---------------------------------------------
    best, best_h, steps = dict(start), base, []
    order = sorted((q for q in done if q["gain"]["value"] > 0.001), key=lambda q: -q["gain"]["value"])
    for b in bugs:
        linked = [q for q in done if q["id"] in b["fixes"]]
        top = max(linked, key=lambda q: q["gain"]["value"]) if linked else None
        b["best_fix"] = top["id"] if top else None
        b["worth"] = max(0.0, b["numbers"]["extra"], top["gain"]["value"] * len(y) if top and b["kind"] in ("code", "gap") else 0.0)
    bugs.sort(key=lambda b: -b["worth"])  # a code such as 999 can spoil a whole model, not only the rows that hold it
    again = [q for q in done if q not in order and q["id"] in {"codes", "missing", "clean", "reviewed", "pairs", "simple", "deep"}]  # can help once another fix is in
    best_p = P
    for i, q in enumerate((order + again)[:8]):
        say(80 + 2 * i, f"Joining: {q['name'].lower()}")
        if steps and ("family" in q["change"] and any("family" in s["change"] for s in steps if s["taken"])):
            continue
        if "size" in q["change"] and best["size"] != "normal" or (q in again and best == start) or BASE | best | q["change"] == BASE | best:
            continue
        p = cross(kept, best | q["change"], check)[0]
        h = q_h = hits(p, y)
        g = against(best_h, q_h, y, k, fair)
        taken = g["value"] > 0.002 and g["sure"] >= 0.9
        steps.append({"id": q["id"], "name": q["name"], "change": q["change"], "gain": g, "taken": taken, "score": score_of(h, y, k, fair)})
        if taken:
            best, best_h, best_p = best | q["change"], h, p
    kept.recipe = best

    # The sealed rows -------------------------------------------------------
    say(97, "Opening the sealed rows")
    left = remaining(kept, best_p)
    result = open_sealed(kept, best, bugs)
    learn = t.y.copy()
    if best.get("reviewed"):
        learn = np.array([kept.reviews.get(int(q), v) for q, v in zip(t.row, learn)])
    kept.final = Model(best, k, t.codes, fair, kept.rules).fit(t.X.iloc[at], learn[at])
    points = {
        "x": [round(float(v), 4) for v in kept.oof.max(1)], "row": [int(t.row[i]) + 1 for i in work], "y": y.tolist(), "guess": guess_of.tolist(), "cause": [str(c) if m else "" for c, m in zip(cause, mistakes)], "doubt": [round(float(v), 6) for v in kept.doubt],
    }  # fmt: skip
    return {
        "target": setup["target"], "classes": t.classes, "counts": np.bincount(t.y[at], minlength=k).tolist(), "rows": len(at), "work": len(work), "sealed_rows": len(sealed), "columns": list(X.columns), "fair": fair, "family": setup["family"], "guess": guess, "score": now, "mistakes": int(mistakes.sum()),
        "each": each, "confusion": np.bincount(y * k + guess_of, minlength=k * k).tolist(), "wall": {"kind": wall, "shared": shared, "kinds": kinds, "curve": curve, "double": double, "sizes": sizes, "spread": spread}, "causes": causes, "bugs": bugs, "fixes": done, "steps": steps,
        "recipe": best, "recipe_text": describe_recipe(best, t.codes), "left": left, "sealed": result, "points": points, "notes": t.notes, "codes": t.codes, "opened": 1,
    }, kept  # fmt: skip


def remaining(k: Kept, p: np.ndarray) -> list[dict]:
    """The search for weak spots again, now with the chances of the repaired model."""
    X, y = k.table.X.iloc[k.work].reset_index(drop=True), k.table.y[k.work]
    out, k.blind = [], []
    for rule, m in segments.find(X, 1 - hits(p, y), 1 - p.max(2).mean(0), k.table.codes, most=4):
        blind = m["error"] > 1.2 * m["expected"]
        out.append({"title": rule.say(), "numbers": m, "blind": blind})
        if blind:
            k.blind.append(rule)
    return out


def open_sealed(k: Kept, r: dict, bugs: list[dict]) -> dict:
    """Old and new model on the rows that nobody has looked at."""
    t, w, s = k.table, k.work, k.sealed
    X, y = t.X.iloc[s], t.y[s]
    learn = t.y[w].copy()
    if r.get("reviewed"):
        learn = np.array([k.reviews.get(int(q), v) for q, v in zip(t.row[w], learn)])
    old = Model({"family": k.setup["family"]}, k.k, t.codes, k.fair).fit(t.X.iloc[w], t.y[w]).chance(X)
    same = BASE | r == BASE | {"family": k.setup["family"]}
    new = old if same else Model(r, k.k, t.codes, k.fair, k.rules).fit(t.X.iloc[w], learn).chance(X)
    a, b = hits(old, y), hits(new, y)
    g = against(a, b, y, k.k, k.fair)
    fixed, broke = int(((a == 0) & (b == 1)).sum()), int(((a == 1) & (b == 0)).sum())
    groups = {}
    for q in bugs:
        h = k.rules[q["id"]].hits(X) if q["id"] in k.rules else y == q["class"] if q["kind"] == "class" else None
        if q["kind"] == "code":
            h = np.logical_or.reduce([(X[c] == v).to_numpy() for c, v in t.codes.items()])
        if q["kind"] == "gap":
            h = X.isna().to_numpy().any(1)
        if h is not None and h.sum() >= 10:
            m = segments.measure(h, 1 - a, 1 - old.max(1))
            groups[q["id"]] = {"rows": int(h.sum()), "before": float(1 - a[h].mean()), "after": float(1 - b[h].mean()), "rest": m["rest"], "confirmed": m["p"] < 0.05}
    sure = np.argsort(-new.max(1), kind="stable")
    keep = [{"share": q, "right": float(b[sure[: max(1, int(q * len(y)))]].mean())} for q in (1.0, 0.95, 0.9, 0.85, 0.8, 0.7, 0.6, 0.5)]
    return {
        "rows": len(y), "before": score_of(a, y, k.k, k.fair), "after": score_of(b, y, k.k, k.fair), "gain": g, "repaired": fixed, "broken": broke, "p": float(binomtest(fixed, fixed + broke).pvalue) if fixed + broke else 1.0, "same": same,
        "groups": groups, "each_before": [float(a[y == c].mean()) for c in range(k.k)], "each_after": [float(b[y == c].mean()) for c in range(k.k)], "keep": keep,
    }  # fmt: skip


def try_recipe(k: Kept, r: dict) -> dict:
    """An experiment of the user, judged like the fixes: on the work rows, never on the sealed ones."""
    y = k.table.y[k.work]
    base = hits(cross(k, {"family": k.setup["family"]})[0], y)
    h = hits(cross(k, r)[0], y)
    return {"score": score_of(h, y, k.k, k.fair), "gain": against(base, h, y, k.k, k.fair), "recipe": describe_recipe(r, k.table.codes)}


def explain(k: Kept, i: int) -> dict:
    """One work row: what pushed the model to its answer, and which rows look most like it."""
    x = k.table.X.iloc[[k.work[i]]]
    m = k.fold_models[k.which_fold[i]]  # the model that did not see this row
    p = m.chance(x)[0]
    g, y = int(k.oof[i].argmax()), int(k.table.y[k.work[i]])
    r = np.random.default_rng(i)
    other = k.table.X.iloc[r.choice(k.work, min(60, len(k.work)), replace=False)]
    push = []
    for c in x:
        many = pd.concat([x] * len(other), ignore_index=True)
        many[c] = other[c].to_numpy()
        push.append({"name": c, "value": None if pd.isna(x[c].iloc[0]) else x[c].iloc[0], "push": float(p[g] - m.chance(many)[:, g].mean())})
    push.sort(key=lambda q: -abs(q["push"]))
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        dist, idx = k.near.kneighbors(k.near_cols.turn(x, scaled=True), n_neighbors=8)
    like = [{"row": int(k.table.row[k.work[j]]) + 1, "answer": k.table.classes[int(k.table.y[k.work[j]])], "distance": float(q), "values": {c: None if pd.isna(v) else v for c, v in k.table.X.iloc[k.work[j]].items()}} for q, j in zip(dist[0], idx[0]) if j != i][:6]
    return {"row": int(k.table.row[k.work[i]]) + 1, "chances": k.oof[i].round(4).tolist(), "guess": g, "truth": y, "push": push[:8], "like": like, "rules": [q for q, ru in k.rules.items() if ru.hits(x)[0]]}


def predict(k: Kept, d: pd.DataFrame) -> pd.DataFrame:
    """New rows: the answer of the repaired model, and a warning where it is known to be weak."""
    gone = [c for c in k.table.X if c not in d]
    if gone:
        raise DataError(f"The column “{gone[0]}” is missing. The file needs the same columns as the first one.")
    X = d[list(k.table.X.columns)].copy()
    for c in X:
        if is_text(k.table.X[c]):
            X[c] = X[c].map(show, na_action="ignore").astype(object)
        else:
            X[c] = pd.to_numeric(X[c], errors="coerce").astype(float)
    p = k.final.chance(X)
    top = np.sort(p, 1)
    far = k.near.kneighbors(k.near_cols.turn(X, scaled=True), n_neighbors=5)[0].mean(1)
    why = [[] for _ in range(len(X))]
    for i in np.flatnonzero(top[:, -1] - top[:, -2] < 0.2):
        why[i].append("close call")
    for i in np.flatnonzero(far > k.far):
        why[i].append("unusual row")
    for ru in k.blind:
        for i in np.flatnonzero(ru.hits(X)):
            why[i].append(f"weak spot: {ru.say()}")
    out = pd.DataFrame({"answer": [k.table.classes[c] for c in p.argmax(1)], "sure": p.max(1).round(4), "warning": ["; ".join(w) for w in why]})
    return pd.concat([out, d.reset_index(drop=True).rename(columns={c: f"{c} (file)" for c in d if c in out})], axis=1)
