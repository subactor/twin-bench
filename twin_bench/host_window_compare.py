# SPDX-License-Identifier: Apache-2.0
"""Offline matched 3-window host comparison and multi-change causality guard.

Evaluates cohorts of ``atlas.local-bottleneck-observation/v1`` windows (HST-15)
deterministically with zero network access, zero host mutation, and zero
execution or formal acceptance authority.
"""

from __future__ import annotations

import math
from collections.abc import Mapping, Sequence
from typing import Any


SCHEMA = "twin-bench.host-window-comparison/v1"
BOTTLENECK_SCHEMA = "atlas.local-bottleneck-observation/v1"
AUTHORITY = "observation_only_no_execution_grant"
MIN_MATCHED_WINDOWS = 3


def _require_nonneg_finite(value: Any, label: str) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError(f"{label} must be a non-negative finite number")
    num = float(value)
    if not math.isfinite(num) or num < 0.0:
        raise ValueError(f"{label} must be a non-negative finite number")
    return num


def _require_nonneg_int(value: Any, label: str) -> int:
    if isinstance(value, bool) or not isinstance(value, int) or value < 0:
        raise ValueError(f"{label} must be a non-negative integer")
    return value


def percentile(values: Sequence[float], pct: float) -> float | None:
    """Deterministic nearest-rank percentile validating finite non-bool numbers."""
    if isinstance(pct, bool) or not isinstance(pct, (int, float)) or not math.isfinite(pct) or not 0.0 < float(pct) <= 100.0:
        raise ValueError("percentile must be in (0, 100]")
    if not values:
        return None
    cleaned = sorted(_require_nonneg_finite(v, "value") for v in values)
    rank = max(1, math.ceil((float(pct) / 100.0) * len(cleaned)))
    return round(cleaned[rank - 1], 4)


def _distribution(values: Sequence[float]) -> dict[str, Any]:
    return {
        "n": len(values),
        "p50": percentile(values, 50),
        "p95": percentile(values, 95),
    }


def summarize_window(report: Mapping[str, Any]) -> dict[str, Any]:
    """Validate and summarize a single atlas.local-bottleneck-observation/v1 window."""
    if not isinstance(report, Mapping):
        raise ValueError("window report must be a mapping")
    if report.get("schema") != BOTTLENECK_SCHEMA:
        raise ValueError(f"unsupported window schema: {report.get('schema')!r}")

    samples = report.get("samples")
    intervals = report.get("intervals")
    if not isinstance(samples, Sequence) or isinstance(samples, (str, bytes)) or len(samples) < 5:
        raise ValueError("window must contain at least 5 samples")
    if not isinstance(intervals, Sequence) or isinstance(intervals, (str, bytes)) or len(intervals) < 4:
        raise ValueError("window must contain at least 4 intervals")

    avail_pcts: list[float] = []
    root_used_pct: float | None = None
    for idx, sample in enumerate(samples):
        if not isinstance(sample, Mapping):
            raise ValueError(f"samples[{idx}] must be a mapping")
        mem = sample.get("mem_kib")
        if not isinstance(mem, Mapping):
            raise ValueError(f"samples[{idx}].mem_kib must be a mapping")
        total = _require_nonneg_finite(mem.get("MemTotal"), f"samples[{idx}].mem_kib.MemTotal")
        avail = _require_nonneg_finite(mem.get("MemAvailable"), f"samples[{idx}].mem_kib.MemAvailable")
        if total <= 0.0 or avail > total:
            raise ValueError(f"samples[{idx}].mem_kib has invalid MemTotal/MemAvailable")
        avail_pcts.append(100.0 * avail / total)
        fs = sample.get("filesystem")
        if isinstance(fs, Mapping) and isinstance(fs.get("root"), Mapping):
            used = fs["root"].get("used_pct")
            if used is not None:
                root_used_pct = _require_nonneg_finite(used, f"samples[{idx}].filesystem.root.used_pct")

    total_sec = 0.0
    swap_out_peak = 0.0
    swap_out_total = 0.0
    swap_in_peak = 0.0
    swap_in_total = 0.0
    cpu_psi_weighted = 0.0
    io_psi_weighted = 0.0
    mem_psi_weighted = 0.0
    oom_delta = 0.0
    group_cpu: dict[str, float] = {}

    for idx, iv in enumerate(intervals):
        if not isinstance(iv, Mapping):
            raise ValueError(f"intervals[{idx}] must be a mapping")
        sec = _require_nonneg_finite(iv.get("seconds"), f"intervals[{idx}].seconds")
        if sec <= 0.0:
            raise ValueError(f"intervals[{idx}].seconds must be positive")
        sw_out = _require_nonneg_finite(iv.get("pswpout_mib_sec", 0.0), f"intervals[{idx}].pswpout_mib_sec")
        sw_in = _require_nonneg_finite(iv.get("pswpin_mib_sec", 0.0), f"intervals[{idx}].pswpin_mib_sec")
        cpu_psi = _require_nonneg_finite(iv.get("psi_cpu_some_pct", 0.0), f"intervals[{idx}].psi_cpu_some_pct")
        io_psi = _require_nonneg_finite(iv.get("psi_io_some_pct", 0.0), f"intervals[{idx}].psi_io_some_pct")
        mem_psi = _require_nonneg_finite(iv.get("psi_memory_some_pct", 0.0), f"intervals[{idx}].psi_memory_some_pct")
        oom_rate = _require_nonneg_finite(iv.get("oom_kill_per_sec", 0.0), f"intervals[{idx}].oom_kill_per_sec")

        total_sec += sec
        swap_out_peak = max(swap_out_peak, sw_out)
        swap_out_total += sw_out * sec
        swap_in_peak = max(swap_in_peak, sw_in)
        swap_in_total += sw_in * sec
        cpu_psi_weighted += cpu_psi * sec
        io_psi_weighted += io_psi * sec
        mem_psi_weighted += mem_psi * sec
        oom_delta += oom_rate * sec

        pg = iv.get("observed_process_group_cpu_seconds")
        if isinstance(pg, Mapping):
            for group, cpu_s in pg.items():
                val = _require_nonneg_finite(cpu_s, f"intervals[{idx}].observed_process_group_cpu_seconds.{group}")
                group_cpu[str(group)] = round(group_cpu.get(str(group), 0.0) + val, 4)

    return {
        "duration_s": round(total_sec, 4),
        "swap_out_peak_mib_s": round(swap_out_peak, 4),
        "swap_out_total_mib": round(swap_out_total, 4),
        "swap_in_peak_mib_s": round(swap_in_peak, 4),
        "swap_in_total_mib": round(swap_in_total, 4),
        "cpu_psi_some_weighted_pct": round(cpu_psi_weighted / total_sec, 4),
        "io_psi_some_weighted_pct": round(io_psi_weighted / total_sec, 4),
        "mem_psi_some_weighted_pct": round(mem_psi_weighted / total_sec, 4),
        "available_ram_pct_min": round(min(avail_pcts), 4),
        "root_used_pct": round(root_used_pct, 4) if root_used_pct is not None else None,
        "oom_delta": round(oom_delta),
        "process_group_cpu_s": group_cpu,
    }


def summarize_cohort(
    windows: Sequence[Mapping[str, Any]],
    *,
    workload_signature: str | None = None,
    queue_latencies_ms: Sequence[float] = (),
    accepted_outcomes: int | None = None,
    error_count: int | None = None,
) -> dict[str, Any]:
    """Aggregate window summaries into deterministic P50/P95 cohort distributions."""
    if workload_signature is not None and (not isinstance(workload_signature, str) or not workload_signature.strip()):
        raise ValueError("workload_signature must be a non-empty string or None")
    if accepted_outcomes is not None:
        accepted_outcomes = _require_nonneg_int(accepted_outcomes, "accepted_outcomes")
    if error_count is not None:
        error_count = _require_nonneg_int(error_count, "error_count")

    summaries = [summarize_window(w) for w in windows]
    root_vals = [s["root_used_pct"] for s in summaries if s["root_used_pct"] is not None]
    queue_vals = [_require_nonneg_finite(v, "queue_latency_ms") for v in queue_latencies_ms]

    return {
        "window_count": len(summaries),
        "workload_signature": workload_signature.strip() if isinstance(workload_signature, str) else None,
        "metrics": {
            "swap_out_peak_mib_s": _distribution([s["swap_out_peak_mib_s"] for s in summaries]),
            "swap_out_total_mib": _distribution([s["swap_out_total_mib"] for s in summaries]),
            "swap_in_peak_mib_s": _distribution([s["swap_in_peak_mib_s"] for s in summaries]),
            "cpu_psi_some_weighted_pct": _distribution([s["cpu_psi_some_weighted_pct"] for s in summaries]),
            "io_psi_some_weighted_pct": _distribution([s["io_psi_some_weighted_pct"] for s in summaries]),
            "mem_psi_some_weighted_pct": _distribution([s["mem_psi_some_weighted_pct"] for s in summaries]),
            "available_ram_pct_min": _distribution([s["available_ram_pct_min"] for s in summaries]),
            "root_used_pct": _distribution(root_vals),
            "oom_delta_total": sum(s["oom_delta"] for s in summaries),
            "queue_latency_ms": _distribution(queue_vals),
        },
        "accepted_outcomes": accepted_outcomes,
        "error_count": error_count,
        "windows": summaries,
    }


def _delta(after_val: float | None, before_val: float | None) -> float | None:
    if after_val is None or before_val is None:
        return None
    return round(after_val - before_val, 4)


def compare_cohorts(
    before_windows: Sequence[Mapping[str, Any]],
    after_windows: Sequence[Mapping[str, Any]],
    *,
    before_workload: str | None = None,
    after_workload: str | None = None,
    changed_parameters: Sequence[str] = (),
    before_queue_ms: Sequence[float] = (),
    after_queue_ms: Sequence[float] = (),
    before_accepted: int | None = None,
    after_accepted: int | None = None,
    before_errors: int | None = None,
    after_errors: int | None = None,
) -> dict[str, Any]:
    """Compare before/after cohorts while guarding against multi-change confounding."""
    before = summarize_cohort(
        before_windows,
        workload_signature=before_workload,
        queue_latencies_ms=before_queue_ms,
        accepted_outcomes=before_accepted,
        error_count=before_errors,
    )
    after = summarize_cohort(
        after_windows,
        workload_signature=after_workload,
        queue_latencies_ms=after_queue_ms,
        accepted_outcomes=after_accepted,
        error_count=after_errors,
    )

    deduped_params: list[str] = []
    seen: set[str] = set()
    for p in changed_parameters:
        if not isinstance(p, str) or not p.strip():
            raise ValueError("changed_parameters entries must be non-empty strings")
        key = p.strip()
        if key not in seen:
            seen.add(key)
            deduped_params.append(key)

    diagnostics: list[str] = []
    if before["window_count"] < MIN_MATCHED_WINDOWS:
        diagnostics.append("INSUFFICIENT_WINDOWS_BEFORE")
    if after["window_count"] < MIN_MATCHED_WINDOWS:
        diagnostics.append("INSUFFICIENT_WINDOWS_AFTER")

    matched_windows_met = (
        before["window_count"] >= MIN_MATCHED_WINDOWS
        and after["window_count"] >= MIN_MATCHED_WINDOWS
    )
    workload_matched = (
        before["workload_signature"] is not None
        and after["workload_signature"] is not None
        and before["workload_signature"] == after["workload_signature"]
    )
    if not workload_matched:
        diagnostics.append("WORKLOAD_NOT_MATCHED")

    if len(deduped_params) > 1:
        diagnostics.append("MULTI_PARAMETER_CONFOUNDED")
    elif len(deduped_params) == 0:
        diagnostics.append("CHANGED_PARAMETERS_UNSPECIFIED")

    if not matched_windows_met or not workload_matched:
        status = "UNKNOWN"
        single_cause = False
        causality_note = "insufficient_matched_evidence"
    elif len(deduped_params) != 1:
        status = "OBSERVED_CONFOUNDED"
        single_cause = False
        causality_note = "multiple_or_unspecified_changes_prevent_single_cause_attribution"
    else:
        status = "OBSERVED_MATCHED"
        single_cause = True
        causality_note = "isolated_parameter_observed_not_formal_proof"

    bm = before["metrics"]
    am = after["metrics"]
    deltas = {
        "swap_out_total_mib_p50_delta": _delta(am["swap_out_total_mib"]["p50"], bm["swap_out_total_mib"]["p50"]),
        "swap_out_peak_mib_s_p50_delta": _delta(am["swap_out_peak_mib_s"]["p50"], bm["swap_out_peak_mib_s"]["p50"]),
        "cpu_psi_some_weighted_pct_p50_delta": _delta(
            am["cpu_psi_some_weighted_pct"]["p50"], bm["cpu_psi_some_weighted_pct"]["p50"]
        ),
        "io_psi_some_weighted_pct_p50_delta": _delta(
            am["io_psi_some_weighted_pct"]["p50"], bm["io_psi_some_weighted_pct"]["p50"]
        ),
        "mem_psi_some_weighted_pct_p50_delta": _delta(
            am["mem_psi_some_weighted_pct"]["p50"], bm["mem_psi_some_weighted_pct"]["p50"]
        ),
        "available_ram_pct_min_p50_delta": _delta(
            am["available_ram_pct_min"]["p50"], bm["available_ram_pct_min"]["p50"]
        ),
        "root_used_pct_p50_delta": _delta(am["root_used_pct"]["p50"], bm["root_used_pct"]["p50"]),
        "queue_latency_ms_p95_delta": _delta(am["queue_latency_ms"]["p95"], bm["queue_latency_ms"]["p95"]),
        "error_count_delta": _delta(
            float(after["error_count"]) if after["error_count"] is not None else None,
            float(before["error_count"]) if before["error_count"] is not None else None,
        ),
    }

    return {
        "schema": SCHEMA,
        "comparison_status": status,
        "matched_windows_met": matched_windows_met,
        "workload_matched": workload_matched,
        "changed_parameters": deduped_params,
        "single_cause_attributable": single_cause,
        "causality_note": causality_note,
        "diagnostics": diagnostics,
        "before": before,
        "after": after,
        "deltas": deltas,
        "formal_acceptance": False,
        "execution_authority": False,
        "authority": AUTHORITY,
    }
