# Check a SQL contract over MCP

This optional 0.3.0 integration runs a local subprocess over standard input and output with the [official Python SDK](https://github.com/modelcontextprotocol/python-sdk). Version 0.2.0 does not include it. No HTTP server, database credentials or paid model is needed.

## Try it without a model

Use a clean Python 3.11+ virtual environment. Run these commands from the checkout with the environment activated.

~~~sh
python -m pip install '.[mcp]'
python mcp_demo.py
~~~

The demo launches the installed command, initializes a session, lists tools and prints three results plus replay SQL. Launching `grainwitness-mcp --demo` directly waits for a client. Use `python -m pip install '.[mcp,duckdb]'` to add DuckDB. A missing engine produces unknown.

### One tool, check_contract

| Arguments | Expected outcome on SQLite |
| --- | --- |
| `{"contract":"fanout"}` | fail, counterexample. One 3,500-cent order appears twice after joining shipments |
| `{"contract":"control"}` | pass, bounded_match. Sum each order once |
| `{"contract":"fanout","budget":1}` | unknown, inconclusive. Only the empty fixture was attempted |

Only contract is required. Optional backend is sqlite (default) or duckdb. Seed ranges from 0 to 2147483647 (default 17), max_rows from 0 to 8 (default 4) and budget from 1 to 10000 (default 10000). Unexpected keys, arbitrary SQL, paths, invalid contracts and out-of-range arguments are tool errors. Treat protocol errors, isError and unknown as inconclusive. Only pass means agreement within these domains and bounds.

Read `reply.structuredContent` for contract, outcome and reason. A failure has `evidence.fixture`, `evidence.expected`, `evidence.actual` and standalone `evidence.sql`. The SQL is returned as data. Review it before replaying on a fresh instance of the selected engine. Use a client that preserves large integers for exact amounts.

## Bring one reviewed synthetic case

Instead of --demo, start the process with `--trusted-contract /absolute/path/to/orders.json`. Review the complete file including rules and both queries first. The server reads one regular file up to 64 KiB at startup and exposes only `{"contract":"reviewed"}`. Restart after changing it. Never let the model select or edit the file, arguments or executable. If the host has file or terminal tools, isolate this server and its reviewed inputs from those tools. Keep approval prompts enabled.

**This is not a sandbox.** Do not run unreviewed model SQL. Use a disposable environment without credentials, sensitive files or network access. Client software may log or transmit the entire tool result, including the synthetic case. The tool accepts no connection, URL, SQL, command or file argument. It uses an in-memory engine and temporary worker storage. It does not save persistent evidence or connect to a production database. Never expose the process as a public service.

The worker has a 10-second timeout and the [trace worker limits](README.md#replay-an-agents-sql-on-two-engines). A busy server, oversized report (over 256 KiB before SDK formatting), unsupported result or worker failure yields unknown. Each request performs real search. The tool has no database discovery or general SQL interface.

## Client launch examples

Replace the executable with the installed absolute path from `command -v grainwitness-mcp` or `where.exe grainwitness-mcp`. Escape Windows backslashes in JSON. Merge just this server into your existing configuration. The test suite parses these snippets and starts their demo command with the local executable through the SDK. It does not exercise authenticated vendor applications.

### GitHub Copilot in VS Code

[VS Code MCP configuration](https://code.visualstudio.com/docs/copilot/customization/mcp-servers) in .vscode/mcp.json in a trusted workspace.

~~~json
{"servers":{"grainwitness":{"type":"stdio","command":"/absolute/path/to/.venv/bin/grainwitness-mcp","args":["--demo"]}}}
~~~

### Claude Code

[Claude Code MCP configuration](https://code.claude.com/docs/en/mcp) in a trusted project .mcp.json.

~~~json
{"mcpServers":{"grainwitness":{"type":"stdio","command":"/absolute/path/to/.venv/bin/grainwitness-mcp","args":["--demo"]}}}
~~~

### Codex

[Codex MCP configuration](https://developers.openai.com/codex/mcp/) in ~/.codex/config.toml.

~~~toml
[mcp_servers.grainwitness]
command = "/absolute/path/to/.venv/bin/grainwitness-mcp"
args = ["--demo"]
~~~

Run `python -m pip install '.[test,mcp,duckdb]'` and `python -m pytest -q test_mcp.py` for integration tests. The GitHub Actions job runs against an installed wheel.
