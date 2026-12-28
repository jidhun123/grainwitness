"""Find a smallest relational fixture distinguishing two SQL queries."""

import argparse
import json
import random
import re
import sqlite3
import sys
from collections import Counter
from contextlib import closing, contextmanager
from itertools import combinations, product
from math import prod
from pathlib import Path

MAX_POOL = 32
MAX_OUTPUT = 1000
FUNCTIONS = frozenset(
    [
        "abs",
        "avg",
        "coalesce",
        "count",
        "ifnull",
        "length",
        "lower",
        "max",
        "min",
        "nullif",
        "round",
        "sum",
        "total",
        "trim",
        "upper",
        "typeof",
    ]
)


class InvalidCase(ValueError):
    """An invalid or unsupported experiment, never a query disagreement."""


def require(condition, message):
    if not condition:
        raise InvalidCase(message)


def identifier(value):
    require(
        isinstance(value, str)
        and re.fullmatch("[a-z][a-z0-9_]*", value)
        and not value.startswith("sqlite_"),
        f"invalid identifier: {value!r}",
    )
    return f'"{value}"'


def keys(obj, required, optional=()):
    require(
        isinstance(obj, dict)
        and set(required) <= obj.keys() <= set(required) | set(optional),
        f"expected keys {required}, optional {optional}",
    )


def unique(pairs):
    require(len(dict(pairs)) == len(pairs), "duplicate JSON key")
    return dict(pairs)


def load(path):
    return json.loads(Path(path).read_text(encoding="utf8"), object_pairs_hook=unique)


def compile_case(case):
    keys(case, ["tables", "reference", "candidate"], ["rules"])
    tables = case["tables"]
    require(isinstance(tables, dict) and tables, "expected nonempty tables object")
    schema = []
    pool = []
    for name, t in tables.items():
        table = identifier(name)
        keys(t, ["columns", "primary", "domains"], ["foreign"])
        cols = t["columns"]
        domains = t["domains"]
        require(
            isinstance(cols, dict)
            and 1 <= len(cols) <= 32
            and isinstance(domains, dict)
            and domains.keys() == cols.keys(),
            f"{name}: domains must match columns",
        )
        primary = identifier(t["primary"])
        require(t["primary"] in cols, f"{name}: unknown primary key")
        defs = []
        for col, kind in cols.items():
            field = identifier(col)
            require(
                kind in ("INTEGER", "TEXT", "INTEGER?", "TEXT?"),
                f"{name}.{col}: unsupported type",
            )
            nullable = kind.endswith("?")
            require(not nullable or col != t["primary"], "nullable key")
            base = kind.rstrip("?")
            defs.append(f"{field} {base}" + ("" if nullable else " NOT NULL"))
            values = domains[col]
            require(
                isinstance(values, list) and values,
                f"{name}.{col}: expected nonempty list",
            )
            for v in values:
                ok = (
                    (v is None and nullable)
                    or (base == "INTEGER" and type(v) is int and -(2**63) <= v < 2**63)
                    or (
                        base == "TEXT"
                        and isinstance(v, str)
                        and "\0" not in v
                        and len(v) <= 512
                    )
                )
                require(ok, f"{name}.{col}: invalid domain value")
            require(len(set(values)) == len(values), "duplicate domain value")
        defs.append(f"PRIMARY KEY ({primary})")
        foreign = t.get("foreign", {})
        require(isinstance(foreign, dict), "foreign must map columns to parent tables")
        for col, parent in foreign.items():
            target = identifier(parent)
            require(col in cols and parent in tables, f"{name}: unknown foreign key")
            defs.append(
                f"FOREIGN KEY ({identifier(col)}) REFERENCES {target} DEFERRABLE INITIALLY DEFERRED"
            )
        schema.append(f"CREATE TABLE {table} (" + ", ".join(defs) + ") STRICT;")
        require(
            len(pool) + prod(len(v) for v in domains.values()) <= MAX_POOL,
            "row pool exceeds 32; narrow domains",
        )
        for values in product(*(domains[c] for c in cols)):
            pool.append((name, values))
    rules = case.get("rules", {})
    require(
        isinstance(rules, dict) and len(rules) <= 32,
        "rules must be an object of up to 32 assertions",
    )
    for sql in [*rules.values(), case["reference"], case["candidate"]]:
        require(
            isinstance(sql, str)
            and len(sql) <= 16000
            and re.match(r"\s*(select|with)\b", sql, re.IGNORECASE),
            "expected one SELECT or WITH query",
        )
    return schema, pool


def evaluate(db, tables, sql, label):
    def authorize(action, a, b, *_):
        allowed = (
            action == sqlite3.SQLITE_SELECT
            or (action == sqlite3.SQLITE_READ and a in tables)
            or (action == sqlite3.SQLITE_FUNCTION and b.lower() in FUNCTIONS)
        )
        return sqlite3.SQLITE_OK if allowed else sqlite3.SQLITE_DENY

    ticks = 0

    def stop():
        nonlocal ticks
        ticks += 1
        return ticks > 500

    db.set_authorizer(authorize)
    db.set_progress_handler(stop, 1000)
    try:
        cursor = db.execute(sql)
        require(
            cursor.description and len(cursor.description) <= 32,
            f"{label}: expected 1–32 columns",
        )
        rows = cursor.fetchmany(MAX_OUTPUT + 1)
        require(len(rows) <= MAX_OUTPUT, f"{label}: too many rows")
        for row in rows:
            require(
                all(v is None or type(v) in (str, int) for v in row),
                f"{label}: use integer units or text; REAL and BLOB results unsupported",
            )
        return len(cursor.description), rows
    except (sqlite3.Error, OverflowError, UnicodeError) as exc:
        raise InvalidCase(f"{label}: {exc}") from exc
    finally:
        db.set_progress_handler(None, 0)
        db.set_authorizer(None)


def queries(case, run):
    for name, query in case.get("rules", {}).items():
        _, rows = run(query, f"rule {name}")
        require(rows in ([(1,)], [(0,)]), f"rule {name}: expected one integer 0 or 1")
        if rows == [(0,)]:
            return None
    return tuple(run(case[key], key) for key in ("reference", "candidate"))


def compare(db, case, fixture):
    tables = case["tables"]
    db.execute("BEGIN")
    try:
        for name, row in fixture:
            params = ",".join("?" for _ in row)
            db.execute(f'INSERT INTO "{name}" VALUES ({params})', row)
        if db.execute("PRAGMA foreign_key_check").fetchone():
            return None
        return queries(case, lambda sql, label: evaluate(db, tables, sql, label))
    except sqlite3.IntegrityError:
        return None
    finally:
        if db.in_transaction:
            db.rollback()


def repro(db, case, schema, fixture, backend="sqlite"):
    lines = (["PRAGMA foreign_keys = ON;"] if backend == "sqlite" else []) + [
        "BEGIN;",
        *schema,
    ]
    for name, row in fixture:
        if backend == "duckdb":
            from gw_duckdb import insert

            lines.append(insert(name, row))
            continue
        literals = ", ".join(
            db.execute("SELECT quote(?)", (v,)).fetchone()[0] for v in row
        )
        lines.append(f'INSERT INTO "{name}" VALUES ({literals});')
    lines.append("COMMIT;")
    for label, sql in [
        *case.get("rules", {}).items(),
        ("reference", case["reference"]),
        ("candidate", case["candidate"]),
    ]:
        lines.extend(["-- " + json.dumps(label), sql, ";"])
    return "\n".join(lines) + "\n"


@contextmanager
def sqlite_connection(schema):
    with closing(sqlite3.connect(":memory:", cached_statements=0)) as db:
        db.setlimit(sqlite3.SQLITE_LIMIT_LENGTH, 65536)
        db.execute("PRAGMA foreign_keys=ON")
        db.execute("PRAGMA temp_store=MEMORY")
        for statement in schema:
            db.execute(statement)
        yield db, schema


def check(case, *, seed=0, max_rows=4, budget=10000, backend="sqlite"):
    """Compare unordered bags, including multiplicity. A bounded pass is not a proof."""
    require(
        type(seed) is int
        and type(max_rows) is int
        and 0 <= max_rows <= MAX_POOL
        and type(budget) is int
        and budget > 0,
        "invalid search bounds",
    )
    schema, pool = compile_case(case)
    random.Random(seed).shuffle(pool)
    result = {
        "seed": seed,
        "max_rows": max_rows,
        "budget": budget,
        "pool": len(pool),
        "attempted": 0,
        "valid": 0,
        "backend": backend,
        "python": sys.version.split()[0],
        "case": case,
    }
    if backend == "duckdb":
        from gw_duckdb import compare as execute
        from gw_duckdb import connect

        connection = connect(case, result)
    else:
        require(backend == "sqlite", "unknown backend")
        result["sqlite"] = sqlite3.sqlite_version
        connection = sqlite_connection(schema)
        execute = compare
    with connection as (db, schema):
        for size in range(min(max_rows, len(pool)) + 1):
            for fixture in combinations(pool, size):
                if result["attempted"] == budget:
                    return dict(result, status="inconclusive")
                result["attempted"] += 1
                pair = execute(db, case, fixture)
                if pair is None:
                    continue
                result["valid"] += 1
                (width, left), (other, right) = pair
                if width != other or Counter(left) != Counter(right):
                    return dict(
                        result,
                        status="counterexample",
                        rows=size,
                        fixture=fixture,
                        widths=[width, other],
                        expected=left,
                        actual=right,
                        sql=repro(db, case, schema, fixture, backend),
                    )
    require(result["valid"], "no valid fixture in bounds")
    return dict(result, status="bounded_match")


def markdown(result):
    lines = [
        "# GrainWitness · " + result["status"],
        "",
        f"Seed {result['seed']} · {result['valid']} valid fixtures of {result['attempted']} attempted · row bound {result['max_rows']}",
        "",
    ]
    if "sql" in result:
        lines.extend(
            [
                f"Smallest disagreement within these domains: {result['rows']} rows.",
                "",
                f"Run repro.sql in a fresh {result['backend']} database. Rules return 1 before the two query results.",
                "",
            ]
        )
        for key in ("fixture", "expected", "actual", "widths"):
            lines.extend(
                ["## " + key.title(), "", "    " + json.dumps(result[key]), ""]
            )
    else:
        lines.append("This search does not establish equivalence.")
    return "\n".join(lines) + "\n"


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("case", type=Path)
    parser.add_argument("--out", type=Path, required=True)
    for name, default in [("seed", 0), ("max-rows", 4), ("budget", 10000)]:
        parser.add_argument("--" + name, type=int, default=default)
    parser.add_argument("--backend", choices=["sqlite", "duckdb"], default="sqlite")
    args = parser.parse_args(argv)
    try:
        result = check(
            load(args.case),
            seed=args.seed,
            max_rows=args.max_rows,
            budget=args.budget,
            backend=args.backend,
        )
        args.out.mkdir(parents=True, exist_ok=False)
        files = {
            "evidence.json": json.dumps(result, indent=2) + "\n",
            "report.md": markdown(result),
        }
        if "sql" in result:
            files["repro.sql"] = result["sql"]
        for name, data in files.items():
            (args.out / name).write_text(data, encoding="utf8")
        print(result["status"], args.out)
        return {"bounded_match": 0, "counterexample": 1, "inconclusive": 3}[
            result["status"]
        ]
    except (OSError, ValueError, sqlite3.Error, RecursionError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
