# Evaluation methodology — pilot

Evaluation compares the exact ordered SQL result to the independently generated Python
oracle. Both column names must match the public contract; regions must be text and cents
must be integers. Rows must match the oracle exactly. Multiple SQL formulations are
accepted if they return the correct result. Score = 1 for a correct result, otherwise 0.
No partial credit is implemented in this release.

Candidate SQL is executed in read-only SQLite using a restricted authorizer, selected
function allowlist, progress handler, SQL length limit, SQLite value length limit and row
cap. The reference is scored using the same query path. Independent controls test specified
faults; the result contains a generic reason and does not reveal expected rows.

Future benchmarking must evaluate independent agent submissions in isolated environments
and record model provider/version, task IDs, dataset snapshot, agent trajectories, tool
budgets, run seed, time, tokens and costs. Use paired task comparisons and report uncertainty
appropriately. Do not treat known-correct reference and deliberately incorrect control
queries as competing agents or leaderboard entries.

A correct hard-coded answer would pass this exact-output scorer. Counterfactual datasets,
cross-instance checks, family-disjoint evaluation, and process-level isolation will be
required to evaluate and mitigate reward hacking. See SECURITY.md.


## v0.2 compatibility and resource contracts

The pilot now explicitly binds the evaluation rubric and private oracle to the
public contract digest. The reference and candidate SQL use the same declared,
supported SQL-byte/result-row/nominal-time budget; memory and token limits are
rejected for this runner. The generic rubric can represent partial credit, but
the implemented pilot requires all-or-nothing exact scoring. The migration study
compares legacy/current/migrated scores on fixed queries; it is not an agent benchmark.


## Milestones 3–7: catalog executable scoring

SQL uses exact column names/types/ordered rows with numeric averages compared at
1e-9 relative and absolute tolerance. Python case-level partial credit counts exact
structured-result matches on public and hidden cases; passing requires every case.
The generated reference must pass twice under its supported budget. Buggy starter
and constant-public-answer controls must fail, or the task is not admitted. JSON
report is exact structured output, with mismatching/empty output controls. An
offline response status/body is checked by the API contract family, not a real
network endpoint. A standalone file-state hash comparator has dedicated tests.

These comparisons are controls, not AI model runs. A repeated same-family template,
known generator, exact expected output and accessible researcher artifacts make the
pilot unsuitable as a hidden benchmark. No performance-based score beyond time limits
or actual reward-hacking immunity is claimed.
