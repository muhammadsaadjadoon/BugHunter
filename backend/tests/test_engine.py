import sys

import numpy as np
import pandas as pd
import pytest

from bughunter.config import BACKEND, SAMPLES
from bughunter.engine import segments, study
from bughunter.engine.data import DataError, describe, find_codes, table, tidy
from bughunter.engine.models import BASE, Columns, Model, best_cut, doubt, right_share

sys.path.insert(0, str(BACKEND.parent / "scripts"))
from prepare_data import parcels

SETUP = {"leave": [], "size": "normal", "family": "line", "score": "right"}


def hunt(d, target, **more):
    seen = []
    r, k = study.run(d, SETUP | {"target": target} | more, lambda p, t: None, seen.append, lambda: False)
    return r, k, seen


@pytest.fixture(scope="module")
def found():
    d, bugs = parcels(5000)
    return *hunt(tidy(d), "result", size="quick"), bugs


def test_the_sample_is_what_the_script_makes():
    pd.testing.assert_frame_equal(pd.read_parquet(SAMPLES / "parcels.parquet"), parcels()[0], check_dtype=False)


def test_hidden_bugs_are_found(found):
    r, k, seen, bugs = found
    assert r["codes"] == {"weight_kg": 999.0} and r["wall"]["kind"] == "code"
    assert r["bugs"][0]["id"] == "codes" and "model" not in {b["id"] for b in r["bugs"]}
    assert r["recipe"].get("codes") and r["sealed"]["gain"]["low"] > 0.02
    left = " | ".join(q["title"] for q in r["left"])
    assert "depot is Karachi" in left and "region is island" in left
    assert all(q["blind"] for q in r["left"] if "Karachi" in q["title"] or "island" in q["title"])
    assert any(b["kind"] == "class" and "customs" in b["title"] for b in r["bugs"])
    assert {e["kind"] for e in seen} == {"start", "curve", "causes", "bugs", "fix"}


def test_sealed_rows_stay_sealed(found):
    r, k, *_ = found
    assert not set(k.work) & set(k.sealed) and len(k.work) + len(k.sealed) == r["rows"]
    assert set(r["points"]["row"]) == {int(k.table.row[i]) + 1 for i in k.work}
    assert all(not set(a) & set(b) for f in k.folds for a, b in f)


def test_numbers_add_up(found):
    r, k, *_ = found
    assert sum(c["count"] for c in r["causes"]) == r["mistakes"] == sum(g != y for g, y in zip(r["points"]["guess"], r["points"]["y"]))
    conf = np.array(r["confusion"]).reshape(3, 3)
    assert conf.sum() == r["work"] and conf.sum() - np.trace(conf) == r["mistakes"]
    s = r["sealed"]
    assert (s["repaired"] - s["broken"]) / s["rows"] == pytest.approx(s["after"] - s["before"]) == pytest.approx(s["gain"]["value"])
    assert s["keep"][0]["right"] == pytest.approx(s["after"]) and s["keep"][-1]["right"] > s["after"]


def test_suspicious_answers_are_better_than_chance(found):
    r, k, _, bugs = found
    wrong = bugs["labels"][k.table.row[k.work]]
    flag = k.doubt > study.SURE
    assert flag.sum() > 20 and wrong[flag].mean() > 3 * wrong.mean()


def test_pure_noise_has_no_bugs_to_fix():
    g = np.random.default_rng(5)
    d = pd.DataFrame(g.normal(size=(1500, 5)), columns=list("abcde")).assign(t=g.choice(["p", "q"], 1500))
    r, *_ = hunt(tidy(d), "t", size="quick")
    assert not [b for b in r["bugs"] if b["kind"] == "segment"]
    assert abs(r["sealed"]["after"] - 0.5) < 0.07 and abs(r["score"] - 0.5) < 0.05


def test_segments_need_clear_evidence():
    g = np.random.default_rng(0)
    X = pd.DataFrame({"a": g.normal(size=3000), "c": g.choice(["x", "y", "z"], 3000)})
    wrong = (g.random(3000) < np.where((X.c == "x") & (X.a > 0), 0.5, 0.1)).astype(float)
    top, m = segments.find(X, wrong, np.full(3000, 0.1), {})[0]
    assert {t.column for t in top.tests} == {"a", "c"} and m["error"] > 0.4 and m["rest"] < 0.15
    assert segments.find(X, (g.random(3000) < 0.2).astype(float), np.full(3000, 0.2), {}) == []


def test_codes():
    g = np.random.default_rng(0)
    v = g.normal(50, 10, 1000).round(1)
    X = pd.DataFrame({"far": np.where(g.random(1000) < 0.1, 999, v), "minus": np.where(g.random(1000) < 0.1, -1, abs(v)), "fine": v, "text": ["999"] * 1000, "year": g.integers(1990, 2000, 1000).astype(float)})
    assert find_codes(X) == {"far": 999.0, "minus": -1.0}


def test_columns_know_only_their_rows():
    X = pd.DataFrame({"n": [1.0, np.nan, 3.0, 999.0] * 10, "t": ["a", None, "b", "b"] * 10})
    y = np.array([0, 1] * 20)
    c = Columns().fit(X, y, BASE | {"codes": True, "missing": True}, {"n": 999.0})
    Z = c.turn(X, scaled=True)
    assert np.isfinite(Z).all() and Z.shape == (40, 4) and Z[:, 1].mean() == 0.5
    assert np.isfinite(c.turn(pd.DataFrame({"n": [None], "t": ["new"]}), scaled=True)).all()


@pytest.mark.parametrize("change", [{"family": "line"}, {"family": "forest"}, {"family": "joint", "size": "simple"}, {"clean": True}, {"balance": True}, {"pairs": True}, {"cut": True}, {"missing": True}])
def test_every_recipe_learns_and_gives_chances(change):
    d = parcels(900)[0]
    t = table(tidy(d), "result")
    m = Model(change, 3, t.codes, False).fit(t.X, t.y)
    p = m.chance(t.X)
    assert p.shape == (900, 3) and np.allclose(p.sum(1), 1) and right_share(t.y, p.argmax(1), 3, False) > 0.6


def test_limits_and_doubt():
    y = np.array([0] * 80 + [1] * 20)
    p = np.column_stack([np.r_[np.full(80, 0.9), np.full(20, 0.6)], np.r_[np.full(80, 0.1), np.full(20, 0.4)]])
    assert right_share(y, (p * best_cut(p, y, 2, False)).argmax(1), 2, False) == 1
    d = doubt(np.array([[0.9, 0.1], [0.9, 0.1]]), np.array([0, 1]))
    assert d[0] == 0 and d[1] == pytest.approx(0.8)
    assert right_share(y, np.zeros(100, int), 2, True) == 0.5


def test_explain_and_predict(found):
    r, k, *_ = found
    i = next(i for i, (g, y) in enumerate(zip(r["points"]["guess"], r["points"]["y"])) if g != y)
    e = study.explain(k, i)
    assert e["truth"] == r["points"]["y"][i] and sum(e["chances"]) == pytest.approx(1, abs=1e-3) and len(e["like"]) >= 5
    out = study.predict(k, tidy(parcels(300, seed=1)[0]).drop(columns="result"))
    assert set(out.answer) <= set(r["classes"]) and (out.warning != "").any() and (out.warning == "").any()
    karachi = out[out.depot == "Karachi"]
    assert karachi.warning.str.contains("depot is Karachi").all() and (out.warning != "").mean() < 0.7
    with pytest.raises(DataError):
        study.predict(k, pd.DataFrame({"depot": ["x"]}))


def test_corrections_are_used(found):
    _, k, *_ = found
    k.reviews = {int(k.table.row[i]): (int(k.table.y[i]) + 1) % 3 for i in k.work}  # every answer "corrected" to a wrong one
    bad = study.try_recipe(k, {"family": "line", "reviewed": True})
    k.reviews = {}
    assert bad["gain"]["high"] < -0.1


def test_clear_messages():
    d = tidy(pd.DataFrame({"a": range(300), "b": ["x"] * 295 + ["y"] * 5, "c": [1, 2, 3] * 100}))
    with pytest.raises(DataError, match="at least 20"):
        table(d, "b")
    with pytest.raises(DataError):
        table(d, "nope")
    assert describe(tidy(parcels(400)[0]))["suggested"]["target"] == "result"


@pytest.mark.parametrize("name,target", [("jobs", "run_time"), ("credit", "status"), ("telecom", "churn")])
def test_suggested_targets(name, target):
    assert describe(tidy(pd.read_parquet(SAMPLES / f"{name}.parquet")))["suggested"]["target"] == target
