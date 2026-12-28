"""End-to-end tests of the optional server. Install .[mcp,test] first."""

import asyncio
import json
import shutil
import sqlite3
import subprocess
import sys
import tomllib
from contextlib import closing
from pathlib import Path

import pytest

from grainwitness import load
from gw_mcp import FANOUT, contracts

ROOT = Path(__file__).resolve().parent


def test_packaged_example():
    assert FANOUT == load(ROOT / "orders.json")


def test_server_needs_explicit_mode(tmp_path):
    for args in [
        [],
        ["--trusted-contract", "relative.json"],
        ["--demo", "--trusted-contract", "other"],
    ]:
        p = subprocess.run(
            [sys.executable, str(ROOT / "gw_mcp.py"), *args],
            cwd=tmp_path,
            capture_output=True,
            timeout=10,
            check=False,
        )
        assert p.returncode == 2 and not p.stdout


def test_invalid_startup_file(tmp_path):
    path = tmp_path / "contract.json"
    for bad in ['{"tables":{},"tables":{}}', " " * 65537, '{"candidate":"SELECT 1"}']:
        path.write_text(bad)
        with pytest.raises(ValueError):
            contracts(path)


async def session(options, exercise):
    from mcp import ClientSession, StdioServerParameters
    from mcp.client.stdio import stdio_client

    params = StdioServerParameters(command=options["command"], args=options["args"])
    async with (
        stdio_client(params) as (reader, writer),
        ClientSession(reader, writer) as client,
    ):
        await client.initialize()
        tools = (await client.list_tools()).tools
        assert [t.name for t in tools] == ["check_contract"]
        assert tools[0].inputSchema["additionalProperties"] is False
        await exercise(client, tools[0].inputSchema["properties"]["contract"]["enum"])


def launch(args, exercise):
    pytest.importorskip("mcp")
    command = shutil.which("grainwitness-mcp")
    assert command, "install the MCP extra and activate its environment"
    asyncio.run(
        asyncio.wait_for(
            session({"command": command, "args": args}, exercise), timeout=60
        )
    )


def test_stdio_demo():
    async def exercise(client, names):
        assert names == ["fanout", "control"]
        for bad in [
            {},
            {"contract": "reviewed"},
            {"contract": "fanout", "sql": "SELECT 1"},
            {"contract": "fanout", "path": "orders.json"},
            {"contract": "fanout", "budget": 10001},
            {"contract": "fanout", "backend": "remote"},
            {"contract": "fanout", "seed": True},
        ]:
            assert (await client.call_tool("check_contract", bad)).isError
        assert (await client.call_tool("run_sql", {})).isError
        for name, kwargs, expected in [
            ("fanout", {}, "fail"),
            ("control", {}, "pass"),
            ("fanout", {"budget": 1}, "unknown"),
        ]:
            reply = await client.call_tool(
                "check_contract", {"contract": name, **kwargs}
            )
            assert not reply.isError
            report = reply.structuredContent
            assert report["outcome"] == expected
            if expected == "fail":
                e = report["evidence"]
                assert (e["rows"], e["expected"], e["actual"]) == (
                    3,
                    [[3500]],
                    [[7000]],
                )
                with closing(sqlite3.connect(":memory:")) as db:
                    db.executescript(e["sql"])
                    assert db.execute(FANOUT["candidate"]).fetchall() == [(7000,)]

    launch(["--demo"], exercise)


def test_stdio_reviewed(tmp_path):
    path = tmp_path / "case.json"
    path.write_text(json.dumps(dict(FANOUT, candidate="SELECT 9")))

    async def exercise(client, names):
        assert names == ["reviewed"]
        path.unlink()
        assert (
            await client.call_tool("check_contract", {"contract": "fanout"})
        ).isError
        reply = await client.call_tool("check_contract", {"contract": "reviewed"})
        assert reply.structuredContent["evidence"]["actual"] == [[9]]
        assert not list(tmp_path.iterdir())

    launch(["--trusted-contract", str(path)], exercise)


def test_stdio_duckdb():
    duckdb = pytest.importorskip("duckdb")

    async def exercise(client, names):
        for name, outcome in [("fanout", "fail"), ("control", "pass")]:
            reply = await client.call_tool(
                "check_contract", {"contract": name, "backend": "duckdb"}
            )
            report = reply.structuredContent
            assert report["outcome"] == outcome
            if outcome == "fail":
                with duckdb.connect(config={"enable_external_access": False}) as db:
                    assert db.execute(report["evidence"]["sql"]).fetchall() == [(7000,)]

    launch(["--demo"], exercise)


def test_documented_launchers():
    pytest.importorskip("mcp")
    docs = (ROOT / "MCP.md").read_text()
    configs = [json.loads(s.split("~~~")[0]) for s in docs.split("~~~json\n")[1:]]
    options = [
        configs[0]["servers"]["grainwitness"],
        configs[1]["mcpServers"]["grainwitness"],
        tomllib.loads(docs.split("~~~toml\n")[1].split("~~~")[0])["mcp_servers"][
            "grainwitness"
        ],
    ]

    async def exercise(client, names):
        assert names == ["fanout", "control"]

    for config in options:
        assert config[
            "command"
        ] == "/absolute/path/to/.venv/bin/grainwitness-mcp" and config["args"] == [
            "--demo"
        ]
        launch(config["args"], exercise)
