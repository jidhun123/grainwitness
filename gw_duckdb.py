"""Native execution for trusted deterministic DuckDB SELECTs."""

from contextlib import contextmanager

from grainwitness import MAX_OUTPUT, InvalidCase, identifier, require


@contextmanager
def connect(case, result):
    try:
        import duckdb
    except ImportError as exc:
        raise InvalidCase("install grainwitness[duckdb]") from exc
    result["duckdb"] = duckdb.__version__
    try:
        with duckdb.connect(
            config={
                "threads": 1,
                "memory_limit": "128MB",
                "max_temp_directory_size": "0B",
                "enable_external_access": False,
                "autoinstall_known_extensions": False,
                "autoload_known_extensions": False,
                "lock_configuration": True,
            }
        ) as db:
            schema = []
            tables = case["tables"]
            for name, t in tables.items():
                defs = []
                for c, k in t["columns"].items():
                    dtype = "BIGINT" if k.startswith("INTEGER") else "VARCHAR"
                    defs.append(
                        f"{identifier(c)} {dtype}"
                        + ("" if k.endswith("?") else " NOT NULL")
                    )
                defs.append(f"PRIMARY KEY ({identifier(t['primary'])})")
                for c, p in t.get("foreign", {}).items():
                    parent = tables[p]
                    require(
                        t["columns"][c].rstrip("?")
                        == parent["columns"][parent["primary"]],
                        "mixed foreign key types unsupported",
                    )
                statement = (
                    f"CREATE TABLE {identifier(name)} (" + ", ".join(defs) + ");"
                )
                db.execute(statement)
                schema.append(statement)
            for sql in [
                *case.get("rules", {}).values(),
                case["reference"],
                case["candidate"],
            ]:
                parsed = db.extract_statements(sql)
                require(
                    len(parsed) == 1 and parsed[0].type == duckdb.StatementType.SELECT,
                    "expected one DuckDB SELECT",
                )
            yield db, schema
    except duckdb.Error as exc:
        raise InvalidCase(str(exc)) from exc


def valid(tables, fixture):
    # Validate the completed fixture, including cycles and forward references.
    keys = {name: set() for name in tables}
    for name, row in fixture:
        t = tables[name]
        key = row[list(t["columns"]).index(t["primary"])]
        if key in keys[name]:
            return False
        keys[name].add(key)
    for name, row in fixture:
        t = tables[name]
        for c, p in t.get("foreign", {}).items():
            v = row[list(t["columns"]).index(c)]
            if v is not None and v not in keys[p]:
                return False
    return True


def insert(name, row):
    def literal(v):
        if v is None:
            return "NULL"
        if isinstance(v, str):
            return "'" + v.replace("'", "''") + "'"
        return str(v)

    return (
        f"INSERT INTO {identifier(name)} VALUES (" + ", ".join(map(literal, row)) + ");"
    )


def evaluate(db, sql, label):
    cursor = db.execute(sql)
    width = len(cursor.description)
    require(1 <= width <= 32, f"{label}: expected 1–32 columns")
    rows = cursor.fetchmany(MAX_OUTPUT + 1)
    require(len(rows) <= MAX_OUTPUT, f"{label}: too many rows")
    require(
        all(v is None or type(v) in (int, bool, str) for row in rows for v in row),
        f"{label}: expected integers, booleans, text or NULL",
    )
    return width, [tuple(int(v) if type(v) is bool else v for v in row) for row in rows]


def compare(db, case, fixture):
    if not valid(case["tables"], fixture):
        return None
    db.execute("BEGIN")
    try:
        for name, row in fixture:
            db.execute(insert(name, row))
        from grainwitness import queries

        return queries(case, lambda sql, label: evaluate(db, sql, label))
    finally:
        db.rollback()
