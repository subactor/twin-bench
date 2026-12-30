# Ticket 005: Add read-only DockURI v1 catalog manifest for Twin Bench operations

- **ID**: ticket-005
- **Owner**: unresolved:human
- **Status**: IN_PROGRESS
- **Workflow state**: EDIT
- **Created**: 2026-12-30

## Goal and scope

Add a read-only `operations/dockuri.json` (`wellmanifest.dockuri/manifest/v1`) catalog exposing `score_predictions` and `build_uribench_binding` with recursively closed `outputSchema`s, plus stdlib tests in `tests/test_cli.py`.

## Acceptance criteria

- [ ] AC-01: `python3 -B -m unittest discover -s tests -v` passes with stdlib only.
- [ ] AC-02: CoTutorial `repo-registry` reports `2/2 closed` with zero open nested nodes, live return values validate under Draft 2020-12, and `./project/governance-check.sh --actor agent` + `wellman check` report zero errors.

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
| Estimated effort | 51 min |
| Planning budget | 30 min |
| Split recommended | yes |

Diagnostics: RADAR-ACCEPTANCE-MISSING, RADAR-BUDGET-EXCEEDED.
<!-- ticket-radar:end -->
