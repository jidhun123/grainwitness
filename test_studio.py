"""Integration tests including a three-state, executable CI gate."""

import json
import subprocess
import sys
import threading
from http.client import HTTPConnection
from pathlib import Path

import pytest

from grainwitness import load
from gw_studio import server

ROOT = Path(__file__).parent
CASE = load(ROOT / "orders.json")
DATA = {
    "trusted": True,
    "schema": json.dumps({k: CASE[k] for k in ("tables", "rules")}),
    "backend": "sqlite",
    "seed": 17,
    "max_rows": 4,
    "budget": 10000,
    "reference": CASE["reference"],
    "candidate": CASE["candidate"],
}


@pytest.mark.parametrize(
    "sql,budget,code,status",
    [
        ("SELECT SUM(o.cents) FROM orders o", 10000, 0, "pass"),
        (CASE["candidate"], 10000, 1, "fail"),
        (CASE["reference"], 1, 3, "unknown"),
    ],
)
def test_gate(tmp_path, sql, budget, code, status):
    event = load(ROOT / "event.json")
    event["content"]["parts"][0]["functionCall"]["args"]["sql"] = sql
    path = tmp_path / "event.json"
    path.write_text(json.dumps(event))
    p = subprocess.run(
        [
            sys.executable,
            str(ROOT / "gw_trace.py"),
            str(ROOT / "orders.json"),
            str(path),
            "--budget",
            str(budget),
        ],
        capture_output=True,
        timeout=25,
        check=False,
    )
    assert p.returncode == code
    assert json.loads(p.stdout)["outcome"] == status


@pytest.fixture
def app():
    with server() as instance:
        thread = threading.Thread(target=instance.serve_forever, args=(0.02,))
        thread.start()
        try:
            yield instance
        finally:
            instance.shutdown()
            thread.join()


def post(app, data, **headers):
    conn = HTTPConnection(app.host, timeout=15)
    auth = {
        "Origin": "http://" + app.host,
        "X-Studio": app.token,
        "Content-Type": "application/json",
    }
    conn.request("POST", "/check", json.dumps(data), auth | headers)
    response = conn.getresponse()
    return response.status, json.load(response)


def test_isolation(app):
    assert app.server_address[0] == "127.0.0.1"
    with server() as other:
        for headers in [
            {"X-Studio": other.token},
            {"Host": "evil.invalid"},
            {"Origin": "https://evil.invalid"},
            {"Content-Type": "text/plain"},
        ]:
            assert post(app, DATA, **headers)[0] == 403
    assert post(app, dict(DATA, schema=" " * 65536))[0] == 413


@pytest.mark.parametrize(
    "override",
    [
        {"budget": 0},
        {"max_rows": 9},
        {"seed": True},
        {"trusted": False},
        {"schema": '{"tables":{},"tables":{}}'},
        {"backend": "remote"},
    ],
)
def test_invalid(app, override):
    assert post(app, DATA | override)[0] == 400


def test_evidence(app):
    status, body = post(app, DATA)
    assert status == 200
    report = json.loads(body["download"])
    assert report["evidence"]["actual"] == [[7000]]
    assert report["evidence"]["rows"] == 3
    assert report["outcome"] == "fail"
    _, large = post(app, dict(DATA, candidate="SELECT 9223372036854775807"))
    assert large["report"]["evidence"]["actual"] == [["9223372036854775807"]]
    assert json.loads(large["download"])["evidence"]["actual"] == [
        [9223372036854775807]
    ]
