# GrainWitness

Find a small database where two SQL queries return different answers. Use it to test a metric written by an analyst, an application or an AI agent. Python 3.11+ with SQLite 3.37+, no runtime dependencies, no network or model required.

[Run the offline notebook](Replay.ipynb) · [Dataset card](DATASET.md) · [12 synthetic examples](synthetic-v2.jsonl)

Download Replay.ipynb and use Run All in Jupyter, Colab or Kaggle with a CPU Python kernel. The notebook embeds three verified examples and needs no network once opened.

## One order, two shipments

A dashboard sums order revenue after joining shipments. The SQL runs without errors. On a sample where each order ships once, it even returns the right number.

[Try the case](orders.json) with a different shipping pattern. With seed 17 the smallest failing database contains three rows.

| orders.id | orders.cents | shipment IDs |
| --- | ---: | --- |
| 2 | 3500 | 10, 11 |

~~~sql
-- Count each order once
SELECT SUM(cents) FROM orders;

-- Counts an order once per matching shipment
SELECT SUM(cents) FROM orders
LEFT JOIN shipments ON shipments.order_id = orders.id;
~~~

The first query returns **3500** and the second **7000**. Joining distinct order IDs fixes this example. Using SUM(DISTINCT cents) introduces another bug when different orders cost the same amount. The benchmark includes both cases.

## Run locally

From the repository root, choose a new output directory for each run. The first command intentionally exits with code 1.

~~~sh
python grainwitness.py orders.json --seed 17 --out evidence
cat evidence/report.md
sqlite3 :memory: < evidence/repro.sql
~~~

The optional SQLite shell prints two passing assertions, then 3500 and 7000. With Python alone, replay the SQL using the standard library in a fresh in-memory connection.

~~~python
import sqlite3
from pathlib import Path

db = sqlite3.connect(":memory:")
db.executescript(Path("evidence/repro.sql").read_text(encoding="utf8"))
print(db.execute("SELECT * FROM shipments").fetchall())
db.close()
~~~

The directory includes a Markdown summary and evidence.json with the original contract, versions, bounds, counts and, on disagreement, the fixture, both results and replay SQL. The standalone repro.sql is written only on disagreement. Use the Python API for tests or install the console command with `python -m pip install .`.

~~~python
from grainwitness import check, load

def test_revenue():
    case = load("orders.json")
    case["candidate"] = """
        SELECT SUM(cents) FROM orders
        LEFT JOIN (SELECT DISTINCT order_id FROM shipments) s
          ON s.order_id = orders.id
    """
    result = check(case, seed=17)
    assert result["status"] == "bounded_match", result
~~~

| Exit | Outcome | Meaning |
| ---: | --- | --- |
| 0 | bounded_match | At least one valid fixture checked and the bounded search completed |
| 1 | counterexample | A smaller row count cannot distinguish the queries under these bounds |
| 2 | error | Invalid input, unsupported query, no valid fixtures in the completed search or file error |
| 3 | inconclusive | Attempt budget exhausted. Increase it or narrow the domains |

## Define a contract

Copy [orders.json](orders.json). Use synthetic values only.

- Each table declares columns, a single primary key and a finite domain per column. Use lowercase ASCII identifiers starting with a letter. Types are INTEGER and TEXT. Append ? to allow nulls and include null in the domain. Use integer cents and ISO dates.
- Map child columns to parent table names under foreign. References target the parent's primary key. Deferred constraints allow child rows to appear first.
- Optional named rules are SQL assertions returning exactly one integer 1 or 0. False excludes a fixture. Use rules to express constraints such as requiring a paid order. A rule that excludes refunds will also hide refund bugs.
- Supply one deterministic SQLite SELECT or read-only WITH query each for reference and candidate. Compare equal-width unordered bags by position, retaining duplicates and NULLs. Aliases and output order are ignored. Only integer, text and NULL results are supported. Avoid ambiguous GROUP BY, unordered LIMIT and order-dependent expressions. A reference is an assumption and can itself be wrong.

## Search and limits

The generator forms each table's Cartesian product of domains, then shuffles the combined pool with a local seeded RNG. It enumerates subsets from zero rows upward. Each subset runs in a fresh transaction. Primary keys, foreign keys and assertions filter invalid states. Both queries run on the same state before rollback.

This order minimizes total row count directly, including for nonmonotone rules. There is no guarantee about simplest values, explanations, states outside the specified domains or correctness on another engine. Preserve the case's JSON key order, seed and Python/SQLite versions for repeatable tie breaking. Replay the saved SQL for the exact witness.

Search cost grows combinatorially. The pool is capped at 32 rows. Defaults are `--max-rows 4 --budget 10000 --seed 0`. Invalid states consume attempts too. A query can return up to 1,000 rows and 32 columns. A small function allowlist (FUNCTIONS in grainwitness.py), SQLite authorizer, size limits and progress handler reject unsupported operations.

**Trusted local inputs only.** These checks are not a sandbox. Review generated SQL before running it. For untrusted agent output use separate disposable workers with external memory, time, filesystem and network restrictions. Evidence includes SQL and domain values verbatim. Never put credentials, employer exports or customer data in a case.

## Reproduce the measurements

~~~sh
python -m pip install '.[test]'
python -m pytest -q
python benchmark.py > my-run.json
~~~

[Raw run](benchmark.json) · [Harness](benchmark.py) · [Tests](test_grainwitness.py)

| Hand-written fault | Smallest total rows |
| --- | ---: |
| Shipment fanout | 3 |
| Inner join drops an unshipped order | 1 |
| Equal prices collapsed by DISTINCT | 2 |
| COUNT(column) ignores NULL | 1 |
| ABS reverses a refund | 1 |
| Inclusive upper date boundary | 1 |
| Repeat customer counted twice | 2 |
| Blank code treated as present | 1 |
| Zero balance excluded | 1 |
| NULL in an exclusion list | 1 |
| Highest balance mistaken for latest | 2 |
| Per-event threshold instead of total | 2 |

An ordinary one-row-per-table baseline missed all 12 intentionally selected faults. Search found all 12 and matched all 12 equivalent controls under the declared bounds, repeated at seeds 0, 17 and 91. That is 24 query pairs and 72 runs. The six new cases also have independently specified scalar labels in [extended_cases.py](extended_cases.py). Seeds change enumeration order, not sample size. The harness checks each witness on a new SQLite connection independently of the search evaluator and compares its row count with a hand-labelled minimum.

This is a small, author-designed regression study. It has no independent external review and estimates neither production accuracy nor superiority to another tool. Wall time is environment-specific. The tests also exercise a separate two-child join, malformed input, output protection and incomplete searches.

### Packaging checks

In a fresh checkout, run `python -m pip install build`, `python -m build` and `python smoke_install.py`. Each distribution is installed into a separate temporary environment outside the source tree. The smoke test checks imports and both CLI outcomes. Build dependencies may require network access. The [CI workflow](.github/workflows/quality.yml) runs on Linux with Python 3.11, 3.12 and 3.14.

## Related work and scope

[Distilled SQL test suites](https://github.com/taoyds/test-suite-sql-eval) evaluate queries across databases. [X-Data](https://www.cse.iitb.ac.in/infolab/Data/Courses/CS632/2014/Papers/xdata-short-icde10.pdf) generates data for SQL mutations. [VeriEQL](https://arxiv.org/abs/2403.03193) studies bounded verification with constraints. This small implementation uses direct SQLite execution and explicit finite domains. It makes no novelty claim.

[BIRD](https://arxiv.org/abs/2305.03111) and [Spider 2.0](https://arxiv.org/abs/2411.07763) measure broader text-to-SQL tasks. [evaldata](https://github.com/monospaceai/evaldata) supports warehouse comparisons and pytest. [LedgerBench](https://github.com/kartikeyamandhar/ledgerbench) evaluates analytics agents and [SQLSure](https://github.com/sqlsure/sqlsure) inspects SQL statically. Here the deliverable is a tiny executable failure for one specific contract.

The Python functions separate domain compilation, transaction execution, comparison and evidence rendering. A future adapter could accept SQL from a recorded agent trace and return evidence to an evaluator. Stateful API replay, ADK, MCP and other SQL dialects are outside this release.

## Contributing

For a bug, include a synthetic contract, engine versions, seed, expected outcome and a failing test. Keep fixtures small, disclose AI assistance and review changes before submission. Please discuss changes to the case format first.

MIT licensed. OpenAI Codex assisted with design, implementation, tests, benchmark and documentation.

## Synthetic dataset export

Run `python export_dataset.py > examples.jsonl` from this checkout. Each of the twelve lines is a separately verified example at seed 17. The scenarios and labels were authored for this project with AI assistance. All rows are generated locally from hand-selected domains. No external benchmark records or customer data were copied. The code and generated examples share the [MIT license](LICENSE). Include the copyright and permission notice when redistributing.

Each record includes an ID, fault family, license, seed, row bound, minimum row count, three SQL strings (reference, faulty candidate, equivalent control) and executable repro_sql. The contract and two result matrices are serialized as JSON strings in contract_json, expected_json and actual_json so schema differences do not require nested dataset types. The first two SQL assertions in the orders example are business rules. The expected result belongs to the reference and control, the actual result to the candidate.

~~~python
import json
from pathlib import Path
from export_dataset import verify

for line in Path("examples.jsonl").read_text(encoding="utf8").splitlines():
    verify(json.loads(line))
~~~

Only run trusted exports. Verification executes embedded SQL. These twelve examples are debugging fixtures with visible answers. They are unsuitable as a hidden evaluation split. A future Harbor task could provide the schema and candidate as input and keep reference checks in a separate evaluator. No hosted dataset, agent environment or RL integration is required.
