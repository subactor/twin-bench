# Ticket 011: Close nested dockuri input schemas, register twin-graph projection op, and add synthetic run-bundle example

- **ID**: ticket-011
- **Owner**: unresolved:human
- **Status**: IN_PROGRESS
- **Workflow state**: EDIT
- **Created**: 2026-12-30

## Goal and scope

Close all nested `inputSchema` objects in `operations/dockuri.json` (zero `$ref`,
recursive closure on both input and output schemas), register the fifth pure
operation `project_twin_graph_predictions`, add reproducible synthetic UriBench
run-bundle demonstration fixtures under `examples/`, and extend `tests/test_cli.py`
to enforce input schema closure, live validation, negative `{}` checks, and
byte-for-byte CLI reproduction.

Authorization: `SESSION_EXECUTION_AUTHORIZATION` recorded for Atlas r6.83 G13
hardening; independent review/merge remains owned by Local Validator `402bfeee`.

## Acceptance criteria

- [x] AC-01: All nested objects in `inputSchema` and `outputSchema` of `operations/dockuri.json` are recursively closed with zero `$ref` references.
- [x] AC-02: `project_twin_graph_predictions` is registered as the 5th pure catalog operation and `cotutorial repo-registry` reports 5 operations.
- [x] AC-03: `examples/uribench-run-bundle-spec.json` and `examples/uribench-run-bundle.json` are synthetic, hygiene-clean, reproducible byte-for-byte via CLI, and cross-verify against `wellmanifest/uribench`.
- [x] AC-04: `tests/test_cli.py` validates recursive input closure, negative `{}` rejection on every nested input object, live `project_twin_graph_predictions` input/output chaining, and byte-for-byte fixture reproduction.

## Tracking boundary

This directory contains the minimal reviewed intent. Optional participant prose
and raw command logs are not required delivery output.

<!-- ticket-radar:start -->
## Ticket Radar

Initial planned-scope estimate; advisory only, not execution or merge approval.

| Measure | Initial assessment |
| --- | --- |
| Impact score | 60/100 |
| Complexity | L |
| Estimated effort | 61 min |
| Planning budget | 30 min |
| Split recommended | yes |

Diagnostics: RADAR-ACCEPTANCE-MISSING, RADAR-BUDGET-EXCEEDED.
<!-- ticket-radar:end -->
