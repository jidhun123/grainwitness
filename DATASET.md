---
license: mit
language:
- en
size_categories:
- n<1K
tags:
- sql
- synthetic
- regression-testing
configs:
- config_name: default
  data_files:
  - split: test
    path: synthetic-v2.jsonl
---

# GrainWitness synthetic SQL counterexamples · v2

Twelve public debugging examples, one per fault family. All data is synthetic. The contracts, queries and expected minima were hand-specified with AI assistance for GrainWitness. No employer, customer, scraped or third-party benchmark data. The MIT license in LICENSE applies to these records. Retain its notice on redistribution.

## Contents

Each JSON line has a versioned id, family, license, seed (17), max_rows (4), rows (minimum within the supplied domains), contract_json (schema, domains, rules and two queries), reference_sql, candidate_sql, control_sql, expected_json, actual_json and repro_sql. The *_json fields are JSON strings. Parse them with json.loads. The matrices contain the reference and faulty results respectively. The control must agree with the reference on the example. NULL maps to JSON null.

v1 had six families. v2 preserves those scenarios and adds repeat customers, blank codes, zero balances, NULL-sensitive exclusion, latest balances and tier thresholds. IDs use a dataset version independent of the Python package. There is a single test split. Labels, SQL and solutions are visible. Avoid model ranking, training claims and hidden-test claims. No external review.

## Reproduce offline

From a matching source checkout, run these commands with Python 3.12 and SQLite 3.37+.

~~~sh
python export_dataset.py > rebuilt.jsonl
python -c "from pathlib import Path as P; assert P('rebuilt.jsonl').read_bytes() == P('synthetic-v2.jsonl').read_bytes()"
~~~

The exporter replays every witness in a fresh database and checks relationships, assertions, reference, candidate and control. The notebook replays three records. Only execute trusted scripts in disposable environments. Different runtime versions may change the choice among equally small witnesses.

For a future dataset release, place this card as README.md alongside LICENSE and synthetic-v2.jsonl. Record the exact Git revision in the release notes. No hosted copy is implied.
