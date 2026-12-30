# Ticket 008: Register uribench execution-record and run-bundle ops in DockURI manifest

- **ID**: ticket-008
- **Owner**: unresolved:human
- **Status**: IN_PROGRESS
- **Workflow state**: EDIT
- **Created**: 2026-12-30

## Goal and scope

`SESSION_EXECUTION_AUTHORIZATION`: user requested continuing Atlas r6.82 execution using `cotutorial` for decision and operational checks (`G13`).

Expose Twin Bench's two new pure UriBench helpers (`build_uribench_execution_record`, `build_uribench_run_bundle`) in the read-only `operations/dockuri.json` catalog (`wellmanifest.dockuri/manifest/v1`) with zero `$ref` and recursively closed Draft 2020-12 schemas, plus pure-stdlib live-output schema regression tests in `tests/test_cli.py`. Do not touch `twin_bench/*.py`, `VERSION`, `pyproject.toml`, or `dist/`.

## Acceptance criteria

- [x] AC-01: `operations/dockuri.json` registers all 4 pure operations (`score_predictions`, `build_uribench_binding`, `build_uribench_execution_record`, `build_uribench_run_bundle`) with unique URIs, zero `$ref`, and recursively closed Draft 2020-12 `inputSchema`/`outputSchema`.
- [x] AC-02: Pure-stdlib test suite in `tests/test_cli.py` invokes all 4 callables via `runtimeRef` and validates returned keys, required keys, and consts against each operation's `outputSchema`.
- [x] AC-03: `cotutorial repo-registry` reports `operations: 4`, governance check passes (`GOV-PASS 0`), `wellman check` reports `0` errors, and hygiene scan reports `0` host-path/secret hits.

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
