# Ticket 009: Add fail-closed Twin Graph to Twin Bench prediction adapter

- **ID**: ticket-009
- **Owner**: unresolved:human
- **Status**: IN_PROGRESS
- **Workflow state**: EDIT
- **Created**: 2026-12-30

## Goal and scope

`SESSION_EXECUTION_AUTHORIZATION`: user requested continuing Atlas r6.82 execution using `cotutorial` for decision and operational checks (`G13`↔`G15`).

Add a fail-closed, pure-stdlib `twin_bench/twin_graph_adapter.py` projection adapter (`project_twin_graph_predictions`) translating `twin-graph.read-only-assessment/v1` reports into `imported_unverified` prediction mappings compatible with `twin_bench.__main__.score` and `build_uribench_run_bundle`, plus 4 unit tests in `tests/test_twin_graph_adapter.py`. Never infer `VERIFIED_SOURCE` from graph `PASS` and never fabricate latencies or acceptance.

## Acceptance criteria

- [x] AC-01: Default projection maps every Twin Graph node to honest `UNKNOWN` with `latency_ms=None`, `evidence_mode="imported_unverified"`, `grants_execution_authority=False`, and `formal_acceptance=False`.
- [x] AC-02: Explicit `fail_label_map` allows mapping only existing `FAIL` nodes to `FAILURE_LABELS` (rejecting `VERIFIED_SOURCE`, non-`FAIL` targets, unknown nodes, and tampered/authority-claiming reports fail-closed).
- [x] AC-03: Full pure-stdlib unittest suite passes (`40 tests OK`), live read-only 3-way `twin-graph` → `twin-bench` → `uribench` interop passes with `production_gate="HOLD"`, governance check passes (`GOV-PASS 0`), `wellman check` reports `0` errors, and hygiene scan reports `0` host-path/secret hits.

## Tracking boundary

This directory contains the minimal reviewed intent. Optional participant prose
and raw command logs are not required delivery output.

<!-- ticket-radar:start -->
## Ticket Radar

Initial planned-scope estimate; advisory only, not execution or merge approval.

| Measure | Initial assessment |
| --- | --- |
| Impact score | 36/100 |
| Complexity | M |
| Estimated effort | 37 min |
| Planning budget | 30 min |
| Split recommended | yes |

Diagnostics: RADAR-ACCEPTANCE-MISSING, RADAR-BUDGET-EXCEEDED.
<!-- ticket-radar:end -->
