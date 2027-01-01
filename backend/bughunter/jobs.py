"""Projects run in the background. Files stay in the storage folder and are removed with their project."""

from __future__ import annotations

import datetime as dt
import logging
import secrets
from concurrent.futures import ThreadPoolExecutor
from functools import lru_cache
from pathlib import Path

import joblib
import pandas as pd
from sqlalchemy import delete, select, update
from sqlalchemy.orm.exc import StaleDataError

from .config import GUEST_DAYS, STORAGE
from .db import Batch, Dataset, Login, Notice, Project, Review, SessionLocal, Trial, User, now
from .engine.data import DataError, table, tidy
from .engine.study import Kept, run, try_recipe
from .engine.study import Stopped as HuntStopped

log = logging.getLogger("bughunter")
FILES = STORAGE / "files"
FILES.mkdir(parents=True, exist_ok=True)
_pool: ThreadPoolExecutor | None = None


LIVE: dict[str, list[dict]] = {}  # what running projects have measured so far, for the live page
_stop: set[str] = set()


class Stopped(Exception):
    """The project was deleted while it was running."""


def stop(project_id: str) -> None:
    _stop.add(project_id)


def open_pool() -> None:
    global _pool
    _pool = ThreadPoolExecutor(max_workers=1, thread_name_prefix="project")


def close_pool() -> None:
    if _pool:
        _pool.shutdown(wait=False, cancel_futures=True)


def new_id() -> str:
    return secrets.token_hex(8)


def file_of(dataset_id: str) -> Path:
    return FILES / f"{dataset_id}.parquet"


def model_of(project_id: str) -> Path:
    return FILES / f"{project_id}.model"


def rows_of(name: str) -> Path:
    return FILES / f"{name}.rows"


def load(dataset_id: str) -> pd.DataFrame:
    f = file_of(dataset_id)
    if not f.exists():
        raise DataError("The file behind this project is gone. Upload it again.")
    return tidy(pd.read_parquet(f))


@lru_cache(maxsize=4)
def _kept(path: str, stamp: float) -> Kept:
    return joblib.load(path)  # only files that this app wrote itself


def kept(project_id: str) -> Kept:
    f = model_of(project_id)
    if not f.exists():
        raise DataError("The model of this project is gone. Start the hunt again.")
    try:
        return _kept(str(f), f.stat().st_mtime)
    except Exception as e:  # made by another version of scikit-learn
        raise DataError("The stored model does not fit the installed packages. Start the hunt again.") from e


def store(project_id: str, k: Kept) -> None:
    part = model_of(project_id).with_suffix(".part")
    joblib.dump(k, part, compress=3)
    part.replace(model_of(project_id))


def start(project_id: str) -> None:
    assert _pool, "the server has not started"
    _pool.submit(_run, project_id)


def _reviews(db, project_id: str) -> dict[int, str]:
    return dict(db.execute(select(Review.row, Review.answer).where(Review.project_id == project_id)).all())


def _run(project_id: str) -> None:
    def save(**values) -> None:
        with SessionLocal() as db:
            if not db.execute(update(Project).where(Project.id == project_id).values(**values)).rowcount:
                raise Stopped
            db.commit()

    try:
        with SessionLocal() as db:
            a = db.get(Project, project_id)
            if not a:
                return
            dataset_id, s, words = a.dataset_id, a.setup, _reviews(db, project_id)
        LIVE[project_id] = []
        d = load(dataset_id)
        classes = table(d, s["target"], s["leave"]).classes
        fixed = {row: classes.index(v) for row, v in words.items() if v in classes}
        r, k = run(d, s, lambda p, text: save(progress=p, step=text), LIVE[project_id].append, lambda: project_id in _stop, fixed)
        store(project_id, k)
        with SessionLocal() as db:
            db.execute(delete(Trial).where(Trial.project_id == project_id))  # they belong to the earlier run
            db.commit()
        save(status="done", progress=100, step="Finished", result=r, summary=summary_of(r))
        n, g = len(r["bugs"]), r["sealed"]
        tell(project_id, "done", f"{n} bugs found. On the sealed rows, {g['before']:.1%} were right before and {g['after']:.1%} after the fixes.")
    except Stopped:
        pass
    except HuntStopped:
        _fail(project_id, "You stopped this hunt. Start it again when you are ready.", quiet=True)
    except DataError as e:
        _fail(project_id, str(e)[:300])
    except Exception:
        log.exception("Project %s failed", project_id)
        _fail(project_id, "Something in this file could not be processed. Check the columns, then start again.")
    finally:
        LIVE.pop(project_id, None)
        _stop.discard(project_id)


def summary_of(r: dict) -> dict:
    return {"target": r["target"], "rows": r["rows"], "bugs": len(r["bugs"]), "before": r["sealed"]["before"], "after": r["sealed"]["after"], "gain": r["sealed"]["gain"], "wall": r["wall"]["kind"], "guess": r["guess"], "recipe": r["recipe_text"]}


def start_trial(trial_id: int) -> None:
    assert _pool, "the server has not started"
    _pool.submit(_trial, trial_id)


def _trial(trial_id: int) -> None:
    with SessionLocal() as db:
        t = db.get(Trial, trial_id)
        if not t:
            return
        try:
            k = kept(t.project_id)
            k.reviews = {row: k.table.classes.index(v) for row, v in _reviews(db, t.project_id).items() if v in k.table.classes}
            t.result, t.status = try_recipe(k, t.recipe), "done"
        except Exception:
            log.exception("Trial %s failed", trial_id)
            t.status = "failed"
        try:
            db.commit()
        except StaleDataError:  # deleted in the meantime
            db.rollback()


def tell(project_id: str, kind: str, text: str) -> None:
    with SessionLocal() as db:
        a = db.get(Project, project_id)
        if a:
            db.add(Notice(user_id=a.user_id, project_id=a.id, kind=kind, text=text[:300]))
            db.commit()


def _fail(project_id: str, text: str, quiet: bool = False) -> None:
    with SessionLocal() as db:
        db.execute(update(Project).where(Project.id == project_id).values(status="failed", step=text))
        db.commit()
    if not quiet:
        tell(project_id, "failed", text)


def drop_dataset(dataset_id: str) -> None:
    file_of(dataset_id).unlink(missing_ok=True)


def drop_model(project_id: str) -> None:
    """Removes the model and everything it has scored. Call this before the project leaves the database."""
    with SessionLocal() as db:
        for name in db.scalars(select(Batch.file).where(Batch.project_id == project_id)):
            rows_of(name).unlink(missing_ok=True)
    model_of(project_id).unlink(missing_ok=True)


def tidy_up() -> None:
    """On start: close interrupted runs, remove old guests, expired logins and unused files."""
    with SessionLocal() as db:
        db.execute(update(Trial).where(Trial.status == "running").values(status="failed"))
        db.execute(update(Project).where(Project.status == "running").values(status="failed", step="The server stopped during this run. Start it again."))
        db.execute(delete(Login).where(Login.expires < now()))
        db.execute(delete(User).where(User.is_guest, User.created < now() - dt.timedelta(days=GUEST_DAYS)))
        db.execute(delete(Dataset).where(Dataset.id.not_in(select(Project.dataset_id)), Dataset.created < now() - dt.timedelta(days=1)))
        db.commit()
        known = {*(f"{i}.parquet" for i in db.scalars(select(Dataset.id))), *(f"{i}.model" for i in db.scalars(select(Project.id))), *(f"{i}.rows" for i in db.scalars(select(Batch.file)))}
    for f in FILES.iterdir():
        if f.suffix in {".parquet", ".model", ".rows"} and f.name not in known:
            f.unlink(missing_ok=True)
