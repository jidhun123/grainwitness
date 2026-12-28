# GrainWitness Studio

Studio runs the same finite search as the CLI on your machine. You provide a metric definition, a second SQL query and small synthetic domains. Studio looks for the first disagreement in order of increasing total row count.

## Install this preview

Use a fresh virtual environment with Python 3.11+ and SQLite 3.37+. Git and internet access are needed for this checkout. The examples below use a POSIX shell.

~~~sh
git clone -b feature/local-studio https://github.com/jidhun123/grainwitness.git
cd grainwitness
python -m venv .venv
source .venv/bin/activate
python -m pip install .
grainwitness-studio
~~~

For an existing checkout, switch to the reviewed revision and install from that directory. You can also install directly without the example files using `python -m pip install 'git+https://github.com/jidhun123/grainwitness.git@feature/local-studio'`. Pin a reviewed commit instead of a branch in CI. This preview makes no assumption about PyPI availability. SQLite needs no UI or runtime packages. For DuckDB install `python -m pip install '.[duckdb]'` and restart Studio.

## Your first experiment

1. Open the printed private URL locally. Each launch has its own port and token. Refreshing removes access, so reopen the terminal link. Stop the process with Ctrl+C.
2. Expand **Edit synthetic tables & rules**. Each orders row has one of two IDs and amounts. Each shipment references an order. Review the rules and both SQL expressions before confirming trust.
3. Run the default example. At seed 17 the first witness contains one 3,500-cent order with two shipments. The join duplicates that amount. Download **evidence.json** for the full report and **repro.sql** to run on a fresh database of the selected engine.
4. Select the equivalent rewrite. A **bounded match** means all valid fixtures in this search matched. It cannot prove that the queries agree for other inputs.
5. Set budget to 1 for **unknown**. The empty fixture consumes the only attempt and violates the nonempty rule. Invalid SQL, unsupported types, missing engines and worker limits can also produce unknown. Malformed JSON produces an **input error**. Editing a field clears old results and requires a fresh trust confirmation.
6. Replace the tables and rules with your own small synthetic contract. Keep the schema format in [orders.json](orders.json) and enter the two queries separately. Changing examples replaces edits. See the [contract constraints](README.md#define-a-contract).

## Python API

Run from the checkout. This example expects a specific regression.

~~~python
from grainwitness import check, load

case = load("orders.json")
result = check(case, seed=17, max_rows=4, budget=10000)
assert result["status"] == "counterexample"
assert result["rows"] == 3
print(result["expected"], result["actual"])

control = dict(case, candidate="SELECT SUM(o.cents) FROM orders o")
assert check(control)["status"] == "bounded_match"
~~~

The direct API runs in process. Invalid experiments raise InvalidCase. Use the trace worker when a wall timeout is required.

## Gate a recorded tool call

For reviewed, trusted inputs, this is a complete shell step for a CI job after checkout and installation. The event in this repository is deliberately faulty. Replace it with a reviewed recording when adopting the gate. Require exit zero, including when a job runner treats skipped steps as success.

~~~sh
code=0
grainwitness-trace orders.json event.json --seed 17 > evidence.json || code=$?
case "$code" in
  0) echo "All valid fixtures in bounds matched" ;;
  1) echo "Metric regression, inspect evidence.json" ;;
  3) echo "Unknown, review the reason in evidence.json" ;;
  *) echo "Gate failed to run" ;;
esac
exit "$code"
~~~

Run `python -m pytest -q test_studio.py -k gate` with the test extra installed. The repository workflow runs these subprocess tests on every PR to main, checking the equivalent rewrite (0), faulty join (1) and exhausted budget (3). Keep sensitive evidence out of public logs and artifacts.

## Real dbt unit test

From the checkout, activate a separate clean virtual environment, install `dbt-core==1.12.8 dbt-duckdb==1.12.0` with pip and run `python dbt_demo.py`. The demo builds a disposable local project with synthetic parent views. It takes the trace's named input rows and scalar reference answer, maps the answer to the model's total column, then checks the dbt result file for exactly one failure followed by one pass. An unexpected result stops the demo. The two model definitions and type mapping are specific to this example. There is no automatic translation of arbitrary projects.

## Operational limits

**Single trusted user only. Never deploy, proxy, tunnel or share Studio.** Use a disposable account or environment with no secrets, private files or customer records. The worker inherits local privileges. A subprocess and SQL restrictions do not sandbox hostile queries. Never run unreviewed model output. Files you download contain the SQL, domains and results.

- The local server binds IPv4 loopback, checks host, origin, JSON type and a per-launch capability, and handles one request at a time. It stores no result history. UI assets are embedded. Browser extensions, terminal history and local processes are outside this protection.
- Requests are capped at 64 KiB. Each run uses a temporary directory and new in-memory engine, 10 seconds, at most 10,000 attempts, 8 total fixture rows and a 4 MiB worker report. Linux also limits worker address space to 4 GiB. See [backend differences](README.md#replay-an-agents-sql-on-two-engines).
- The [engine comparison](README.md#reproduce-the-engine-comparison) covers 24 curated query pairs at three seeds, including 36 fresh DuckDB script replays. It measures synthetic regressions only. This interface adds no new benchmark cases.
- To regenerate the [screenshot](studio.png), install the DuckDB extra and Playwright, run `python -m playwright install chromium`, then `python browser_demo.py` from the checkout. Set CHROMIUM to an existing compatible executable if needed. The script starts the installed command, tests all four states and replays the SQLite download. This optional check runs locally.

Studio and the examples were developed with AI assistance and use the repository's MIT license.
