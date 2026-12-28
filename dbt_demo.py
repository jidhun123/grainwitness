"""Exercise a generated witness in a disposable dbt-duckdb unit test."""

import json
import os
import subprocess
import tempfile
from pathlib import Path

from grainwitness import load
from gw_trace import assess


def demo(root):
    case = load(Path(__file__).with_name("orders.json"))
    event = load(Path(__file__).with_name("event.json"))
    result = assess(case, event, seed=17)
    if result["outcome"] != "fail":
        raise RuntimeError("expected an order counterexample")
    models = root / "models"
    models.mkdir()
    (root / "dbt_project.yml").write_text(
        "name: witness\nversion: '1.0'\nconfig-version: 2\nprofile: witness\n"
    )
    (root / "profiles.yml").write_text(
        "witness:\n  target: dev\n  outputs:\n    dev:\n      type: duckdb\n      path: demo.duckdb\n      threads: 1\n"
    )
    for name, t in case["tables"].items():
        fields = ", ".join("cast(null as bigint) as " + col for col in t["columns"])
        (models / f"{name}.sql").write_text(f"select {fields} where false")
    expected = result["evidence"]["expected"][0][0]
    spec = {
        "name": "one_order_one_charge",
        "model": "revenue",
        "given": result["given"],
        "expect": {"rows": [{"total": expected}]},
    }
    (models / "unit.yml").write_text(
        json.dumps({"version": 2, "unit_tests": [spec]}, indent=2)
    )

    def run(*args):
        return subprocess.run(
            ["dbt", *args, "--profiles-dir", str(root)],
            cwd=root,
            timeout=120,
            check=False,
            env={
                **os.environ,
                "DBT_SEND_ANONYMOUS_USAGE_STATS": "false",
                "DBT_USE_COLORS": "false",
            },
        ).returncode

    model = models / "revenue.sql"
    for distinct, status in [(False, "fail"), (True, "pass")]:
        shipments = "{{ ref('shipments') }}"
        if distinct:
            shipments = "(select distinct order_id from " + shipments + ")"
        model.write_text(
            "select sum(o.cents) as total from {{ ref('orders') }} o left join "
            + shipments
            + " s on s.order_id=o.id"
        )
        if not distinct and run("run", "--select", "orders", "shipments"):
            raise RuntimeError("building parent relations failed")
        code = run("test", "--select", "test_type:unit")
        results = json.loads((root / "target/run_results.json").read_text())["results"]
        if code != int(not distinct) or [r["status"] for r in results] != [status]:
            raise RuntimeError("unexpected dbt result")
        print("Verified dbt unit test:", status, flush=True)


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as tmp:
        demo(Path(tmp))
