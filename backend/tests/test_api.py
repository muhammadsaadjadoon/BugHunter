import io
import time

import pandas as pd
import pytest
from fastapi.testclient import TestClient

from bughunter.api import app
from bughunter.config import SAMPLES

H = {"X-BugHunter": "1"}


@pytest.fixture(scope="module")
def web():
    with TestClient(app, headers=H) as c:
        yield c


def guest(web):
    web.cookies.clear()
    assert web.post("/api/auth/guest").status_code == 201


def small(rows=1500):
    return pd.read_parquet(SAMPLES / "parcels.parquet").head(rows)


def upload(web, d):
    return web.post("/api/datasets", files={"file": ("a.csv", d.to_csv(index=False).encode())})


def wait(web, path, key="status", seconds=240):
    for _ in range(seconds * 5):
        x = web.get(path).json()
        x = x[0] if isinstance(x, list) else x
        if x[key] != "running":
            return x
        time.sleep(0.2)
    raise AssertionError("too slow")


@pytest.fixture(scope="module")
def project(web):
    guest(web)
    up = upload(web, small()).json()
    p = web.post("/api/projects", json={"dataset_id": up["id"], "name": "Test", "target": up["suggested"]["target"], "size": "quick"}).json()
    full = wait(web, f"/api/projects/{p['id']}")
    assert full["status"] == "done", full["step"]
    return full


def test_result_and_rows(web, project):
    i, r = project["id"], project["result"]
    assert project["summary"]["bugs"] == len(r["bugs"]) and r["opened"] == 1
    got = web.get(f"/api/projects/{i}/rows").json()
    assert got["total"] == r["mistakes"] and all(q["truth"] != q["guess"] for q in got["rows"])
    c = next(c for c in r["causes"] if c["count"])
    assert web.get(f"/api/projects/{i}/rows?cause={c['id']}").json()["total"] == c["count"]
    one = web.get(f"/api/projects/{i}/row/{got['rows'][0]['point']}").json()
    assert one["push"] and one["values"]["depot"] == small().depot.iloc[one["row"] - 1]
    assert web.get(f"/api/projects/{i}/row/99999").status_code == 404
    m = pd.read_csv(io.StringIO(web.get(f"/api/projects/{i}/mistakes.csv").text))
    assert len(m) == r["mistakes"]


def test_tickets(web, project):
    i, b = project["id"], project["result"]["bugs"][0]["id"]
    assert web.put(f"/api/projects/{i}/tickets/{b}", json={"state": "fixed", "note": "done"}).status_code == 204
    assert web.put(f"/api/projects/{i}/tickets/{b}", json={"note": "better"}).status_code == 204
    x = web.get(f"/api/projects/{i}").json()
    assert x["tickets"][b] == {"state": "fixed", "note": "better"} and x["closed"] == 1
    assert web.put(f"/api/projects/{i}/tickets/nope", json={"state": "fixed"}).status_code == 404


def test_reviews(web, project):
    i, row = project["id"], project["result"]["points"]["row"][0]
    assert web.put(f"/api/projects/{i}/reviews/{row}", json={"answer": "customs"}).status_code == 204
    assert web.put(f"/api/projects/{i}/reviews/{row}", json={"answer": "what"}).status_code == 422
    d = pd.read_csv(io.StringIO(web.get(f"/api/projects/{i}/corrected.csv").text))
    assert d["result (checked)"].iloc[row - 1] == "customs" and (d["result (checked)"] == d.result).sum() >= len(d) - 1
    assert web.get(f"/api/projects/{i}").json()["reviews"] == {str(row): "customs"}
    web.put(f"/api/projects/{i}/reviews/{row}", json={})
    assert web.get(f"/api/projects/{i}").json()["reviews"] == {}


def test_experiments(web, project):
    i = project["id"]
    t = web.post(f"/api/projects/{i}/trials", json={"family": "line", "codes": True}).json()
    assert web.post(f"/api/projects/{i}/trials/{t['id']}/use").status_code in (404, 409)
    t = wait(web, f"/api/projects/{i}/trials")
    assert t["status"] == "done" and t["result"]["gain"]["value"] > 0.02 and t["text"] == ["Logistic regression", "codes read as missing"]
    assert web.post(f"/api/projects/{i}/trials/{t['id']}/use").status_code == 409
    for _ in range(2):  # a second look at the same result opens nothing
        s = web.post(f"/api/projects/{i}/trials/{t['id']}/sealed").json()
    assert s["sealed"]["rows"] == project["result"]["sealed_rows"]
    assert web.post(f"/api/projects/{i}/trials/{t['id']}/use").status_code == 204
    x = web.get(f"/api/projects/{i}").json()
    assert x["result"]["opened"] == 2 and x["result"]["own"] and x["summary"]["after"] == pytest.approx(s["sealed"]["after"])
    assert web.delete(f"/api/projects/{i}/trials/{t['id']}").status_code == 204 and web.get(f"/api/projects/{i}/trials").json() == []


def test_new_rows_and_key(web, project):
    i = project["id"]
    new = pd.read_parquet(SAMPLES / "parcels.parquet").iloc[3000:3060]
    new.loc[new.index[0], "depot"] = "=1+1"
    b = web.post(f"/api/projects/{i}/batches", files={"file": ("n.csv", new.to_csv(index=False).encode())}).json()
    assert b["rows"] == 60 and sum(b["info"]["counts"].values()) == 60
    one = web.get(f"/api/batches/{b['id']}?warned=true").json()
    assert one["total"] == b["info"]["warned"] and one["columns"][:4] == ["row", "answer", "sure", "warning"]
    text = web.get(f"/api/batches/{b['id']}/rows.csv").text
    assert "'=1+1" in text and ",'," not in text
    key = {"Authorization": f"Bearer {web.post('/api/me/key').json()['key']}"}
    got = web.post(f"/api/v1/projects/{i}/predict", json={"rows": new.drop(columns="result").head(3).to_dict("records")}, headers=key)
    assert got.status_code == 200 and len(got.json()["results"]) == 3
    assert web.post(f"/api/v1/projects/{i}/predict", json={"rows": [{"depot": "x"}]}, headers=key).status_code == 422
    assert web.post(f"/api/v1/projects/{i}/predict", json={"rows": [{"depot": "x"}]}).status_code == 401
    assert web.delete(f"/api/batches/{b['id']}").status_code == 204


def test_stop_and_start_again(web):
    guest(web)
    up = upload(web, small(1400)).json()
    i = web.post("/api/projects", json={"dataset_id": up["id"], "name": "x", "target": "result", "size": "quick", "family": "boost"}).json()["id"]
    time.sleep(0.8)
    web.post(f"/api/projects/{i}/stop")
    x = wait(web, f"/api/projects/{i}")
    assert x["status"] == "failed" and "stopped" in x["step"]
    assert web.post(f"/api/projects/{i}/rerun").json()["status"] == "running"
    assert web.delete(f"/api/projects/{i}").status_code == 204 and web.get("/api/projects").json() == []


def test_messages_and_privacy(web, project):
    for raw in (b"", b"\x00\x01" * 50, b"a,a\n1,2\n"):
        assert web.post("/api/datasets", files={"file": ("x.csv", raw)}).status_code == 422
    assert "300" in upload(web, small(50)).json()["detail"]
    guest(web)
    for p in ("", "/rows", "/row/1", "/trials", "/mistakes.csv", "/corrected.csv", "/batches"):
        assert web.get(f"/api/projects/{project['id']}{p}").status_code == 404
    web.cookies.clear()
    assert web.get("/api/projects").status_code == 401
    assert web.post("/api/auth/guest", headers={"X-BugHunter": "0"}).status_code == 403


def test_accounts(web):
    guest(web)
    assert web.post("/api/auth/register", json={"name": "Saad", "email": "A@b.com", "password": "long enough"}).status_code == 201
    web.cookies.clear()
    assert web.post("/api/auth/login", json={"email": "a@b.com", "password": "nope"}).status_code == 401
    assert web.post("/api/auth/login", json={"email": "a@b.com", "password": "long enough"}).status_code == 200
    assert web.post("/api/me/delete", json={"password": "long enough"}).status_code == 204
    assert web.get("/api/me").json() == {"user": None}
