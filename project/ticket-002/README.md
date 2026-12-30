# Ticket 002: Verify repository integrity and both Python distributions in CI

- **ID**: ticket-002
- **Owner**: agent:codex
- **Status**: IN_PROGRESS
- **Workflow state**: PUBLICATION
- **Created**: 2026-12-30

## Goal and scope

Add a read-only GitHub Actions job named test. Verify all managed files and
the project version on the initial repository. When the package lands, test
the offline scorer and both installable formats away from the source tree.
Reject deletion of package metadata or partial imports.

SESSION_EXECUTION_AUTHORIZATION covers the requested public GitHub and PyPI
delivery of twin-bench. CI may verify distributions only. Publication remains
a separate Goal operation after independent review.

## Acceptance criteria

- [x] AC-01 The job verifies the version and hashes of the governed seed files.
- [x] AC-02 The distribution check runs the tests, builds both package formats and verifies the installed CLI against the reference report.
- [x] AC-03 Workflow syntax and the local governance check pass.

## Tracking boundary

This directory contains the minimal reviewed intent. Optional participant prose
and raw command logs are not required delivery output.

<!-- ticket-radar:start -->
## Ticket Radar

Initial planned-scope estimate; advisory only, not execution or merge approval.

| Measure | Initial assessment |
| --- | --- |
| Impact score | 48/100 |
| Complexity | M |
| Estimated effort | 44 min |
| Planning budget | 30 min |
| Split recommended | yes |

Diagnostics: RADAR-ACCEPTANCE-MISSING, RADAR-BUDGET-EXCEEDED.
<!-- ticket-radar:end -->
