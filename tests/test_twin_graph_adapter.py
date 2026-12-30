# SPDX-License-Identifier: Apache-2.0
"""Pure-stdlib regression tests for twin_bench.twin_graph_adapter."""

import copy
import unittest

from twin_bench.__main__ import score
from twin_bench.twin_graph_adapter import (
    AUTHORITY,
    TWIN_GRAPH_SCHEMA,
    project_twin_graph_predictions,
)
from twin_bench.uribench_binding import build_uribench_run_bundle, canonical_digest

SOURCE_REV = "2" * 40


def _sample_graph_report():
    return {
        "schema": TWIN_GRAPH_SCHEMA,
        "graph_id": "fictional-catalogue",
        "revision": "1",
        "snapshot_id": "fictional-001",
        "nodes": {
            "draft": {"label": "Draft", "assessment": "PASS", "dependencies": {}, "evidence": {"draft_exists": "PASS"}},
            "print": {"label": "Print", "assessment": "FAIL", "dependencies": {"draft": "PASS"}, "evidence": {"print_proof": "FAIL"}},
            "web": {"label": "Web", "assessment": "UNKNOWN", "dependencies": {"draft": "PASS"}, "evidence": {"web_proof": "UNKNOWN"}},
        },
        "counts": {"PASS": 1, "FAIL": 1, "UNKNOWN": 1},
        "authority": AUTHORITY,
        "grants_execution_authority": False,
        "acceptance_granted": False,
    }


def _sample_dataset(graph_id="fictional-catalogue", cutoff="2026-12-30"):
    return {
        "dataset_id": graph_id,
        "cutoff": cutoff,
        "kind": "imported_unverified",
        "cases": [
            {"id": "draft", "label": "VERIFIED_SOURCE"},
            {"id": "print", "label": "MISSING_EVIDENCE"},
            {"id": "web", "label": "UNKNOWN"},
        ],
    }


def _sample_context():
    return {
        "scope": "scope://subactor/twin-bench/offline-eval",
        "source_revision": SOURCE_REV,
        "gap": "urn:uritime:gap:twin-graph-adapter-v1",
        "gap_digest": "sha256:" + "a" * 64,
        "context_digest": "sha256:" + "b" * 64,
        "environment_digest": "sha256:" + "c" * 64,
        "harness_digest": "sha256:" + "d" * 64,
        "evidence": "urn:evidence:twin-bench:graph-adapter-1",
        "producer": "urn:actor:twin-bench:cli",
        "verified_by": "urn:actor:independent-verifier:pending",
    }


class TwinGraphAdapterTests(unittest.TestCase):
    def test_default_projection_emits_honest_unknown_and_chains_into_run_bundle(self):
        graph_report = _sample_graph_report()
        projected = project_twin_graph_predictions(graph_report, cutoff="2026-12-30")
        self.assertEqual(projected["evidence_mode"], "imported_unverified")
        self.assertEqual(projected["authority"], AUTHORITY)
        self.assertIs(projected["grants_execution_authority"], False)
        self.assertIs(projected["formal_acceptance"], False)
        self.assertEqual(projected["source_schema"], TWIN_GRAPH_SCHEMA)
        self.assertEqual(projected["source_graph_id"], "fictional-catalogue")
        self.assertEqual(projected["source_snapshot_id"], "fictional-001")
        for row in projected["predictions"]:
            self.assertEqual(row["ranked_labels"], ["UNKNOWN"])
            self.assertIsNone(row["latency_ms"])

        scored = score(_sample_dataset(), projected)
        self.assertEqual(scored["unknown_count"], 3)
        self.assertEqual(scored["unsubstantiated_source_claims"], 0)
        self.assertEqual(scored["latency_samples"], 0)
        self.assertIsNone(scored["p50_ms"])

        scored["dataset_sha256"] = "1" * 64
        bundle = build_uribench_run_bundle(
            scored,
            _sample_context(),
            ticket_id="ticket-009",
            paradigm="twin-graph-projection",
            verdict="unknown",
        )
        self.assertEqual(bundle["binding"]["record_digest"], canonical_digest(bundle["record"]))
        self.assertEqual(bundle["record"]["git_head"], SOURCE_REV)
        self.assertIsNone(bundle["record"]["quality_score"])

    def test_explicit_fail_label_map_maps_only_fail_nodes(self):
        projected = project_twin_graph_predictions(
            _sample_graph_report(),
            cutoff="2026-12-30",
            fail_label_map={"print": "MISSING_EVIDENCE"},
        )
        by_id = {row["id"]: row["ranked_labels"] for row in projected["predictions"]}
        self.assertEqual(by_id, {"draft": ["UNKNOWN"], "print": ["MISSING_EVIDENCE"], "web": ["UNKNOWN"]})

        scored = score(_sample_dataset(), projected)
        self.assertEqual(scored["correct_top1"], 2)
        self.assertEqual(scored["unknown_count"], 2)
        self.assertEqual(scored["unsubstantiated_source_claims"], 0)

    def test_rejects_verified_source_claims_and_bad_fail_label_map(self):
        report = _sample_graph_report()
        with self.assertRaisesRegex(ValueError, "VERIFIED_SOURCE"):
            project_twin_graph_predictions(report, cutoff="2026-12-30", pass_label="VERIFIED_SOURCE")

        with self.assertRaisesRegex(ValueError, "invalid pass_label"):
            project_twin_graph_predictions(report, cutoff="2026-12-30", pass_label="PASS")

        with self.assertRaisesRegex(ValueError, "unknown node"):
            project_twin_graph_predictions(
                report, cutoff="2026-12-30", fail_label_map={"missing": "MISSING_EVIDENCE"}
            )

        with self.assertRaisesRegex(ValueError, "non-FAIL"):
            project_twin_graph_predictions(
                report, cutoff="2026-12-30", fail_label_map={"draft": "MISSING_EVIDENCE"}
            )

        with self.assertRaisesRegex(ValueError, "invalid fail label"):
            project_twin_graph_predictions(
                report, cutoff="2026-12-30", fail_label_map={"print": "VERIFIED_SOURCE"}
            )

    def test_rejects_tampered_graph_report_and_invalid_cutoff(self):
        base = _sample_graph_report()
        for patch in (
            {"schema": "other/v1"},
            {"authority": "admin"},
            {"grants_execution_authority": True},
            {"acceptance_granted": True},
            {"execution_allowed": True},
            {"nodes": {}},
        ):
            with self.subTest(patch=patch):
                bad = copy.deepcopy(base)
                bad.update(patch)
                with self.assertRaises(ValueError):
                    project_twin_graph_predictions(bad, cutoff="2026-12-30")

        bad_assessment = copy.deepcopy(base)
        bad_assessment["nodes"]["print"]["assessment"] = "MAYBE"
        with self.assertRaises(ValueError):
            project_twin_graph_predictions(bad_assessment, cutoff="2026-12-30")

        for bad_cutoff in ("", "   ", None, True, float("nan"), float("inf")):
            with self.subTest(cutoff=bad_cutoff):
                with self.assertRaises(ValueError):
                    project_twin_graph_predictions(base, cutoff=bad_cutoff)


if __name__ == "__main__":
    unittest.main()
