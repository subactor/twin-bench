# Ticket 001: Import Twin Bench offline prototype

- **ID**: ticket-001
- **Owner**: agent:codex
- **Status**: IN_PROGRESS
- **Workflow state**: PUBLICATION
- **Created**: 2026-12-30

## Goal and scope

Package the supplied offline scorer as twin-bench 0.1.0 for GitHub and PyPI.
Source ZIP SHA-256 `6a772ce862c5c89f92a92569afbc46b64cfc896f892a762d9ce3d89899970fa5`.
The supplied files match the r6.76 delta. Preserve the scoring rules, supplied tests,
fixtures and advisory backlog. Verify version reporting and the installed CLI.

## Acceptance criteria

- [x] AC-01: All supplied tests pass on Python 3.10 or later.
- [x] AC-02: Both synthetic series reproduce the reference JSON without granting authority or acceptance.
- [x] AC-03: The local governance check passes and the wheel exposes only the intended package and CLI.

[Docs and backlog](../../docs/README.md)

## Tracking boundary

This directory contains the minimal reviewed intent. Optional participant prose
and raw command logs are not required delivery output.

<!-- ticket-radar:start -->
## Ticket Radar

Initial planned-scope estimate; advisory only, not execution or merge approval.

| Measure | Initial assessment |
| --- | --- |
| Impact score | 68/100 |
| Complexity | L |
| Estimated effort | 102 min |
| Planning budget | 30 min |
| Split recommended | yes |

Diagnostics: RADAR-ACCEPTANCE-MISSING, RADAR-BUDGET-EXCEEDED.
<!-- ticket-radar:end -->

SESSION_EXECUTION_AUTHORIZATION covers the owner request on 2026-12-30 for
the public subactor/twin-bench repository and the twin-bench PyPI package
through Goal. A protected merge must precede package publication.
