import json
from pathlib import Path

import pytest

from grainwitness import InvalidCase, check, load
from gw_trace import assess, main

ROOT = Path(__file__).parent
CASE = load(ROOT / "orders.json")
EVENT = load(ROOT / "event.json")


def event(query):
    return {
        "content": {
            "role": "model",
            "parts": [
                {"functionCall": {"name": "execute_sql", "args": {"sql": query}}}
            ],
        }
    }


def test_event_overrides_candidate():
    result = assess(CASE, event(CASE["reference"]))
    assert result["outcome"] == "pass" and result["evidence"]["valid"] > 0


@pytest.mark.parametrize(
    "options,reason",
    [
        ({"budget": 1}, "inconclusive"),
        ({"timeout": 0.00001}, "timeout"),
        ({"tool": "other"}, "matching"),
        ({"backend": "bad"}, "backend"),
    ],
)
def test_unknown(options, reason):
    result = assess(CASE, EVENT, **options)
    assert result["outcome"] == "unknown" and reason in result["reason"]


@pytest.mark.parametrize(
    "bad",
    [
        {},
        event("DELETE FROM orders"),
        event("SELECT 2.5"),
        event("SELECT * FROM missing"),
        {"content": {"role": "model", "parts": EVENT["content"]["parts"] * 2}},
    ],
)
def test_invalid_event(bad):
    assert assess(CASE, bad)["outcome"] == "unknown"


def test_cli(tmp_path, capsys):
    args = [str(ROOT / "orders.json"), str(ROOT / "event.json")]
    assert main(args) == 1
    result = json.loads(capsys.readouterr().out)
    order, ships = result["given"]
    assert order["input"] == "ref('orders')" and len(order["rows"]) == 1
    assert [s["order_id"] for s in ships["rows"]] == [order["rows"][0]["id"]] * 2
    path = tmp_path / "input"
    path.write_text('{"x":1,"x":2}')
    assert main([args[0], str(path)]) == 3
    assert "duplicate" in json.loads(capsys.readouterr().out)["reason"]


def test_duck_installation():
    try:
        import duckdb
    except ImportError:
        assert assess(CASE, EVENT, backend="duckdb")["outcome"] == "unknown"
    else:
        r = assess(CASE, EVENT, backend="duckdb")
        assert r["outcome"] == "fail" and r["evidence"]["duckdb"] == duckdb.__version__


@pytest.fixture
def engine():
    return pytest.importorskip("duckdb")


@pytest.mark.parametrize(
    "query",
    [
        "SELECT 1; SELECT 2",
        "SELECT * FROM read_csv('/nonexistent')",
        "SELECT 1/2",
        "SELECT * FROM range(1001)",
    ],
)
def test_reject(engine, query):
    with pytest.raises(InvalidCase):
        check(dict(CASE, candidate=query), backend="duckdb")


def test_division(engine):
    assert (
        check(dict(CASE, reference="SELECT 0", candidate="SELECT 1/2"))["status"]
        == "bounded_match"
    )


def test_escape(engine):
    value = "O'Brien; --"
    table = {"columns": {"id": "TEXT"}, "primary": "id", "domains": {"id": [value]}}
    r = check(
        {
            "tables": {"t": table},
            "reference": "SELECT id FROM t",
            "candidate": "SELECT upper(id) FROM t",
        },
        backend="duckdb",
    )
    with engine.connect() as db:
        db.execute(r["sql"])
        assert db.execute("SELECT * FROM t").fetchall() == [(value,)]


def test_fk(engine):
    case = load(ROOT / "orders.json")
    case["tables"]["shipments"]["columns"]["order_id"] = "TEXT"
    case["tables"]["shipments"]["domains"]["order_id"] = ["1"]
    with pytest.raises(InvalidCase, match="mixed foreign"):
        check(case, backend="duckdb")
