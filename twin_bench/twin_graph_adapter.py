# SPDX-License-Identifier: Apache-2.0
"""Fail-closed projection adapter from Twin Graph assessments to Twin Bench predictions.

Translates a ``twin-graph.read-only-assessment/v1`` report into an
``imported_unverified`` prediction document consumable by
``twin_bench.__main__.score``. Never infers ``VERIFIED_SOURCE`` from a graph
``PASS`` state and never fabricates latencies or independent acceptance.
"""

from __future__ import annotations

import math
from collections.abc import Mapping
from typing import Any

TWIN_GRAPH_SCHEMA = "twin-graph.read-only-assessment/v1"
AUTHORITY = "observation_only_no_execution_grant"

GRAPH_STATES = frozenset({"PASS", "FAIL", "UNKNOWN"})
FAILURE_LABELS = frozenset(
    {
        "VERSION_DRIFT",
        "MISSING_EVIDENCE",
        "CONTRACT_MISMATCH",
        "ENVIRONMENT_FAILURE",
        "UNKNOWN",
    }
)
VALID_LABELS = FAILURE_LABELS | frozenset({"VERIFIED_SOURCE"})


def _require_nonempty_str(value: Any, label: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{label} must be a non-empty string")
    return value


def _check_cutoff(cutoff: Any) -> str | int | float:
    if isinstance(cutoff, bool):
        raise ValueError("invalid cutoff")
    if isinstance(cutoff, str):
        if not cutoff.strip():
            raise ValueError("invalid cutoff")
        return cutoff
    if isinstance(cutoff, (int, float)) and math.isfinite(cutoff):
        return cutoff
    raise ValueError("invalid cutoff")


def _check_graph_report(graph_report: Any) -> tuple[str, str, Mapping[str, Any]]:
    if not isinstance(graph_report, Mapping):
        raise ValueError("graph_report must be a mapping")
    if graph_report.get("schema") != TWIN_GRAPH_SCHEMA:
        raise ValueError(f"graph_report schema must be {TWIN_GRAPH_SCHEMA}")
    if graph_report.get("authority") != AUTHORITY:
        raise ValueError(
            "graph_report authority must be observation_only_no_execution_grant"
        )
    if graph_report.get("grants_execution_authority") is not False:
        raise ValueError("graph_report cannot grant execution authority")
    if graph_report.get("acceptance_granted") is not False:
        raise ValueError("graph_report cannot claim acceptance")
    if graph_report.get("execution_allowed", False) is not False:
        raise ValueError("graph_report cannot allow execution")

    graph_id = _require_nonempty_str(graph_report.get("graph_id"), "graph_id")
    revision = _require_nonempty_str(graph_report.get("revision"), "revision")
    nodes = graph_report.get("nodes")
    if not isinstance(nodes, Mapping) or not 1 <= len(nodes) <= 256:
        raise ValueError("graph_report nodes must be a non-empty mapping (1..256)")
    for node_id, node in nodes.items():
        _require_nonempty_str(node_id, "node_id")
        if not isinstance(node, Mapping):
            raise ValueError(f"node {node_id!r} must be a mapping")
        if node.get("assessment") not in GRAPH_STATES:
            raise ValueError(f"node {node_id!r} has unknown assessment")
    return graph_id, revision, nodes


def project_twin_graph_predictions(
    graph_report: Mapping[str, Any],
    *,
    cutoff: str | int | float,
    engine: str = "twin-graph",
    revision: str | None = None,
    dataset_id: str | None = None,
    fail_label_map: Mapping[str, str] | None = None,
    pass_label: str = "UNKNOWN",
) -> dict[str, Any]:
    """Project a Twin Graph report into a scorable Twin Bench predictions mapping.

    Defaults to honest ``UNKNOWN`` labels for every node unless the caller
    explicitly supplies ``fail_label_map`` entries for ``FAIL`` nodes.
    """
    graph_id, source_revision, nodes = _check_graph_report(graph_report)
    checked_cutoff = _check_cutoff(cutoff)
    checked_engine = _require_nonempty_str(engine, "engine")
    resolved_revision = (
        source_revision
        if revision is None
        else _require_nonempty_str(revision, "revision")
    )
    resolved_dataset_id = (
        graph_id
        if dataset_id is None
        else _require_nonempty_str(dataset_id, "dataset_id")
    )

    if pass_label not in VALID_LABELS:
        raise ValueError(f"invalid pass_label: {pass_label!r}")
    if pass_label == "VERIFIED_SOURCE":
        raise ValueError(
            "twin-graph PASS cannot claim VERIFIED_SOURCE without independent acceptance"
        )

    validated_fail_map: dict[str, str] = {}
    if fail_label_map is not None:
        if not isinstance(fail_label_map, Mapping):
            raise ValueError("fail_label_map must be a mapping")
        for node_id, label in fail_label_map.items():
            if node_id not in nodes:
                raise ValueError(f"fail_label_map references unknown node {node_id!r}")
            if nodes[node_id]["assessment"] != "FAIL":
                raise ValueError(
                    f"fail_label_map entry {node_id!r} targets non-FAIL node"
                )
            if label not in FAILURE_LABELS:
                raise ValueError(f"invalid fail label {label!r} for node {node_id!r}")
            validated_fail_map[node_id] = label

    predictions = []
    for node_id in sorted(nodes.keys()):
        assessment = nodes[node_id]["assessment"]
        if assessment == "UNKNOWN":
            chosen = "UNKNOWN"
        elif assessment == "PASS":
            chosen = pass_label
        else:
            chosen = validated_fail_map.get(node_id, "UNKNOWN")
        predictions.append(
            {
                "id": node_id,
                "ranked_labels": [chosen],
                "latency_ms": None,
            }
        )

    return {
        "dataset_id": resolved_dataset_id,
        "cutoff": checked_cutoff,
        "engine": checked_engine,
        "revision": resolved_revision,
        "evidence_mode": "imported_unverified",
        "source_schema": TWIN_GRAPH_SCHEMA,
        "source_graph_id": graph_id,
        "source_revision": source_revision,
        "source_snapshot_id": graph_report.get("snapshot_id"),
        "authority": AUTHORITY,
        "grants_execution_authority": False,
        "formal_acceptance": False,
        "predictions": predictions,
    }
