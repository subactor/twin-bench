# Ticket 003: Configure Goal delivery and require verified Python builds for Twin Bench

- **ID**: ticket-003
- **Owner**: agent:codex
- **Status**: IN_PROGRESS
- **Workflow state**: PUBLICATION
- **Created**: 2026-12-30

## Goal and scope

Configure the authorized Goal workflow for twin-bench. Require the distribution
test alongside both existing governance jobs. Build Python packages only from
reviewed source and use the explicit publish-only mode for PyPI.

SESSION_EXECUTION_AUTHORIZATION covers the public repository and PyPI release
of twin-bench via Goal. No changes to other release channels or projects.

## Acceptance criteria

- [x] AC-01 The delivery configuration permits protected pull requests and a separate PyPI publication.
- [x] AC-02 Both governance jobs and the Python distribution test are declared as required checks.
- [x] AC-03 Goal verifies the delivery policy and the local governance check passes.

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
| Estimated effort | 47 min |
| Planning budget | 30 min |
| Split recommended | yes |

Diagnostics: RADAR-ACCEPTANCE-MISSING, RADAR-BUDGET-EXCEEDED.
<!-- ticket-radar:end -->
