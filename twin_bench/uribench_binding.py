# SPDX-License-Identifier: Apache-2.0
"""Fail-closed adapter emitting wellmanifest.uribench/benchmark-binding/v1.

Builds a strictly closed, observation-only UriBench binding document from a
single finalized Twin Bench report and an explicit context mapping. Never
claims execution, acceptance, or model provenance that the report lacks.
"""

from __future__ import annotations

import hashlib
import json
import math
import re
from collections.abc import Mapping
from typing import Any

BINDING_SCHEMA = "wellmanifest.uribench/benchmark-binding/v1"
REPORT_SCHEMA = "twin-bench.offline-advisory/v1"
AUTHORITY = "observation_only_no_execution_grant"

_DIGEST = re.compile(r"sha256:[0-9a-f]{64}")
_HEX64 = re.compile(r"[0-9a-f]{64}")
_URI = re.compile(r"[A-Za-z][A-Za-z0-9+.-]*:[!#-;=?-\[\]_a-z~]+")
_NAME = re.compile(r"[A-Za-z0-9][A-Za-z0-9._:/@+-]{0,199}")
_SCOPE = re.compile(r"scope://[a-z0-9.-]+(?:/[a-z0-9-]+){2,4}")
_SOURCE_REV = re.compile(r"[0-9a-f]{40}")
_GAP = re.compile(r"urn:uritime:gap:[a-z0-9](?:[a-z0-9-]{0,62}[a-z0-9])?")

_REQUIRED_CONTEXT_FIELDS = (
    "scope",
    "source_revision",
    "gap",
    "gap_digest",
    "context_digest",
    "environment_digest",
    "harness_digest",
    "evidence",
    "producer",
    "verified_by",
)
_OPTIONAL_CONTEXT_FIELDS = (
    "record_digest",
    "model_requested",
    "model_answered",
    "model_installed_digest",
    "cold_load_ms",
    "warm_ms",
)
_ALLOWED_CONTEXT_FIELDS = frozenset(_REQUIRED_CONTEXT_FIELDS) | frozenset(
    _OPTIONAL_CONTEXT_FIELDS
)
_EVIDENCE_MODES = frozenset({"synthetic", "imported_unverified"})


def canonical_digest(value: Any) -> str:
    """Return the canonical sha256 digest of a JSON-serializable value."""
    try:
        text = json.dumps(
            value,
            ensure_ascii=False,
            sort_keys=True,
            separators=(",", ":"),
            allow_nan=False,
        )
    except (TypeError, ValueError) as exc:
        raise ValueError(f"value is not canonical JSON: {exc}") from None
    return "sha256:" + hashlib.sha256(text.encode("utf-8")).hexdigest()


def _match(pattern: re.Pattern[str], value: Any, label: str) -> str:
    if not isinstance(value, str) or not pattern.fullmatch(value):
        raise ValueError(f"invalid {label}")
    return value


def _check_optional_ms(value: Any, label: str) -> int | float | None:
    if value is None:
        return None
    if (
        isinstance(value, bool)
        or not isinstance(value, (int, float))
        or not math.isfinite(value)
        or value < 0
    ):
        raise ValueError(f"invalid {label}")
    return value


def _check_report(report: Any) -> tuple[str, str, str, str]:
    if not isinstance(report, Mapping):
        raise ValueError("report must be a mapping")
    if report.get("schema") != REPORT_SCHEMA:
        raise ValueError(f"report schema must be {REPORT_SCHEMA}")
    if report.get("authority") != AUTHORITY:
        raise ValueError("report authority must be observation_only_no_execution_grant")
    if report.get("grants_execution_authority") is not False:
        raise ValueError("report cannot grant execution authority")
    if report.get("formal_acceptance") is not False:
        raise ValueError("report cannot claim formal acceptance")
    if report.get("execution_allowed", False) is not False:
        raise ValueError("report cannot allow execution")
    evidence_mode = report.get("evidence_mode")
    if evidence_mode not in _EVIDENCE_MODES:
        raise ValueError("unsupported report evidence_mode")
    dataset_sha256 = _match(_HEX64, report.get("dataset_sha256"), "dataset_sha256")
    engine = report.get("engine")
    revision = report.get("revision")
    if not isinstance(engine, str) or not engine.strip():
        raise ValueError("report engine is required")
    if not isinstance(revision, str) or not revision.strip():
        raise ValueError("report revision is required")
    return evidence_mode, dataset_sha256, engine, revision


def build_uribench_binding(
    report: Mapping[str, Any], context: Mapping[str, Any]
) -> dict[str, Any]:
    """Build a closed UriBench benchmark-binding/v1 document fail-closed."""
    evidence_mode, dataset_sha256, engine, revision = _check_report(report)
    if not isinstance(context, Mapping):
        raise ValueError("binding context must be a mapping")

    extra = sorted(set(context.keys()) - _ALLOWED_CONTEXT_FIELDS)
    if extra:
        raise ValueError(f"unexpected context field(s): {', '.join(extra)}")

    missing = [key for key in _REQUIRED_CONTEXT_FIELDS if key not in context]
    if missing:
        raise ValueError(f"missing required context field(s): {', '.join(missing)}")

    scope = _match(_SCOPE, context["scope"], "scope")
    source_revision = _match(_SOURCE_REV, context["source_revision"], "source_revision")
    gap = _match(_GAP, context["gap"], "gap")
    gap_digest = _match(_DIGEST, context["gap_digest"], "gap_digest")
    context_digest = _match(_DIGEST, context["context_digest"], "context_digest")
    environment_digest = _match(
        _DIGEST, context["environment_digest"], "environment_digest"
    )
    harness_digest = _match(_DIGEST, context["harness_digest"], "harness_digest")
    evidence = _match(_URI, context["evidence"], "evidence")
    producer = _match(_URI, context["producer"], "producer")
    verified_by = _match(_URI, context["verified_by"], "verified_by")

    case_digest = _match(_DIGEST, f"sha256:{dataset_sha256}", "case_digest")
    record_digest = (
        _match(_DIGEST, context["record_digest"], "record_digest")
        if "record_digest" in context
        else canonical_digest(report)
    )

    requested_default = f"{engine}@{revision}"
    requested = _match(
        _NAME,
        context["model_requested"] if "model_requested" in context else requested_default,
        "model_requested",
    )

    answered_raw = context.get("model_answered", None)
    answered = (
        None if answered_raw is None else _match(_NAME, answered_raw, "model_answered")
    )

    installed_raw = context.get("model_installed_digest", None)
    if installed_raw is not None:
        if evidence_mode == "synthetic":
            raise ValueError("synthetic report cannot claim model_installed_digest")
        installed_digest: str | None = _match(
            _DIGEST, installed_raw, "model_installed_digest"
        )
    else:
        installed_digest = None

    cold_load = _check_optional_ms(context.get("cold_load_ms", None), "cold_load_ms")
    warm_raw = context["warm_ms"] if "warm_ms" in context else report.get("p50_ms")
    warm = _check_optional_ms(warm_raw, "warm_ms")

    return {
        "schema": BINDING_SCHEMA,
        "authority": AUTHORITY,
        "record_digest": record_digest,
        "conditions": {
            "scope": scope,
            "source_revision": source_revision,
            "gap": gap,
            "gap_digest": gap_digest,
            "case_digest": case_digest,
            "context_digest": context_digest,
            "environment_digest": environment_digest,
            "harness_digest": harness_digest,
        },
        "model": {
            "requested": requested,
            "answered": answered,
            "installed_digest": installed_digest,
        },
        "timing_ms": {
            "cold_load": cold_load,
            "warm": warm,
        },
        "evidence": evidence,
        "producer": producer,
        "verified_by": verified_by,
    }
