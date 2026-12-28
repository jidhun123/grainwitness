---
name: Synthetic contract proposal
about: Suggest a reproducible analytics failure and a correct control
title: "[Contract] "
---

## Metric and grain

What does one row represent? Which business rule is easy to violate? Check existing cases for duplicates.

## Hand-checked fixture

Use invented values only. Give table columns, keys, tiny domains and the smallest input rows that expose the error. Explain why fewer rows cannot expose it.

## SQL and expected answers

Include the reference, faulty SQL and equivalent control. State expected results, engine differences, seed and search limits. Do not include real production SQL or data.
