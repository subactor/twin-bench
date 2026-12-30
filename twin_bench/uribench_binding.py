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
EXECUTION_RECORD_SCHEMA = "uribench.execution-record/v1"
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


def _require_nonempty_str(value: Any, label: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{label} must be a non-empty string")
    return value


def _check_optional_nonempty_str(value: Any, label: str) -> str | None:
    if value is None:
        return None
    return _require_nonempty_str(value, label)


def _check_optional_number(
    value: Any, label: str, *, allow_negative: bool = True
) -> int | float | None:
    if value is None:
        return None
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
        raise ValueError(f"invalid {label}")
    if not allow_negative and value < 0:
        raise ValueError(f"invalid {label}")
    return value


def _check_optional_int(value: Any, label: str) -> int | None:
    if value is None:
        return None
    if isinstance(value, bool) or not isinstance(value, int):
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


def build_uribench_execution_record(
    report: Mapping[str, Any],
    *,
    source_revision: str,
    ticket_id: str,
    paradigm: str,
    verdict: str,
    model: str | None = None,
    quality_score: int | float | None = None,
    cost_usd: int | float | None = None,
    duration_s: int | float | None = None,
    ruff_delta: int | None = None,
    repository: str | None = None,
    run_id: str | None = None,
    anomaly_class: str | None = None,
    executor: str | None = None,
    complexity_smuggled: bool | None = None,
    recorded_at: str | None = None,
) -> dict[str, Any]:
    """Build an observation-only uribench.execution-record/v1 document fail-closed.

    Unset numeric metrics stay ``None`` (never fabricated). Optional string and
    boolean fields are omitted when ``None`` to conform to the UriBench JSON
    Schema. Synthetic reports are forbidden from claiming ``verdict="fixed"``.
    """
    evidence_mode, _dataset_sha256, _engine, _revision = _check_report(report)
    git_head = _match(_SOURCE_REV, source_revision, "source_revision")
    checked_ticket_id = _require_nonempty_str(ticket_id, "ticket_id")
    checked_paradigm = _require_nonempty_str(paradigm, "paradigm")
    checked_verdict = _require_nonempty_str(verdict, "verdict")
    if evidence_mode == "synthetic" and checked_verdict == "fixed":
        raise ValueError("synthetic report cannot claim verdict 'fixed'")

    if complexity_smuggled is not None and not isinstance(complexity_smuggled, bool):
        raise ValueError("invalid complexity_smuggled")

    record: dict[str, Any] = {
        "schema": EXECUTION_RECORD_SCHEMA,
        "authority": AUTHORITY,
        "ticket_id": checked_ticket_id,
        "paradigm": checked_paradigm,
        "verdict": checked_verdict,
        "git_head": git_head,
        "quality_score": _check_optional_number(quality_score, "quality_score"),
        "cost_usd": _check_optional_number(
            cost_usd, "cost_usd", allow_negative=False
        ),
        "duration_s": _check_optional_number(
            duration_s, "duration_s", allow_negative=False
        ),
        "ruff_delta": _check_optional_int(ruff_delta, "ruff_delta"),
    }

    checked_model = _check_optional_nonempty_str(model, "model")
    if checked_model is not None:
        record["model"] = checked_model

    for key, raw in (
        ("repository", repository),
        ("run_id", run_id),
        ("anomaly_class", anomaly_class),
        ("executor", executor),
        ("recorded_at", recorded_at),
    ):
        checked = _check_optional_nonempty_str(raw, key)
        if checked is not None:
            record[key] = checked

    if complexity_smuggled is not None:
        record["complexity_smuggled"] = complexity_smuggled

    return record


def build_uribench_run_bundle(
    report: Mapping[str, Any],
    context: Mapping[str, Any],
    *,
    ticket_id: str,
    paradigm: str,
    verdict: str,
    model: str | None = None,
    quality_score: int | float | None = None,
    cost_usd: int | float | None = None,
    duration_s: int | float | None = None,
    ruff_delta: int | None = None,
    repository: str | None = None,
    run_id: str | None = None,
    anomaly_class: str | None = None,
    executor: str | None = None,
    complexity_smuggled: bool | None = None,
    recorded_at: str | None = None,
) -> dict[str, Any]:
    """Build a paired execution-record and benchmark-binding bundle fail-closed."""
    if not isinstance(context, Mapping):
        raise ValueError("binding context must be a mapping")
    if "source_revision" not in context:
        raise ValueError("missing required context field(s): source_revision")

    record = build_uribench_execution_record(
        report,
        source_revision=context["source_revision"],
        ticket_id=ticket_id,
        paradigm=paradigm,
        verdict=verdict,
        model=model,
        quality_score=quality_score,
        cost_usd=cost_usd,
        duration_s=duration_s,
        ruff_delta=ruff_delta,
        repository=repository,
        run_id=run_id,
        anomaly_class=anomaly_class,
        executor=executor,
        complexity_smuggled=complexity_smuggled,
        recorded_at=recorded_at,
    )
    record_digest = canonical_digest(record)
    if "record_digest" in context and context["record_digest"] != record_digest:
        raise ValueError(
            "context record_digest does not match execution record digest"
        )

    binding_context = dict(context)
    binding_context["record_digest"] = record_digest
    binding = build_uribench_binding(report, binding_context)
    return {
        "record": record,
        "binding": binding,
    }
