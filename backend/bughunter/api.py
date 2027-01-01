"""HTTP API and hosting for the web app."""

from __future__ import annotations

import base64
import binascii
import re
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Annotated, Literal

import pandas as pd
from fastapi import Depends, FastAPI, File, HTTPException, Request, Response, UploadFile
from fastapi.responses import FileResponse, JSONResponse, PlainTextResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, EmailStr, Field, field_validator
from sqlalchemy import func, select, update
from sqlalchemy.orm.attributes import flag_modified

from . import __version__, jobs
from .config import FRONTEND_DIST, MAX_UPLOAD_MB, SAMPLES
from .db import Batch, Dataset, Login, Notice, Project, Review, Ticket, Trial, User
from .engine.data import DataError, describe, read_table, table, tidy
from .engine.models import Model
from .engine.study import cross, describe_recipe, explain, open_sealed, predict, remaining
from .security import Db, KeyUser, Me, check_password, cleared, failed, hash_password, new_key, optional_user, same_site, sign_in, sign_out, slow_down

SAMPLE_INFO = {
    "jobs": {"title": "Computer jobs", "about": "How long will a job run?", "text": "Jobs on a shared high-performance computer, four classes of time.", "rows": 4_331, "source": "Real, modeldata"},
    "credit": {"title": "Credit", "about": "Will the loan be paid back?", "text": "Customers who bought something on credit. Some incomes are missing.", "rows": 4_454, "source": "Real, modeldata"},
    "telecom": {"title": "Telecom", "about": "Will the customer leave?", "text": "Contracts of a phone company. Almost every model stops at 80%.", "rows": 7_043, "source": "From IBM, modeldata"},
    "parcels": {"title": "Parcels", "about": "Will the parcel be late?", "text": "Four bugs are hidden in here. They show if the hunt works.", "rows": 7_000, "source": "Invented"},
}  # fmt: skip
Sample = Literal["jobs", "credit", "telecom", "parcels"]


@asynccontextmanager
async def lifespan(_: FastAPI):
    jobs.tidy_up()
    jobs.open_pool()
    yield
    jobs.close_pool()


app = FastAPI(title="BugHunter API", version=__version__, lifespan=lifespan, dependencies=[Depends(same_site)])


@app.exception_handler(DataError)
def data_error(_: Request, e: DataError) -> JSONResponse:
    return JSONResponse({"detail": str(e)}, 422)


# Accounts ------------------------------------------------------------------

Name = Annotated[str, Field(min_length=1, max_length=80)]
Password = Annotated[str, Field(min_length=8, max_length=200)]


class Clean(BaseModel):
    @field_validator("name", "role", mode="before", check_fields=False)
    @classmethod
    def trim(cls, v: object) -> object:
        return v.strip() if isinstance(v, str) else v


class Register(Clean):
    name: Name
    email: EmailStr
    password: Password


class SignIn(BaseModel):
    email: Annotated[str, Field(max_length=254)]
    password: Annotated[str, Field(max_length=200)]


class ProfileChange(Clean):
    name: Name | None = None
    role: Annotated[str, Field(max_length=80)] | None = None
    avatar: Annotated[str, Field(max_length=700_000)] | None = None


class PasswordChange(BaseModel):
    current: Annotated[str, Field(max_length=200)]
    new: Password


class Confirm(BaseModel):
    password: Annotated[str, Field(max_length=200)] = ""


def me_view(u: User) -> dict:
    return {"id": u.id, "name": u.name, "email": u.email, "role": u.role, "avatar": u.avatar, "guest": u.is_guest, "key": u.key_end, "since": u.created.isoformat() + "Z"}


@app.get("/api/me")
def me(user: Annotated[User | None, Depends(optional_user)]) -> dict:
    return {"user": me_view(user) if user else None}


@app.post("/api/auth/register", status_code=201)
def register(body: Register, response: Response, db: Db, user: Annotated[User | None, Depends(optional_user)]) -> dict:
    """Create an account. A guest keeps their work: the guest becomes the account."""
    email = body.email.lower()
    if db.scalar(select(User.id).where(User.email == email)):
        raise HTTPException(409, "An account with this email already exists. Sign in instead.")
    if user and user.is_guest:
        user.name, user.email, user.password, user.is_guest = body.name, email, hash_password(body.password), False
        db.commit()
        return {"user": me_view(user)}
    user = User(name=body.name, email=email, password=hash_password(body.password))
    db.add(user)
    db.commit()
    sign_in(db, user, response)
    return {"user": me_view(user)}


@app.post("/api/auth/login")
def login(body: SignIn, response: Response, db: Db) -> dict:
    email = body.email.strip().lower()
    slow_down(email)
    user = db.scalar(select(User).where(User.email == email))
    if not check_password(body.password, user.password if user else None):
        failed(email)
        raise HTTPException(401, "Email or password is not correct.")
    cleared(email)
    sign_in(db, user, response)
    return {"user": me_view(user)}


@app.post("/api/auth/guest", status_code=201)
def guest(response: Response, db: Db) -> dict:
    user = User(name="Guest", is_guest=True)
    db.add(user)
    db.commit()
    sign_in(db, user, response)
    return {"user": me_view(user)}


@app.post("/api/auth/logout", status_code=204)
def logout(request: Request, response: Response, db: Db) -> None:
    sign_out(db, request, response)


@app.patch("/api/me")
def change_profile(body: ProfileChange, user: Me, db: Db) -> dict:
    if body.name is not None:
        user.name = body.name
    if body.role is not None:
        user.role = body.role
    if body.avatar is not None:
        user.avatar = _picture(body.avatar) if body.avatar else None
    db.commit()
    return {"user": me_view(user)}


def _picture(url: str) -> str:
    m = re.fullmatch(r"data:image/(png|jpeg|webp);base64,([A-Za-z0-9+/=]+)", url)
    try:
        raw = base64.b64decode(m[2], validate=True) if m else b""
    except binascii.Error:
        raw = b""
    start = {b"\x89PNG": "png", b"\xff\xd8\xff": "jpeg", b"RIFF": "webp"}
    if not m or not any(raw.startswith(k) and v == m[1] for k, v in start.items()):
        raise HTTPException(422, "Choose a PNG, JPG or WebP picture.")
    return url


@app.post("/api/me/password", status_code=204)
def change_password(body: PasswordChange, user: Me, db: Db, request: Request, response: Response) -> None:
    """Change the password and sign out every other device."""
    key = f"password:{user.id}"
    slow_down(key)
    if not check_password(body.current, user.password):
        failed(key)
        raise HTTPException(422, "The current password is not correct.")
    user.password = hash_password(body.new)
    db.query(Login).filter(Login.user_id == user.id).delete()
    db.commit()
    sign_in(db, user, response)


@app.post("/api/me/delete", status_code=204)
def delete_account(body: Confirm, user: Me, db: Db, response: Response) -> None:
    key = f"password:{user.id}"
    slow_down(key)
    if not user.is_guest and not check_password(body.password, user.password):
        failed(key)
        raise HTTPException(422, "The password is not correct.")
    for d in db.scalars(select(Dataset.id).where(Dataset.user_id == user.id)):
        jobs.drop_dataset(d)
    for p in db.scalars(select(Project.id).where(Project.user_id == user.id)):
        jobs.drop_model(p)
    db.delete(user)
    db.commit()
    response.delete_cookie("bughunter_session", path="/")


@app.post("/api/me/key")
def make_key(user: Me, db: Db) -> dict:
    """The key is shown once. Only its hash is stored, and an older key stops working."""
    key, user.key_hash = new_key()
    user.key_end = key[-4:]
    db.commit()
    return {"key": key, "user": me_view(user)}


@app.delete("/api/me/key")
def drop_key(user: Me, db: Db) -> dict:
    user.key_hash = user.key_end = None
    db.commit()
    return {"user": me_view(user)}


# Data ----------------------------------------------------------------------


def _upload(file: UploadFile) -> tuple[str, bytes]:
    raw = file.file.read(MAX_UPLOAD_MB * 1024 * 1024 + 1)
    if len(raw) > MAX_UPLOAD_MB * 1024 * 1024:
        raise HTTPException(413, f"The file is larger than {MAX_UPLOAD_MB} MB. Keep the newest rows.")
    return Path(file.filename or "data.csv").name[:200], raw


def _store(db: Db, user: User, name: str, d: pd.DataFrame) -> dict:
    if len(d) < 300:
        raise DataError(f"The file has {len(d)} rows. At least 300 are needed.")
    info = describe(d)
    row = Dataset(id=jobs.new_id(), user_id=user.id, name=name, rows=len(d), info=info)
    d.to_parquet(jobs.file_of(row.id), index=False)
    db.add(row)
    db.commit()
    return {"id": row.id, "name": row.name, **info}


@app.get("/api/samples")
def samples() -> list[dict]:
    return [{"id": k, **v} for k, v in SAMPLE_INFO.items()]


@app.post("/api/datasets/sample/{name}", status_code=201)
def use_sample(name: Sample, user: Me, db: Db) -> dict:
    return _store(db, user, f"{name}.parquet", tidy(pd.read_parquet(SAMPLES / f"{name}.parquet")))


@app.post("/api/datasets", status_code=201)
def upload(file: Annotated[UploadFile, File()], user: Me, db: Db) -> dict:
    name, raw = _upload(file)
    return _store(db, user, name, read_table(name, raw))


# Projects ------------------------------------------------------------------


class Setup(BaseModel):
    target: str
    leave: Annotated[list[str], Field(max_length=3000)] = []
    family: Literal["line", "forest", "boost"] = "line"
    score: Literal["right", "fair"] = "right"
    size: Literal["quick", "normal", "thorough"] = "normal"


class NewProject(Setup, Clean):
    dataset_id: str
    name: Annotated[str, Field(min_length=1, max_length=120)]


class Rename(Clean):
    name: Annotated[str, Field(min_length=1, max_length=120)]


def _own(db: Db, user: User, project_id: str) -> Project:
    a = db.get(Project, project_id)
    if not a or a.user_id != user.id:
        raise HTTPException(404, "This project does not exist.")
    return a


def _done(db: Db, user: User, project_id: str) -> Project:
    a = _own(db, user, project_id)
    if a.status != "done":
        raise HTTPException(409, "This hunt is not finished.")
    return a


def _card(a: Project, file: str, closed: int) -> dict:
    return {"id": a.id, "name": a.name, "file": file, "status": a.status, "progress": a.progress, "step": a.step, "summary": a.summary, "target": a.setup["target"], "closed": closed, "created": a.created.isoformat() + "Z"}


def _closed(db: Db) -> dict[str, int]:
    return dict(db.execute(select(Ticket.project_id, func.count()).where(Ticket.state.in_(["fixed", "accepted"])).group_by(Ticket.project_id)).all())


def _one(db: Db, a: Project) -> dict:
    return _card(a, db.get(Dataset, a.dataset_id).name, _closed(db).get(a.id, 0)) | {"setup": a.setup}


@app.post("/api/projects", status_code=201)
def new_project(body: NewProject, user: Me, db: Db) -> dict:
    d = db.get(Dataset, body.dataset_id)
    if not d or d.user_id != user.id:
        raise HTTPException(404, "Upload the file again. It is no longer here.")
    table(jobs.load(d.id), body.target, body.leave)  # problems are reported at once, before the long run starts
    a = Project(id=jobs.new_id(), user_id=user.id, dataset_id=d.id, name=body.name, setup=body.model_dump(exclude={"dataset_id", "name"}))
    db.add(a)
    db.commit()
    jobs.start(a.id)
    return _one(db, a)


def _all(db: Db, user: User) -> list[dict]:
    closed = _closed(db)
    found = db.execute(select(Project, Dataset.name).join(Dataset, Dataset.id == Project.dataset_id).where(Project.user_id == user.id).order_by(Project.created.desc())).all()
    return [_card(a, f, closed.get(a.id, 0)) for a, f in found]


@app.get("/api/projects")
def projects(user: Me, db: Db) -> list[dict]:
    return _all(db, user)


@app.get("/api/projects/{project_id}")
def one_project(project_id: str, user: Me, db: Db) -> dict:
    a = _own(db, user, project_id)
    tickets = {t.bug: {"state": t.state, "note": t.note} for t in db.scalars(select(Ticket).where(Ticket.project_id == a.id))}
    reviews = {str(r.row + 1): r.answer for r in db.scalars(select(Review).where(Review.project_id == a.id))}
    return _one(db, a) | {"result": a.result if a.status == "done" else None, "tickets": tickets, "reviews": reviews}


@app.get("/api/projects/{project_id}/live")
def live(project_id: str, user: Me, db: Db, after: int = 0) -> dict:
    a = _own(db, user, project_id)
    return {"status": a.status, "progress": a.progress, "step": a.step, "events": jobs.LIVE.get(a.id, [])[max(0, after) :]}


@app.patch("/api/projects/{project_id}")
def rename_project(project_id: str, body: Rename, user: Me, db: Db) -> dict:
    a = _own(db, user, project_id)
    a.name = body.name
    db.commit()
    return _one(db, a)


@app.post("/api/projects/{project_id}/stop", status_code=204)
def stop_project(project_id: str, user: Me, db: Db) -> None:
    if _own(db, user, project_id).status == "running":
        jobs.stop(project_id)


@app.post("/api/projects/{project_id}/rerun")
def rerun(project_id: str, user: Me, db: Db) -> dict:
    """The hunt again, now with the answers that the user has corrected."""
    a = _own(db, user, project_id)
    if a.status == "running":
        raise HTTPException(409, "This hunt is already running.")
    a.status, a.progress, a.step = "running", 0, "Waiting to start"
    db.commit()
    jobs.start(a.id)
    return _one(db, a)


@app.delete("/api/projects/{project_id}", status_code=204)
def delete_project(project_id: str, user: Me, db: Db) -> None:
    a = _own(db, user, project_id)
    if a.status == "running":
        jobs.stop(project_id)
    dataset_id = a.dataset_id
    jobs.drop_model(project_id)
    db.delete(a)
    db.flush()
    if not db.scalar(select(func.count()).select_from(Project).where(Project.dataset_id == dataset_id)):
        db.delete(db.get(Dataset, dataset_id))
        jobs.drop_dataset(dataset_id)
    db.commit()


# Bugs, rows and corrections --------------------------------------------------


class TicketChange(BaseModel):
    state: Literal["open", "working", "fixed", "accepted"] | None = None
    note: Annotated[str, Field(max_length=2000)] | None = None


@app.put("/api/projects/{project_id}/tickets/{bug}", status_code=204)
def change_ticket(project_id: str, bug: str, body: TicketChange, user: Me, db: Db) -> None:
    a = _done(db, user, project_id)
    if bug not in {b["id"] for b in a.result["bugs"]}:
        raise HTTPException(404, "This bug does not exist.")
    t = db.get(Ticket, (a.id, bug)) or Ticket(project_id=a.id, bug=bug, state="open", note="")
    t.state, t.note = body.state or t.state, t.note if body.note is None else body.note
    db.add(t)
    db.commit()


def _clean(v: object) -> object:
    return None if pd.isna(v) else v


@app.get("/api/projects/{project_id}/rows")
def rows(project_id: str, user: Me, db: Db, cause: str = "", truth: int = -1, guess: int = -1, bug: str = "", sort: Literal["sure", "close", "doubt"] = "sure", skip: int = 0, take: int = 12) -> dict:
    """The mistakes of the first model on rows that it had not seen. Sealed rows are never listed."""
    a = _done(db, user, project_id)
    k, p = jobs.kept(a.id), a.result["points"]
    pick = [i for i in range(len(p["y"])) if p["guess"][i] != p["y"][i] and (not cause or p["cause"][i] == cause) and (truth < 0 or p["y"][i] == truth) and (guess < 0 or p["guess"][i] == guess)]
    X = k.table.X.iloc[k.work]
    if bug in k.rules:
        hit = k.rules[bug].hits(X)
        pick = [i for i in pick if hit[i]]
    key = "doubt" if sort == "doubt" else "x"
    pick.sort(key=lambda i: p[key][i], reverse=sort != "close")
    part = pick[max(0, skip) :][: min(max(1, take), 100)]
    names = a.result["classes"]
    return {"total": len(pick), "rows": [{"point": i, "row": p["row"][i], "truth": names[p["y"][i]], "guess": names[p["guess"][i]], "sure": p["x"][i], "cause": p["cause"][i], "doubt": p["doubt"][i], "values": {c: _clean(v) for c, v in X.iloc[i].items()}} for i in part]}


@app.get("/api/projects/{project_id}/row/{point}")
def one_row(project_id: str, point: int, user: Me, db: Db) -> dict:
    """Why did the model say this?"""
    a = _done(db, user, project_id)
    k = jobs.kept(a.id)
    if not 0 <= point < len(k.work):
        raise HTTPException(404, "This row does not exist.")
    return explain(k, point) | {"cause": a.result["points"]["cause"][point], "doubt": a.result["points"]["doubt"][point], "values": {c: _clean(v) for c, v in k.table.X.iloc[k.work[point]].items()}}


class ReviewBody(BaseModel):
    answer: Annotated[str, Field(max_length=300)] | None = None


@app.put("/api/projects/{project_id}/reviews/{row}", status_code=204)
def review(project_id: str, row: int, body: ReviewBody, user: Me, db: Db) -> None:
    """Keep or correct the answer of a row (row 1 is the first below the header). Without an answer the review is taken back."""
    a = _done(db, user, project_id)
    if row not in set(a.result["points"]["row"]):
        raise HTTPException(404, "This row does not exist.")
    old = db.get(Review, (a.id, row - 1))
    if body.answer is None:
        if old:
            db.delete(old)
    else:
        if body.answer not in a.result["classes"]:
            raise HTTPException(422, "This answer is not one of the classes.")
        if old:
            old.answer = body.answer
        else:
            db.add(Review(project_id=a.id, row=row - 1, answer=body.answer))
    db.commit()


def _file(text: str, name: str, kind: str) -> PlainTextResponse:
    safe = re.sub(r"[^A-Za-z0-9_.-]+", "_", name).strip("_") or "file"
    return PlainTextResponse(text, media_type=kind, headers={"Content-Disposition": f'attachment; filename="{safe}"'})


def _safe_cell(v: object) -> object:
    """Text that starts like a formula would be run by Excel. Negative numbers stay as they are."""
    return "'" + v if isinstance(v, str) and v.startswith(("=", "+", "-", "@")) and not re.fullmatch(r"[-+]?[0-9.]+(e[-+]?[0-9]+)?", v, re.I) else v


@app.get("/api/projects/{project_id}/corrected.csv")
def corrected_csv(project_id: str, user: Me, db: Db) -> PlainTextResponse:
    """The whole table with the corrected answers in an extra column."""
    a = _done(db, user, project_id)
    d = jobs.load(a.dataset_id)
    at = {r.row: r.answer for r in db.scalars(select(Review).where(Review.project_id == a.id))}
    name = f"{a.setup['target']} (checked)"
    d[name] = [at.get(i, v) for i, v in enumerate(d[a.setup["target"]].map(lambda v: v if isinstance(v, str) else None if pd.isna(v) else f"{v:g}"))]
    return _file(d.map(_safe_cell).to_csv(index=False), f"{a.name}_checked.csv", "text/csv; charset=utf-8")


@app.get("/api/projects/{project_id}/mistakes.csv")
def mistakes_csv(project_id: str, user: Me, db: Db) -> PlainTextResponse:
    a = _done(db, user, project_id)
    k, p, names = jobs.kept(a.id), a.result["points"], a.result["classes"]
    at = [i for i in range(len(p["y"])) if p["guess"][i] != p["y"][i]]
    d = k.table.X.iloc[k.work[at]].reset_index(drop=True)
    first = pd.DataFrame({"row": [p["row"][i] for i in at], "truth": [names[p["y"][i]] for i in at], "prediction": [names[p["guess"][i]] for i in at], "chance": [p["x"][i] for i in at], "cause": [p["cause"][i] for i in at]})
    return _file(pd.concat([first, d.rename(columns={c: f"{c} (file)" for c in d if c in first})], axis=1).map(_safe_cell).to_csv(index=False), f"{a.name}_mistakes.csv", "text/csv; charset=utf-8")


# Own experiments -------------------------------------------------------------


class Recipe(BaseModel):
    family: Literal["line", "forest", "boost", "joint"]
    size: Literal["simple", "normal", "deep"] = "normal"
    codes: bool = False
    missing: bool = False
    clean: bool = False
    balance: bool = False
    pairs: bool = False
    cut: bool = False
    reviewed: bool = False
    focus: Annotated[list[str], Field(max_length=10)] = []


def _trial(t: Trial, codes: dict) -> dict:
    return {"id": t.id, "recipe": t.recipe, "text": describe_recipe(t.recipe, codes), "status": t.status, "result": t.result, "sealed": t.sealed, "created": t.created.isoformat() + "Z"}


@app.get("/api/projects/{project_id}/trials")
def trials(project_id: str, user: Me, db: Db) -> list[dict]:
    a = _done(db, user, project_id)
    return [_trial(t, a.result["codes"]) for t in db.scalars(select(Trial).where(Trial.project_id == a.id).order_by(Trial.id.desc()).limit(100))]


@app.post("/api/projects/{project_id}/trials", status_code=201)
def new_trial(project_id: str, body: Recipe, user: Me, db: Db) -> dict:
    a = _done(db, user, project_id)
    if db.scalar(select(func.count()).select_from(Trial).where(Trial.project_id == a.id, Trial.status == "running")) >= 3:
        raise HTTPException(409, "Three experiments are already waiting. Let one of them finish first.")
    t = Trial(project_id=a.id, recipe=body.model_dump())
    db.add(t)
    db.commit()
    jobs.start_trial(t.id)
    return _trial(t, a.result["codes"])


def _own_trial(db: Db, user: User, project_id: str, trial_id: int) -> tuple[Project, Trial]:
    a, t = _done(db, user, project_id), db.get(Trial, trial_id)
    if not t or t.project_id != a.id or t.status != "done":
        raise HTTPException(404, "This experiment does not exist or is not finished.")
    return a, t


@app.delete("/api/projects/{project_id}/trials/{trial_id}", status_code=204)
def delete_trial(project_id: str, trial_id: int, user: Me, db: Db) -> None:
    a, t = _own(db, user, project_id), db.get(Trial, trial_id)
    if t and t.project_id == a.id:
        db.delete(t)
        db.commit()


def _with_reviews(db: Db, a: Project):
    k = jobs.kept(a.id)
    k.reviews = {r.row: k.table.classes.index(r.answer) for r in db.scalars(select(Review).where(Review.project_id == a.id)) if r.answer in k.table.classes}
    return k


@app.post("/api/projects/{project_id}/trials/{trial_id}/sealed")
def trial_sealed(project_id: str, trial_id: int, user: Me, db: Db) -> dict:
    """Opens the sealed rows once more. The project counts how often that happens, because every look makes them less honest."""
    a, t = _own_trial(db, user, project_id, trial_id)
    if not t.sealed:
        t.sealed = open_sealed(_with_reviews(db, a), t.recipe, a.result["bugs"])
        a.result["opened"] += 1
        flag_modified(a, "result")
        db.commit()
    return _trial(t, a.result["codes"])


@app.post("/api/projects/{project_id}/trials/{trial_id}/use", status_code=204)
def use_trial(project_id: str, trial_id: int, user: Me, db: Db) -> None:
    """Makes this experiment the repaired model of the project."""
    a, t = _own_trial(db, user, project_id, trial_id)
    if not t.sealed:
        raise HTTPException(409, "Test it on the sealed rows first.")
    k = _with_reviews(db, a)
    at = [*k.work, *k.sealed]
    y = [k.reviews.get(int(k.table.row[i]), int(k.table.y[i])) if t.recipe["reviewed"] else int(k.table.y[i]) for i in at]
    k.final = Model(t.recipe, k.k, k.table.codes, k.fair, k.rules).fit(k.table.X.iloc[at], pd.Series(y).to_numpy())
    k.recipe = t.recipe
    left = remaining(k, cross(k, t.recipe)[0])
    jobs.store(a.id, k)
    a.result |= {"recipe": t.recipe, "recipe_text": describe_recipe(t.recipe, a.result["codes"]), "sealed": t.sealed, "left": left, "own": True}
    a.summary = jobs.summary_of(a.result)
    flag_modified(a, "result")
    db.commit()


# New rows ------------------------------------------------------------------


def _batch(b: Batch, project: str) -> dict:
    return {"id": b.id, "project_id": b.project_id, "project": project, "source": b.source, "name": b.name, "rows": b.rows, "info": b.info, "created": b.created.isoformat() + "Z"}


def _predict(db: Db, a: Project, d: pd.DataFrame, source: str, name: str) -> tuple[Batch, pd.DataFrame]:
    out = predict(jobs.kept(a.id), d)
    b = Batch(project_id=a.id, source=source, name=name[:200], file=jobs.new_id(), rows=len(out), info={"warned": int((out.warning != "").sum()), "counts": {str(c): int(n) for c, n in out.answer.value_counts().items()}})
    out.to_parquet(jobs.rows_of(b.file), index=False)
    db.add(b)
    db.commit()
    return b, out


def _own_batch(db: Db, user: User, batch_id: int) -> tuple[Batch, Project]:
    b = db.get(Batch, batch_id)
    if not b:
        raise HTTPException(404, "These rows do not exist.")
    return b, _own(db, user, b.project_id)


@app.get("/api/projects/{project_id}/batches")
def batches(project_id: str, user: Me, db: Db) -> list[dict]:
    a = _done(db, user, project_id)
    return [_batch(b, a.name) for b in db.scalars(select(Batch).where(Batch.project_id == a.id).order_by(Batch.id.desc()).limit(50))]


@app.post("/api/projects/{project_id}/batches", status_code=201)
def predict_file(project_id: str, file: Annotated[UploadFile, File()], user: Me, db: Db) -> dict:
    a = _done(db, user, project_id)
    name, raw = _upload(file)
    return _batch(_predict(db, a, read_table(name, raw), "file", name)[0], a.name)


@app.get("/api/batches/{batch_id}")
def one_batch(batch_id: int, user: Me, db: Db, skip: int = 0, take: int = 15, warned: bool = False) -> dict:
    b, a = _own_batch(db, user, batch_id)
    d = pd.read_parquet(jobs.rows_of(b.file))
    d.insert(0, "row", range(1, len(d) + 1))
    d = d[d.warning != ""] if warned else d
    part = d.iloc[max(0, skip) :][: min(max(1, take), 200)]
    return _batch(b, a.name) | {"columns": list(d.columns), "total": len(d), "shown": [[_clean(v) for v in r] for r in part.astype(object).itertuples(index=False, name=None)]}


@app.get("/api/batches/{batch_id}/rows.csv")
def batch_csv(batch_id: int, user: Me, db: Db) -> PlainTextResponse:
    b, a = _own_batch(db, user, batch_id)
    return _file(pd.read_parquet(jobs.rows_of(b.file)).map(_safe_cell).to_csv(index=False), f"{a.name}_{b.id}.csv", "text/csv; charset=utf-8")


@app.delete("/api/batches/{batch_id}", status_code=204)
def delete_batch(batch_id: int, user: Me, db: Db) -> None:
    b, _ = _own_batch(db, user, batch_id)
    jobs.rows_of(b.file).unlink(missing_ok=True)
    db.delete(b)
    db.commit()


class Rows(BaseModel):
    rows: Annotated[list[dict[str, str | float | bool | None]], Field(min_length=1, max_length=2000)]


@app.post("/api/v1/projects/{project_id}/predict")
def predict_api(project_id: str, body: Rows, user: KeyUser, db: Db) -> dict:
    """For other programs: answers of the repaired model, with a warning where it is weak."""
    a = _done(db, user, project_id)
    d = tidy(pd.DataFrame(body.rows))
    if len(d) != len(body.rows):
        raise DataError("A row is empty.")
    b, out = _predict(db, a, d, "api", "From the API")
    return {"batch": b.id, "results": out[["answer", "sure", "warning"]].to_dict("records")}


# Dashboard and notices -----------------------------------------------------


@app.get("/api/overview")
def overview(user: Me, db: Db) -> dict:
    return {"projects": _all(db, user)}


@app.get("/api/notices")
def notices(user: Me, db: Db) -> list[dict]:
    q = select(Notice, Project.name).outerjoin(Project, Project.id == Notice.project_id).where(Notice.user_id == user.id).order_by(Notice.id.desc()).limit(30)
    return [_notice(n, name) for n, name in db.execute(q)]


def _notice(n: Notice, name: str | None) -> dict:
    return {"id": n.id, "project_id": n.project_id, "project": name, "kind": n.kind, "text": n.text, "seen": n.seen, "created": n.created.isoformat() + "Z"}


@app.post("/api/notices/seen", status_code=204)
def seen(user: Me, db: Db) -> None:
    db.execute(update(Notice).where(Notice.user_id == user.id).values(seen=True))
    db.commit()


@app.get("/api/health")
def health() -> dict:
    return {"status": "ok", "version": __version__}


@app.api_route("/api/{path:path}", methods=["GET", "POST", "PUT", "PATCH", "DELETE"], include_in_schema=False)
def no_such_api(path: str) -> None:
    raise HTTPException(404, "Not found")


if FRONTEND_DIST.exists():
    app.mount("/assets", StaticFiles(directory=FRONTEND_DIST / "assets"), name="assets")

    @app.get("/{path:path}", include_in_schema=False)
    def web_app(path: str) -> FileResponse:
        """Unknown paths open the app, so page links work."""
        f = (FRONTEND_DIST / path).resolve()
        inside = f.is_file() and FRONTEND_DIST.resolve() in f.parents
        return FileResponse(f if inside else FRONTEND_DIST / "index.html")
