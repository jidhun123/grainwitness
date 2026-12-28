import json
import sqlite3
from contextlib import closing
from copy import deepcopy

import pytest

from benchmark import ORDERS, cases, replay
from grainwitness import InvalidCase, check, load, main


@pytest.mark.parametrize(
    "label,case,size,control",
    list(cases()),
    ids=lambda x: x if isinstance(x, str) and len(x) < 12 else None,
)
def test_bounded_minimum_and_equivalent_control(label, case, size, control):
    result = check(case, seed=17)
    assert result["status"] == "counterexample"
    assert result["rows"] == size
    assert result == check(case, seed=17)
    replay(result)
    assert check(dict(case, candidate=control))["status"] == "bounded_match"


def test_bag_semantics():
    case = dict(
        ORDERS,
        reference="SELECT 1 UNION ALL SELECT 2",
        candidate="SELECT 2 UNION ALL SELECT 1",
    )
    assert check(case)["status"] == "bounded_match"
    assert (
        check(dict(case, candidate="SELECT 2 UNION ALL SELECT 1 UNION ALL SELECT 1"))[
            "status"
        ]
        == "counterexample"
    )
    assert check(
        dict(case, reference="SELECT 1 WHERE 0", candidate="SELECT 1,2 WHERE 0")
    )["widths"] == [1, 2]


def test_allow_empty_and_nonmonotone_assertions():
    case = dict(
        ORDERS, rules={}, reference="SELECT COUNT(*) FROM orders", candidate="SELECT 1"
    )
    assert check(case)["rows"] == 0
    case["rules"] = {"two": "SELECT COUNT(*)=2 FROM orders"}
    assert check(case)["rows"] == 2
    with pytest.raises(InvalidCase, match="no valid"):
        check(case, max_rows=1)


def test_foreign_keys_and_quoted_literals():
    case = deepcopy(ORDERS)
    case["tables"]["orders"]["columns"]["note"] = "TEXT"
    case["tables"]["orders"]["domains"]["note"] = ["O'Brien;\nβ"]
    case["tables"] = dict(reversed(case["tables"].items()))
    result = check(case)
    replay(result)
    with closing(sqlite3.connect(":memory:")) as db:
        db.executescript(result["sql"])
        assert db.execute("SELECT note FROM orders").fetchone() == ("O'Brien;\nβ",)


@pytest.mark.parametrize(
    "query",
    [
        "DROP TABLE orders",
        "SELECT 1; SELECT 2",
        "WITH a AS (SELECT 1) DELETE FROM orders RETURNING id",
        "SELECT random()",
        "SELECT * FROM sqlite_master",
        "SELECT 1.2",
        "SELECT missing FROM orders",
        "SELECT readfile('example')",
        "SELECT ?",
        "SELECT * FROM pragma_table_info('orders')",
    ],
)
def test_unsupported_queries(query):
    with pytest.raises(InvalidCase):
        check(dict(ORDERS, candidate=query))


def test_invalid_input(tmp_path):
    f = tmp_path / "bad"
    f.write_text('{"a":1,"a":2}')
    with pytest.raises(InvalidCase, match="duplicate"):
        load(f)
    for value in [[], [None], [True], [1, 1], ["1"], list(range(33))]:
        case = deepcopy(ORDERS)
        case["tables"]["orders"]["domains"]["id"] = value
        with pytest.raises(InvalidCase):
            check(case)
    with pytest.raises(InvalidCase, match="rule"):
        check(dict(ORDERS, rules={"bad": "SELECT NULL"}))


def test_cli(tmp_path):
    path = tmp_path / "case.json"
    out = tmp_path / "out"
    path.write_text(json.dumps(ORDERS))
    args = [str(path), "--out", str(out)]
    assert main(args) == 1
    assert main(args) == 2
    assert (out / "repro.sql").read_text() == json.loads(
        (out / "evidence.json").read_text()
    )["sql"]
    assert "Smallest" in (out / "report.md").read_text()
    assert main([str(path), "--out", str(tmp_path / "tiny"), "--budget", "1"]) == 3
    assert main([str(path), "--out", str(tmp_path / "two"), "--max-rows", "2"]) == 0
    assert not (tmp_path / "two" / "repro.sql").exists()


def test_multiple_children_per_parent():
    # Cross-product of independent child tables, outside the six benchmark cases.
    case = deepcopy(ORDERS)
    case["tables"]["payments"] = deepcopy(case["tables"]["shipments"])
    case["candidate"] = (
        "SELECT SUM(cents) FROM orders JOIN shipments s ON s.order_id=orders.id JOIN payments p ON p.order_id=orders.id"
    )
    case["rules"] = {
        "complete": "SELECT NOT EXISTS (SELECT 1 FROM orders o WHERE NOT EXISTS (SELECT 1 FROM shipments s WHERE s.order_id=o.id) OR NOT EXISTS (SELECT 1 FROM payments p WHERE p.order_id=o.id))"
    }
    result = check(case)
    assert result["rows"] == 4
    replay(result)


def test_export_round_trip():
    from export_dataset import records, verify

    data = [json.loads(json.dumps(row)) for row in records()]
    assert len(data) == len({row["id"] for row in data}) == 12
    for row in data:
        verify(row)
    data[0]["expected_json"] = "[[999]]"
    with pytest.raises(ValueError, match="replay mismatch"):
        verify(data[0])


def test_independent_labels():
    from extended_cases import SPECS, extended

    expected = {spec[0]: spec[3:6] for spec in SPECS}
    for label, case, _, _ in extended():
        for seed in (0, 17, 91):
            result = check(case, seed=seed)
            assert (
                result["rows"],
                result["expected"][0][0],
                result["actual"][0][0],
            ) == expected[label], label


def test_notebook_matches_export():
    from pathlib import Path

    root = Path(__file__).parent
    notebook = json.loads((root / "Replay.ipynb").read_text(encoding="utf8"))
    import ast

    examples = None
    for cell in notebook["cells"]:
        if cell["cell_type"] == "code":
            source = "".join(cell["source"])
            tree = ast.parse(source)
            if source.startswith("examples = "):
                examples = ast.literal_eval(tree.body[0].value)
    data = [
        json.loads(line)
        for line in (root / "synthetic-v2.jsonl").read_text().splitlines()
    ]
    assert examples == [
        (
            row["family"],
            row["repro_sql"],
            row["reference_sql"],
            row["candidate_sql"],
            row["control_sql"],
        )
        for row in data[:3]
    ]
