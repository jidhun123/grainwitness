"""Hand-authored regression contracts. Labels do not depend on search output."""

# family, domain type, ordinary value first, minimum rows, reference and faulty
# scalar on every smallest witness, reference SQL, faulty SQL, control SQL
SPECS = [
    (
        "repeat_customer",
        "INTEGER",
        [7, 8],
        2,
        1,
        2,
        "SELECT COUNT(DISTINCT x) FROM events",
        "SELECT COUNT(*) FROM events",
        "SELECT COUNT(*) FROM (SELECT x FROM events GROUP BY x)",
    ),
    (
        "blank_code",
        "TEXT",
        ["ok", ""],
        1,
        0,
        1,
        "SELECT COUNT(NULLIF(x,'')) FROM events",
        "SELECT COUNT(x) FROM events",
        "SELECT COUNT(*) FROM events WHERE length(x)>0",
    ),
    (
        "zero_balance",
        "INTEGER",
        [5, 0],
        1,
        1,
        0,
        "SELECT COUNT(*) FROM events WHERE x>=0",
        "SELECT COUNT(*) FROM events WHERE x>0",
        "SELECT COUNT(*) FROM events WHERE NOT x<0",
    ),
    (
        "not_in_null",
        "INTEGER?",
        [2, 1, None],
        1,
        1,
        0,
        "SELECT NOT EXISTS(SELECT 1 FROM events WHERE x=1)",
        "SELECT CASE WHEN 1 NOT IN (SELECT x FROM events) THEN 1 ELSE 0 END",
        "SELECT COUNT(*)=0 FROM events WHERE x=1",
    ),
    (
        "latest_balance",
        "INTEGER",
        [3, 9],
        2,
        3,
        9,
        "SELECT x FROM events ORDER BY id DESC LIMIT 1",
        "SELECT MAX(x) FROM events",
        "SELECT x FROM events WHERE id=(SELECT MAX(id) FROM events)",
    ),
    (
        "tier_threshold",
        "INTEGER",
        [6, 12],
        2,
        1,
        0,
        "SELECT COALESCE(SUM(x),0)>=10 FROM events",
        "SELECT EXISTS(SELECT 1 FROM events WHERE x>=10)",
        "SELECT SUM(x) BETWEEN 10 AND 24 FROM events",
    ),
]


def extended():
    for label, kind, domain, minimum, _, _, reference, candidate, control in SPECS:
        yield (
            label,
            {
                "tables": {
                    "events": {
                        "columns": {"id": "INTEGER", "x": kind},
                        "primary": "id",
                        "domains": {"id": [1, 2], "x": domain},
                    }
                },
                "rules": {"nonempty": "SELECT EXISTS(SELECT 1 FROM events)"},
                "reference": reference,
                "candidate": candidate,
            },
            minimum,
            control,
        )
