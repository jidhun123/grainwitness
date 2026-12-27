"""Curated mutation study with a separate direct SQLite replay check."""

import json
import sqlite3
from contextlib import closing
from pathlib import Path
from statistics import median
from time import perf_counter

from extended_cases import SPECS, extended
from grainwitness import check, load

ORDERS = load(Path(__file__).with_name("orders.json"))
ORDINARY = {row[0]: row[2][0] for row in SPECS}


def cases():
    # Each family has a hand-labelled minimal row count and an equivalent rewrite.
    yield (
        "fanout",
        ORDERS,
        3,
        "SELECT SUM(cents) FROM orders LEFT JOIN (SELECT DISTINCT order_id FROM shipments) s ON s.order_id=orders.id",
    )
    yield (
        "missing",
        dict(
            ORDERS,
            candidate="SELECT SUM(cents) FROM orders JOIN shipments ON shipments.order_id=orders.id",
        ),
        1,
        "SELECT SUM(o.cents) FROM orders o",
    )
    yield (
        "ties",
        dict(ORDERS, candidate="SELECT SUM(DISTINCT cents) FROM orders"),
        2,
        "SELECT SUM(cents) FROM (SELECT DISTINCT id,cents FROM orders)",
    )
    for label, kind, values, ref, bad, good in [
        ("nullable", "INTEGER?", [None, 12], "COUNT(*)", "COUNT(x)", "COUNT(id)"),
        ("refund", "INTEGER", [-250, 1200], "SUM(x)", "SUM(ABS(x))", "SUM(x+0)"),
        (
            "boundary",
            "TEXT",
            ["2026-01-31", "2026-02-01", "2026-02-02"],
            "COUNT(*) WHERE x < '2026-02-01'",
            "COUNT(*) WHERE x <= '2026-02-01'",
            "COUNT(*) WHERE x <= '2026-01-31'",
        ),
    ]:

        def query(s):
            expr, _, where = s.partition(" WHERE ")
            return (
                "SELECT " + expr + " FROM events" + (" WHERE " + where if where else "")
            )

        case = {
            "tables": {
                "events": {
                    "columns": {"id": "INTEGER", "x": kind},
                    "primary": "id",
                    "domains": {"id": [1, 2], "x": values},
                }
            },
            "reference": query(ref),
            "candidate": query(bad),
        }
        yield label, case, 1, query(good)

    yield from extended()


def replay(result):
    # Do not call the search evaluator or reuse its connection.
    with closing(sqlite3.connect(":memory:")) as con:
        con.executescript(result["sql"])
        assert not con.execute("PRAGMA foreign_key_check").fetchall()
        for sql in result["case"].get("rules", {}).values():
            assert con.execute(sql).fetchall() == [(1,)]
        left, right = [
            con.execute(result["case"][k]).fetchall()
            for k in ("reference", "candidate")
        ]
        assert (
            left == result["expected"] and right == result["actual"] and left != right
        )


def baseline(label, case):
    """One ordinary fixture per schema, independently specified in raw SQL."""
    with closing(sqlite3.connect(":memory:")) as db:
        if "orders" in case["tables"]:
            db.executescript("""
            CREATE TABLE orders(id INTEGER PRIMARY KEY, cents INTEGER);
            CREATE TABLE shipments(id INTEGER PRIMARY KEY, order_id INTEGER REFERENCES orders);
            INSERT INTO orders VALUES (1,1200);
            INSERT INTO shipments VALUES (10,1);
            """)
        else:
            x = {**ORDINARY, "nullable": 12, "boundary": "2026-01-31", "refund": 1200}[
                label
            ]
            db.execute("CREATE TABLE events(id INTEGER PRIMARY KEY,x)")
            db.execute("INSERT INTO events VALUES(1,?)", (x,))
        return (
            db.execute(case["reference"]).fetchall()
            != db.execute(case["candidate"]).fetchall()
        )


def run():
    if not __debug__:
        raise RuntimeError("verification requires assertions enabled")
    started = perf_counter()
    measurements = []
    baseline_hits = []
    for label, case, size, good in cases():
        if baseline(label, case):
            baseline_hits.append(label)
        for seed in [0, 17, 91]:
            for control, query in [(False, case["candidate"]), (True, good)]:
                result = check(dict(case, candidate=query), seed=seed, max_rows=4)
                if "sql" in result:
                    replay(result)
                measurements.append(
                    {
                        "family": label,
                        "seed": seed,
                        "control": control,
                        "status": result["status"],
                        "rows": result.get("rows"),
                        "attempted": result["attempted"],
                        "valid": result["valid"],
                        "expected_minimum": None if control else size,
                    }
                )
    hits = [
        m for m in measurements if not m["control"] and m["status"] == "counterexample"
    ]
    controls = [
        m for m in measurements if m["control"] and m["status"] == "bounded_match"
    ]
    print(
        json.dumps(
            {
                "python": result["python"],
                "sqlite": result["sqlite"],
                "seconds": round(perf_counter() - started, 4),
                "baseline_detected_families": baseline_hits,
                "families": len({m["family"] for m in measurements}),
                "detected": len(hits),
                "matched_controls": len(controls),
                "median_rows": median([m["rows"] for m in hits]) if hits else None,
                "runs": measurements,
            },
            indent=2,
        )
    )
    return int(
        len(hits) + len(controls) != len(measurements)
        or any(m["rows"] != m["expected_minimum"] for m in hits)
    )


if __name__ == "__main__":
    raise SystemExit(run())
