# Ticket 007: Add fail-closed uribench run-bundle CLI option

- **ID**: ticket-007
- **Owner**: unresolved:human
- **Status**: IN_PROGRESS
- **Workflow state**: EDIT
- **Created**: 2026-12-30

## Goal and scope

`SESSION_EXECUTION_AUTHORIZATION`: user requested continuing Atlas r6.82 execution using `cotutorial` for decision and operational checks (`G13`).

Add a fail-closed `--uribench-run-bundle` CLI option to `twin_bench/__main__.py` that reads a closed JSON bundle specification and emits the paired `{"record": ..., "binding": ...}` output from `build_uribench_run_bundle`, keeping `--uribench-binding-context` and default multi-report CLI behavior unchanged. Add pure-stdlib CLI regression tests in `tests/test_uribench_binding.py`. Keep `G13` honestly observation-only (`HOLD`).

## Acceptance criteria

- [x] AC-01: `--uribench-run-bundle` enforces closed required/optional keys, rejects mutual use with `--uribench-binding-context`, and requires exactly one predictions file without printing a traceback on error.
- [x] AC-02: Valid `--uribench-run-bundle` output aligns `record["git_head"]` with `binding["conditions"]["source_revision"]` and `binding["record_digest"]` with `canonical_digest(record)`, leaves unset metrics as `None`, omits unset optional string/boolean fields, and rejects synthetic `verdict="fixed"` and unknown keys fail-closed.
- [x] AC-03: Pure-stdlib unit suite passes cleanly (`-B -W error::ResourceWarning`), external read-only CLI-to-`wellmanifest/uribench` `compare()` and conformance interop checks pass with `production_gate="HOLD"`, and hygiene scan reports `0` host-path/secret hits.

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
