# SPDX-License-Identifier: Apache-2.0
from __future__ import annotations

import unittest

from twin_bench.host_window_compare import (
    AUTHORITY,
    BOTTLENECK_SCHEMA,
    SCHEMA,
    compare_cohorts,
    percentile,
    summarize_cohort,
    summarize_window,
)


def _make_window(
    *,
    swap_out_mib_s: float = 0.0,
    swap_in_mib_s: float = 0.0,
    cpu_psi: float = 40.0,
    io_psi: float = 5.0,
    mem_psi: float = 0.5,
    mem_avail_kib: int = 38_000_000,
    mem_total_kib: int = 64_000_000,
    root_used_pct: float = 94.5,
    oom_rate: float = 0.0,
    llm_cpu_s: float = 12.0,
) -> dict:
    samples = [
        {
            "mem_kib": {"MemTotal": mem_total_kib, "MemAvailable": mem_avail_kib},
            "filesystem": {"root": {"used_pct": root_used_pct}},
        }
        for _ in range(5)
    ]
    intervals = [
        {
            "seconds": 12.5,
            "pswpout_mib_sec": swap_out_mib_s,
            "pswpin_mib_sec": swap_in_mib_s,
            "psi_cpu_some_pct": cpu_psi,
            "psi_io_some_pct": io_psi,
            "psi_memory_some_pct": mem_psi,
            "oom_kill_per_sec": oom_rate,
            "observed_process_group_cpu_seconds": {"llm": llm_cpu_s},
        }
        for _ in range(4)
    ]
    return {
        "schema": BOTTLENECK_SCHEMA,
        "samples": samples,
        "intervals": intervals,
    }


class HostWindowCompareTests(unittest.TestCase):
    def test_summarize_window_and_cohort_percentiles(self) -> None:
        w1 = _make_window(swap_out_mib_s=0.0, cpu_psi=45.0, io_psi=10.0)
        w2 = _make_window(swap_out_mib_s=0.2, cpu_psi=54.0, io_psi=4.0)
        w3 = _make_window(swap_out_mib_s=1.0, cpu_psi=50.0, io_psi=6.0)
        s2 = summarize_window(w2)
        self.assertEqual(s2["duration_s"], 50.0)
        self.assertEqual(s2["swap_out_total_mib"], 10.0)
        self.assertEqual(s2["process_group_cpu_s"]["llm"], 48.0)

        cohort = summarize_cohort(
            [w1, w2, w3],
            workload_signature="normal-dev-v1",
            queue_latencies_ms=[100, 200, 500, 1000],
            accepted_outcomes=3,
            error_count=0,
        )
        self.assertEqual(cohort["window_count"], 3)
        self.assertEqual(cohort["metrics"]["swap_out_total_mib"]["p50"], 10.0)
        self.assertEqual(cohort["metrics"]["swap_out_total_mib"]["p95"], 50.0)
        self.assertEqual(cohort["metrics"]["cpu_psi_some_weighted_pct"]["p50"], 50.0)
        self.assertEqual(cohort["metrics"]["queue_latency_ms"]["p50"], 200.0)
        self.assertEqual(cohort["metrics"]["queue_latency_ms"]["p95"], 1000.0)

    def test_insufficient_windows_returns_unknown(self) -> None:
        before = [_make_window(swap_out_mib_s=1.0)]
        after = [_make_window(swap_out_mib_s=0.0) for _ in range(3)]
        res = compare_cohorts(
            before,
            after,
            before_workload="dev-v1",
            after_workload="dev-v1",
            changed_parameters=["zram"],
        )
        self.assertEqual(res["schema"], SCHEMA)
        self.assertEqual(res["comparison_status"], "UNKNOWN")
        self.assertIn("INSUFFICIENT_WINDOWS_BEFORE", res["diagnostics"])
        self.assertFalse(res["single_cause_attributable"])
        self.assertFalse(res["formal_acceptance"])
        self.assertFalse(res["execution_authority"])
        self.assertEqual(res["authority"], AUTHORITY)

    def test_unmatched_workload_returns_unknown(self) -> None:
        before = [_make_window() for _ in range(3)]
        after = [_make_window() for _ in range(3)]
        res = compare_cohorts(
            before,
            after,
            before_workload="heavy-ci",
            after_workload="idle-dev",
            changed_parameters=["zram"],
        )
        self.assertEqual(res["comparison_status"], "UNKNOWN")
        self.assertIn("WORKLOAD_NOT_MATCHED", res["diagnostics"])
        self.assertFalse(res["single_cause_attributable"])

    def test_multi_parameter_change_is_confounded(self) -> None:
        before = [_make_window(swap_out_mib_s=2.0) for _ in range(3)]
        after = [_make_window(swap_out_mib_s=0.0) for _ in range(3)]
        res = compare_cohorts(
            before,
            after,
            before_workload="dev-v1",
            after_workload="dev-v1",
            changed_parameters=["zram", "ollama_limits", "cgroup_high"],
        )
        self.assertEqual(res["comparison_status"], "OBSERVED_CONFOUNDED")
        self.assertIn("MULTI_PARAMETER_CONFOUNDED", res["diagnostics"])
        self.assertFalse(res["single_cause_attributable"])

    def test_matched_three_vs_three_single_parameter(self) -> None:
        before = [_make_window(swap_out_mib_s=1.0, cpu_psi=60.0) for _ in range(3)]
        after = [_make_window(swap_out_mib_s=0.0, cpu_psi=45.0) for _ in range(3)]
        res = compare_cohorts(
            before,
            after,
            before_workload="dev-v1",
            after_workload="dev-v1",
            changed_parameters=["offload_local_llm"],
            before_queue_ms=[500, 600, 900],
            after_queue_ms=[200, 300, 400],
            before_accepted=3,
            after_accepted=3,
            before_errors=2,
            after_errors=0,
        )
        self.assertEqual(res["comparison_status"], "OBSERVED_MATCHED")
        self.assertTrue(res["single_cause_attributable"])
        self.assertEqual(res["deltas"]["swap_out_total_mib_p50_delta"], -50.0)
        self.assertEqual(res["deltas"]["cpu_psi_some_weighted_pct_p50_delta"], -15.0)
        self.assertEqual(res["deltas"]["queue_latency_ms_p95_delta"], -500.0)
        self.assertEqual(res["deltas"]["error_count_delta"], -2.0)
        self.assertFalse(res["formal_acceptance"])
        self.assertFalse(res["execution_authority"])

    def test_invalid_inputs_rejected(self) -> None:
        with self.assertRaises(ValueError):
            summarize_window({"schema": "wrong", "samples": [], "intervals": []})
        with self.assertRaises(ValueError):
            percentile([True, 1.0], 50)
        with self.assertRaises(ValueError):
            percentile([float("nan")], 50)
        with self.assertRaises(ValueError):
            percentile([-1.0], 50)
        bad = _make_window()
        bad["intervals"][0]["pswpout_mib_sec"] = True
        with self.assertRaises(ValueError):
            summarize_window(bad)


if __name__ == "__main__":
    unittest.main()
