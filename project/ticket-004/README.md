# Ticket 004: Add fail-closed native UriBench benchmark-binding/v1 adapter

- **ID**: ticket-004
- **Owner**: unresolved:human
- **Status**: IN_PROGRESS
- **Workflow state**: EDIT
- **Created**: 2026-12-30

## Goal and scope

Add a pure-stdlib, fail-closed `wellmanifest.uribench/benchmark-binding/v1` adapter (`twin_bench/uribench_binding.py`) and optional `--uribench-binding-context` CLI flag (`twin_bench/__main__.py`) with regression tests (`tests/test_uribench_binding.py`), keeping default CLI output byte-for-byte identical to `examples/report.json`.

## Acceptance criteria

- [ ] AC-01: `python3 -B -m unittest discover -s tests -v` passes with stdlib only.
- [ ] AC-02: Default CLI output matches `examples/report.json` byte-for-byte, and emitted bindings pass `wellmanifest/uribench` conformance + Draft 2020-12 schema checks.
- [ ] AC-03: `./project/governance-check.sh --actor agent` and `wellman check` report zero errors.

## Tracking boundary

This directory contains the minimal reviewed intent. Optional participant prose
and raw command logs are not required delivery output.

<!-- ticket-radar:start -->
## Ticket Radar

Initial planned-scope estimate; advisory only, not execution or merge approval.

| Measure | Initial assessment |
| --- | --- |
| Impact score | 52/100 |
| Complexity | M |
| Estimated effort | 54 min |
| Planning budget | 30 min |
| Split recommended | yes |

Diagnostics: RADAR-ACCEPTANCE-MISSING, RADAR-BUDGET-EXCEEDED.
<!-- ticket-radar:end -->
