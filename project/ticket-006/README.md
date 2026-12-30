# Ticket 006: Add fail-closed uribench execution-record and run-bundle adapter

- **ID**: ticket-006
- **Owner**: unresolved:human
- **Status**: IN_PROGRESS
- **Workflow state**: EDIT
- **Created**: 2026-12-30

## Goal and scope

`SESSION_EXECUTION_AUTHORIZATION`: user requested continuing Atlas r6.82 execution using `cotutorial` for decision and operational checks (`G13`).

Add a fail-closed `uribench.execution-record/v1` emitter and paired `build_uribench_run_bundle` helper to `twin_bench/uribench_binding.py` (keeping `build_uribench_binding` behavior unchanged), plus pure-stdlib regression tests in `tests/test_uribench_binding.py`. Never fabricate metrics, model provenance, or independent verification; keep `G13` honestly observation-only.

## Acceptance criteria

- [x] AC-01: `build_uribench_execution_record` emits schema-valid `uribench.execution-record/v1` with `authority=observation_only_no_execution_grant`, rejects synthetic reports claiming `verdict="fixed"`, omits unset optional string/boolean fields, and leaves unset metrics as `None` (no fabrication).
- [x] AC-02: `build_uribench_run_bundle` binds `binding["record_digest"]` to `canonical_digest(record)`, aligns `record["git_head"]` with `binding["conditions"]["source_revision"]`, and rejects conflicting `context["record_digest"]`.
- [x] AC-03: Pure-stdlib unit test suite passes cleanly (`-B -W error::ResourceWarning`), external read-only interop check against `wellmanifest/uribench` passes without `BindingError` or `record_mismatch`, and hygiene scan reports `0` host-path/secret hits.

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
