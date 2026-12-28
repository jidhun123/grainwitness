"""Compare finite searches and rerun the generated DuckDB scripts independently."""

import json
from collections import Counter
from time import perf_counter

import duckdb

from benchmark import cases
from grainwitness import check


def run():
    if not __debug__:
        raise RuntimeError("enable assertions")
    times = {"sqlite": 0.0, "duckdb": 0.0}
    rows = []
    for label, case, size, good in cases():
        for seed in (0, 17, 91):
            for control, query in ((False, case["candidate"]), (True, good)):
                results = []
                for backend in times:
                    start = perf_counter()
                    result = check(
                        dict(case, candidate=query), backend=backend, seed=seed
                    )
                    times[backend] += perf_counter() - start
                    results.append(result)
                left, right = results
                for key in (
                    "status",
                    "rows",
                    "fixture",
                    "widths",
                    "valid",
                    "attempted",
                ):
                    assert left.get(key) == right.get(key), (label, seed, key)
                assert right["status"] == (
                    "bounded_match" if control else "counterexample"
                )
                if not control:
                    assert right["rows"] == size
                    with duckdb.connect(
                        config={"threads": 1, "enable_external_access": False}
                    ) as db:
                        statements = db.extract_statements(right["sql"])
                        for stmt in statements[: -2 - len(case.get("rules", {}))]:
                            db.execute(stmt)
                        for stmt in statements[-2 - len(case.get("rules", {})) : -2]:
                            assert db.execute(stmt).fetchall() == [(1,)]
                        for i, key in enumerate(("expected", "actual")):
                            cursor = db.execute(statements[-2 + i])
                            assert len(cursor.description) == right["widths"][i]
                            assert (
                                Counter(cursor.fetchall())
                                == Counter(right[key])
                                == Counter(left[key])
                            )
                rows.append(
                    {
                        "family": label,
                        "seed": seed,
                        "control": control,
                        "status": right["status"],
                        "minimum": right.get("rows"),
                        "valid": right["valid"],
                        "attempted": right["attempted"],
                    }
                )
    return {
        "duckdb": duckdb.__version__,
        "sqlite": left["sqlite"],
        "python": left["python"],
        "search_seconds": times,
        "pairs_x_seeds": len(rows),
        "replayed": sum(not r["control"] for r in rows),
        "runs": rows,
    }


if __name__ == "__main__":
    print(json.dumps(run(), indent=2))
