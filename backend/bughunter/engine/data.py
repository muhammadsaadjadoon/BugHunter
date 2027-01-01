"""Reading the user's table, and finding codes that stand for a missing value."""

from __future__ import annotations

import io
import re
import warnings
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np
import pandas as pd

from ..config import MAX_COLUMNS, MAX_ROWS


class DataError(ValueError):
    """A problem the user can fix. The message is shown as it is."""


def read_table(name: str, raw: bytes) -> pd.DataFrame:
    if not raw.strip():
        raise DataError("The file is empty.")
    ext = Path(name).suffix.lower()
    try:
        if ext in {".parquet", ".pq"}:
            d = pd.read_parquet(io.BytesIO(raw))
        elif ext in {".xlsx", ".xlsm"}:
            d = pd.read_excel(io.BytesIO(raw))
        elif ext in {".csv", ".tsv", ".txt", ""}:
            d = _read_text(raw)
        else:
            raise DataError(f"Files of type {ext} are not supported. Use CSV, Excel (.xlsx) or Parquet.")
    except DataError:
        raise
    except Exception as e:
        raise DataError("This file could not be read as a table. Open it, save it again as CSV with one header row, and retry.") from e
    return tidy(d)


def _read_text(raw: bytes) -> pd.DataFrame:
    if b"\x00" in raw[:4096]:
        raise DataError("This does not look like a CSV file. Export your table as CSV and try again.")
    try:
        text = raw.decode("utf-8-sig")
    except UnicodeDecodeError:
        text = raw.decode("cp1252", errors="replace")
    head = re.sub(r'"[^"]*"', "", text.split("\n", 1)[0])
    return pd.read_csv(io.StringIO(text), sep=max(",;\t|", key=head.count), low_memory=False)


def tidy(d: pd.DataFrame, least: int = 1) -> pd.DataFrame:
    d = d.copy()
    d.columns = [str(c).strip() or f"column_{i + 1}" for i, c in enumerate(d.columns)]
    twice = d.columns[d.columns.duplicated()]
    if len(twice):
        raise DataError(f"Two columns have the same name: {twice[0]}. Rename one of them.")
    d = d.dropna(axis=0, how="all").reset_index(drop=True)
    if d.shape[1] > MAX_COLUMNS:
        raise DataError(f"The file has {d.shape[1]} columns. The limit is {MAX_COLUMNS}.")
    if len(d) > MAX_ROWS:
        raise DataError(f"The file has {len(d):,} rows. The limit is {MAX_ROWS:,}. Keep the newest rows.")
    if len(d) < least:
        raise DataError("The file has no rows.")
    for c in d.columns:
        s = d[c]
        if isinstance(s.dtype, pd.DatetimeTZDtype):
            d[c] = s.dt.tz_convert("UTC").dt.tz_localize(None)
        elif pd.api.types.is_datetime64_any_dtype(s):
            pass
        elif pd.api.types.is_bool_dtype(s):
            d[c] = s.astype(object).map(lambda v: None if pd.isna(v) else str(v))
        elif pd.api.types.is_numeric_dtype(s):
            d[c] = s.astype("float64").replace([np.inf, -np.inf], np.nan)
        else:
            d[c] = s.astype(object).map(lambda v: None if pd.isna(v) else str(v).strip())
    return d


def is_text(s: pd.Series) -> bool:
    return not (pd.api.types.is_numeric_dtype(s) or pd.api.types.is_datetime64_any_dtype(s))


def to_time(s: pd.Series) -> pd.Series:
    if pd.api.types.is_datetime64_any_dtype(s):
        return s
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        return pd.to_datetime(s, errors="coerce", format="mixed", dayfirst=_day_first(s), utc=True).dt.tz_localize(None)


def _day_first(s: pd.Series) -> bool:
    """03.04.2025 or 03/04/2025: a number above 12 shows where the day is. If none helps, dots mean day first."""
    part = s.dropna().astype(str).str.extract(r"^\s*(\d{1,2})([./-])(\d{1,2})[./-]\d{2,4}").dropna()
    if part.empty:
        return False
    first, second = part[0].astype(int).max(), part[2].astype(int).max()
    return first > 12 if max(first, second) > 12 else bool((part[1] == ".").any())


def looks_like_time(s: pd.Series) -> bool:
    if pd.api.types.is_datetime64_any_dtype(s):
        return True
    if not is_text(s) or s.nunique() < 10:
        return False
    head = s.dropna().head(200).astype(str)
    return bool(head.str.contains(r"\d{1,4}[-/.]\d{1,2}[-/.]\d{1,4}").mean() > 0.9 and to_time(head).notna().mean() > 0.95)


def show(v: object) -> str:
    return str(int(v)) if isinstance(v, float) and v.is_integer() else str(v)


CLASSES = 12  # most different outcomes of a class target
WORDS = re.compile(r"target|label|^y$|outcome|result|class|kind|type|species|category|variety|group|digit|subscri|default|churn|fraud|quality|grade|fail|status|run_time|late", re.I)


def _like_a_label(c: dict, cols: list[dict]) -> float:
    """How much a column looks like the name of a class. Texts do, pixels do not."""
    few = min((v["count"] for v in c["values"]), default=0)
    return 4 * (c["kind"] == "text") + 3 * bool(WORDS.search(c["name"])) - 6 * (c["task"] != "number" and few < 10) - 2 * (c["task"] == "number") - 4 * bool(re.search(r"\d$", c["name"])) + (c is cols[0] or c is cols[-1])


def describe(d: pd.DataFrame) -> dict:
    """What the setup page needs: columns, the likely target, and the first rows."""
    cols = []
    for c in d.columns:
        s = d[c]
        u = int(s.nunique())
        kind = "date" if looks_like_time(s) else "text" if is_text(s) else "number"
        values = []
        if 2 <= u <= CLASSES and kind != "date":
            vc = s.value_counts()
            values = [{"value": show(k), "count": int(v), "share": v / max(1, int(vc.sum()))} for k, v in vc.items()]
        cols.append({"name": c, "kind": kind, "unique": u, "missing": float(s.isna().mean()), "values": values, "task": task_of(s)})
    target = max((c for c in cols if c["task"]), key=lambda c: _like_a_label(c, cols), default={"name": None})["name"]
    preview = [[None if pd.isna(v) else (v.strftime("%Y-%m-%d") if isinstance(v, pd.Timestamp) else show(v)) for v in row] for row in d.head(6).itertuples(index=False)]
    return {"rows": len(d), "columns": cols, "preview": preview, "suggested": {"target": target}}


def task_of(s: pd.Series) -> str | None:
    """What can be predicted: two outcomes, several classes, or a number as high or low."""
    u = s.nunique()
    if u < 2 or looks_like_time(s):
        return None
    if u == 2:
        return "binary"
    if is_text(s):
        return "classes" if u <= CLASSES else None
    return "number" if u > CLASSES else "classes"


def is_counter(s: pd.Series) -> bool:
    """A column that only numbers the rows. It must be seen in the whole table, because a part of it has gaps."""
    return not is_text(s) and pd.api.types.is_numeric_dtype(s) and s.nunique() == len(s) and bool(np.allclose(np.diff(np.sort(s.to_numpy(float))), 1))


@dataclass
class Table:
    X: pd.DataFrame
    y: np.ndarray  # number of the class
    classes: list[str]
    row: np.ndarray  # position in the user's file
    codes: dict[str, float]  # numbers that seem to stand for "missing", such as 999
    notes: list[str] = field(default_factory=list)


def find_codes(X: pd.DataFrame) -> dict[str, float]:
    """A number that comes often and lies far away from all others is a code, not a measurement."""
    out = {}
    for c in X:
        if is_text(X[c]):
            continue
        v = X[c].dropna().to_numpy(float)
        if len(v) < 50 or len(np.unique(v)) < 5:
            continue
        for q in (v.max(), v.min()):
            rest = v[v != q]
            looks = float(q).is_integer() and (re.fullmatch(r"-?9{2,}|-1|-?8{2,}", str(int(q))) is not None)
            if looks and 0.005 <= np.mean(v == q) < 0.8 and abs(q - (rest.max() if q > rest.max() else rest.min())) > 0.5 * (rest.max() - rest.min()):
                out[c] = float(q)
        if c not in out and v.min() == -1 and np.mean(v == -1) >= 0.005 and v[v != -1].min() >= 0:
            out[c] = -1.0
    return out


def table(d: pd.DataFrame, target: str, leave: list[str] = ()) -> Table:
    if target not in d:
        raise DataError("The column to predict is not in this file.")
    task = task_of(d[target])
    if not task:
        raise DataError(f"“{target}” cannot be predicted here. Choose a number, or a column with 2 to {CLASSES} different values.")
    notes, known = [], d[target].notna()
    if (~known).any():
        notes.append(f"{int((~known).sum()):,} rows without a value in “{target}” were left out.")
        d = d[known]
    if task == "number":
        v = d[target].to_numpy(float)
        cut = float(np.median(v))
        say = f"{cut:,.4g}" if abs(cut) < 10000 else f"{cut:,.0f}"
        y, classes = (v > cut).astype(np.int64), [f"up to {say}", f"above {say}"]
        notes.append(f"“{target}” is a number. The model predicts if it is above {say}, the middle of all rows.")
    else:
        label = d[target].map(show)
        classes = sorted(label.unique(), key=lambda q: (not q.replace(".", "").isdigit(), float(q) if q.replace(".", "", 1).isdigit() else 0, q))
        y = label.map({c: i for i, c in enumerate(classes)}).to_numpy(np.int64)
    small = np.bincount(y, minlength=len(classes))
    if small.min() < 20:
        raise DataError(f"“{classes[int(small.argmin())]}” has only {small.min()} rows in “{target}”. Every outcome needs at least 20 rows.")
    X = d.drop(columns=[c for c in {target, *leave} if c in d])
    for c in X.columns:
        s = X[c]
        why = "only one value" if s.nunique() < 2 else "a row number" if is_counter(s) else "a date" if looks_like_time(s) else "almost every row has its own text" if is_text(s) and s.nunique() > max(50, 0.5 * len(s)) else None
        if why:
            X = X.drop(columns=c)
            notes.append(f"“{c}” is not used: {why}.")
    if not X.shape[1]:
        raise DataError("No column is left that the model could learn from.")
    return Table(X.reset_index(drop=True), y, classes, d.index.to_numpy(), find_codes(X), notes)
