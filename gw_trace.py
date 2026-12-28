"""Check a single reviewed SQL tool call from a recorded model event."""

import argparse
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

from grainwitness import check, require, unique


def extract(event, tool):
    require(isinstance(event, dict), "expected event object")
    content = event.get("content")
    require(
        isinstance(content, dict) and content.get("role") == "model",
        "expected model content",
    )
    parts = content.get("parts")
    require(isinstance(parts, list), "expected parts")
    calls = []
    for part in parts:
        require(isinstance(part, dict), "expected part object")
        if "functionCall" in part or "function_call" in part:
            require(
                "functionCall" in part and "function_call" not in part,
                "use camelCase functionCall",
            )
            call = part["functionCall"]
            require(
                isinstance(call, dict) and isinstance(call.get("name"), str),
                "invalid functionCall",
            )
            if call["name"] == tool:
                calls.append(call.get("args"))
    require(
        len(calls) == 1 and isinstance(calls[0], dict),
        "expected exactly one matching tool call",
    )
    require(
        set(calls[0]) == {"sql"} and isinstance(calls[0]["sql"], str),
        "expected only a sql string",
    )
    return calls[0]["sql"]


def fixture_inputs(result):
    tables = result["case"]["tables"]
    return [
        {
            "input": f"ref('{name}')",
            "rows": [
                dict(zip(t["columns"], row, strict=True))
                for table, row in result["fixture"]
                if table == name
            ],
        }
        for name, t in tables.items()
    ]


def worker():
    try:
        if sys.platform.startswith("linux"):
            import resource

            limit = 4 * 1024**3
            resource.setrlimit(resource.RLIMIT_AS, (limit, limit))
            resource.setrlimit(resource.RLIMIT_FSIZE, (4 * 1024**2, 4 * 1024**2))
        case, event, tool, options = json.load(sys.stdin)
        require(isinstance(case, dict), "expected case object")
        result = check(dict(case, candidate=extract(event, tool)), **options)
        outcome = {
            "bounded_match": "pass",
            "counterexample": "fail",
            "inconclusive": "unknown",
        }[result["status"]]
        report = {"outcome": outcome, "reason": result["status"], "evidence": result}
        if outcome == "fail":
            report["given"] = fixture_inputs(result)
        print(json.dumps(report))
    except Exception as exc:  # noqa: BLE001 - worker failures must never pass
        print(
            json.dumps(
                {
                    "outcome": "unknown",
                    "reason": f"{type(exc).__name__}: {str(exc)[:500]}",
                }
            )
        )


def assess(
    case,
    event,
    *,
    tool="execute_sql",
    backend="sqlite",
    seed=0,
    max_rows=4,
    budget=10000,
    timeout=15,
):
    options = {"backend": backend, "seed": seed, "max_rows": max_rows, "budget": budget}
    meta = dict(format_version=1, tool=tool, timeout_seconds=timeout, **options)
    try:
        require(0 < timeout <= 120, "timeout must be in (0,120]")
        payload = json.dumps([case, event, tool, options], allow_nan=False).encode()
        require(len(payload) <= 1024**2, "request exceeds 1 MiB")
        with tempfile.TemporaryDirectory() as work, tempfile.TemporaryFile() as output:
            proc = subprocess.run(
                [sys.executable, str(Path(__file__).resolve()), "--worker"],
                input=payload,
                check=False,
                cwd=work,
                stdout=output,
                stderr=subprocess.DEVNULL,
                timeout=timeout,
                env={**os.environ, "OPENBLAS_NUM_THREADS": "1", "PYTHONPATH": ""},
            )
            require(proc.returncode == 0, f"worker exit {proc.returncode}")
            output.seek(0)
            data = output.read(4 * 1024**2 + 1)
            require(len(data) <= 4 * 1024**2, "report exceeds 4 MiB")
            return dict(meta, **json.loads(data))
    except subprocess.TimeoutExpired:
        return dict(meta, outcome="unknown", reason="timeout")
    except (ValueError, OSError, TypeError, RecursionError) as exc:
        return dict(meta, outcome="unknown", reason=str(exc))


def read(path):
    with path.open("rb") as f:
        data = f.read(1024**2 + 1)
    require(len(data) <= 1024**2, "input exceeds 1 MiB")
    return json.loads(data, object_pairs_hook=unique)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("case", type=Path)
    parser.add_argument("event", type=Path)
    parser.add_argument("--tool", default="execute_sql")
    parser.add_argument("--backend", choices=["sqlite", "duckdb"], default="sqlite")
    for name, default in [
        ("timeout", 15),
        ("seed", 0),
        ("max-rows", 4),
        ("budget", 10000),
    ]:
        parser.add_argument("--" + name, type=int, default=default)
    args = vars(parser.parse_args(argv))
    try:
        report = assess(read(args.pop("case")), read(args.pop("event")), **args)
    except (OSError, ValueError, RecursionError) as exc:
        report = {"format_version": 1, "outcome": "unknown", "reason": str(exc)}
    print(json.dumps(report, indent=2))
    return {"pass": 0, "fail": 1, "unknown": 3}[report["outcome"]]


if __name__ == "__main__":
    if sys.argv[1:] == ["--worker"]:
        worker()
    else:
        raise SystemExit(main())
