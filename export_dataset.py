"""Write one verified synthetic example per fault family as JSON Lines."""

import json
import sqlite3
from contextlib import closing

from benchmark import cases
from grainwitness import check


def verify(record):
    """Execute a trusted locally generated record independently of the search."""
    with closing(sqlite3.connect(":memory:")) as db:
        db.executescript(record["repro_sql"])
        if db.execute("PRAGMA foreign_key_check").fetchall():
            raise ValueError("invalid relationship")
        for rule in json.loads(record["contract_json"]).get("rules", {}).values():
            if db.execute(rule).fetchall() != [(1,)]:
                raise ValueError("business rule violated")
        for key, expected in [
            ("reference_sql", "expected_json"),
            ("control_sql", "expected_json"),
            ("candidate_sql", "actual_json"),
        ]:
            if json.dumps(db.execute(record[key]).fetchall()) != record[expected]:
                raise ValueError(f"{key} replay mismatch")
        if record["expected_json"] == record["actual_json"]:
            raise ValueError("no disagreement")


def records():
    for label, case, size, control in cases():
        result = check(case, seed=17)
        if result["status"] != "counterexample" or result["rows"] != size:
            raise ValueError(f"unexpected minimum for {label}")
        record = {
            "id": f"grainwitness-synthetic-v2-{label}",
            "family": label,
            "license": "MIT",
            "seed": 17,
            "max_rows": result["max_rows"],
            "rows": size,
            "contract_json": json.dumps(case),
            "reference_sql": case["reference"],
            "candidate_sql": case["candidate"],
            "control_sql": control,
            "expected_json": json.dumps(result["expected"]),
            "actual_json": json.dumps(result["actual"]),
            "repro_sql": result["sql"],
        }
        verify(record)
        yield record


if __name__ == "__main__":
    for example in records():
        print(json.dumps(example))
