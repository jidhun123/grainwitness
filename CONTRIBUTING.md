# Contributing to GrainWitness

Start with a metric you can explain by hand. A tiny synthetic example that exposes a wrong answer is useful even without a patch. Check [existing issues](https://github.com/jidhun123/grainwitness/issues) first. Use the bug form for incorrect behavior or the contract proposal for a new example. Coordinate changes to schemas, evidence fields or exit codes before implementation.

Never submit private traces, warehouse extracts, tokens or customer queries. A report can contain the full input contract. Review every rule and query before execution. Use a disposable local environment with no credentials. Never expose Studio publicly.

## Local checks

Use Python 3.11+ with SQLite 3.37+ and a fresh virtual environment. Run these from the repository root.

~~~sh
python -m pip install '.[test]' build
python -m pytest -q
python benchmark.py
python export_dataset.py > regenerated.jsonl
git diff --no-index synthetic-v2.jsonl regenerated.jsonl
python -m pip install '.[duckdb]'
python -m pytest -q
python parity.py
~~~

The first test run skips optional engine tests. The dataset diff should be empty unless a reviewed fixture change is intentional. Explain any change to labels or row bounds. For packaging changes, use a fresh checkout with no dist directory and run `python -m build` then `python smoke_install.py`. See [Studio verification](STUDIO.md) for optional browser and dbt checks.

## First changes worth making

These are proposals, not promises or assigned issues.

- **Better unknown results.** The trace API currently exposes a reason string. Propose a stable reason code alongside it for invalid SQL, unsupported types, timeout and exhausted budget. Keep exit 3 and test all four paths.
- **A composite-key contract.** Today each table has a single primary column. Start with a two-column synthetic example and define duplicate and NULL behavior before proposing a format extension. Require replay on both engines.
- **More precise dbt examples.** The demo names a single output column explicitly. Add a small example with two named outputs and an empty input. Verify types and expected rows with a local dbt unit test.

## Before opening a pull request

Keep changes focused. For a correctness fix, include a failing regression, the smallest fixture you can justify, a faulty query and an equivalent control. Record the seed, bounds, engine and expected result independently of the search. For a UI change, include a synthetic screenshot and check narrow widths. State what ran and what remains unverified. Disclose AI assistance and review the entire diff. Submit only work you can share under the [MIT license](LICENSE).
