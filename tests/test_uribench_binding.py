# SPDX-License-Identifier: Apache-2.0
"""Regression tests for the fail-closed UriBench benchmark-binding/v1 adapter."""

import copy
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from twin_bench.__main__ import read, score
from twin_bench.uribench_binding import (
    AUTHORITY,
    BINDING_SCHEMA,
    EXECUTION_RECORD_SCHEMA,
    build_uribench_binding,
    build_uribench_execution_record,
    build_uribench_run_bundle,
    canonical_digest,
)

ROOT = Path(__file__).resolve().parents[1]
EXAMPLES = ROOT / "examples"

DIGEST_A = "sha256:" + "a" * 64
DIGEST_B = "sha256:" + "b" * 64
DIGEST_C = "sha256:" + "c" * 64
DIGEST_D = "sha256:" + "d" * 64
DIGEST_E = "sha256:" + "e" * 64
SOURCE_REV = "1" * 40


def make_context(**overrides):
    ctx = {
        "scope": "scope://subactor/twin-bench/offline-eval",
        "source_revision": SOURCE_REV,
        "gap": "urn:uritime:gap:twin-bench-binding-v1",
        "gap_digest": DIGEST_A,
        "context_digest": DIGEST_B,
        "environment_digest": DIGEST_C,
        "harness_digest": DIGEST_D,
        "evidence": "urn:evidence:twin-bench:example-run-1",
        "producer": "urn:actor:twin-bench:cli",
        "verified_by": "urn:actor:independent-verifier:pending",
    }
    ctx.update(overrides)
    return ctx


class UriBenchBindingUnitTests(unittest.TestCase):
    def setUp(self):
        self.dataset, self.dataset_hash = read(EXAMPLES / "cases.json")
        self.predictions, self.predictions_hash = read(EXAMPLES / "predictions-a.json")
        self.report = score(self.dataset, self.predictions)
        self.report.update(
            dataset_sha256=self.dataset_hash,
            predictions_sha256=self.predictions_hash,
        )

    def test_closed_binding_shape_and_defaults_for_synthetic_report(self):
        binding = build_uribench_binding(self.report, make_context())
        self.assertEqual(
            set(binding.keys()),
            {
                "schema",
                "authority",
                "record_digest",
                "conditions",
                "model",
                "timing_ms",
                "evidence",
                "producer",
                "verified_by",
            },
        )
        self.assertEqual(binding["schema"], BINDING_SCHEMA)
        self.assertEqual(binding["authority"], AUTHORITY)
        self.assertEqual(binding["record_digest"], canonical_digest(self.report))
        self.assertEqual(
            set(binding["conditions"].keys()),
            {
                "scope",
                "source_revision",
                "gap",
                "gap_digest",
                "case_digest",
                "context_digest",
                "environment_digest",
                "harness_digest",
            },
        )
        self.assertEqual(
            binding["conditions"]["case_digest"], f"sha256:{self.dataset_hash}"
        )
        self.assertEqual(
            set(binding["model"].keys()), {"requested", "answered", "installed_digest"}
        )
        self.assertEqual(
            binding["model"]["requested"],
            f"{self.report['engine']}@{self.report['revision']}",
        )
        self.assertIsNone(binding["model"]["answered"])
        self.assertIsNone(binding["model"]["installed_digest"])
        self.assertEqual(set(binding["timing_ms"].keys()), {"cold_load", "warm"})
        self.assertIsNone(binding["timing_ms"]["cold_load"])
        self.assertEqual(binding["timing_ms"]["warm"], self.report["p50_ms"])

    def test_synthetic_report_rejects_model_installed_digest(self):
        with self.assertRaisesRegex(ValueError, "synthetic"):
            build_uribench_binding(
                self.report, make_context(model_installed_digest=DIGEST_E)
            )

    def test_imported_unverified_accepts_model_installed_digest_and_answered(self):
        imported_preds = copy.deepcopy(self.predictions)
        imported_preds["evidence_mode"] = "imported_unverified"
        imported_report = score(self.dataset, imported_preds)
        imported_report.update(
            dataset_sha256=self.dataset_hash,
            predictions_sha256=self.predictions_hash,
        )
        binding = build_uribench_binding(
            imported_report,
            make_context(
                model_requested="engine-a@v1",
                model_answered="engine-a@v1",
                model_installed_digest=DIGEST_E,
                cold_load_ms=12.5,
                warm_ms=3.0,
            ),
        )
        self.assertEqual(binding["model"]["requested"], "engine-a@v1")
        self.assertEqual(binding["model"]["answered"], "engine-a@v1")
        self.assertEqual(binding["model"]["installed_digest"], DIGEST_E)
        self.assertEqual(binding["timing_ms"], {"cold_load": 12.5, "warm": 3.0})

    def test_rejects_missing_required_and_extra_authority_fields(self):
        ctx = make_context()
        del ctx["harness_digest"]
        with self.assertRaisesRegex(ValueError, "missing required"):
            build_uribench_binding(self.report, ctx)

        for key, value in (
            ("grants_execution_authority", True),
            ("execution_allowed", True),
            ("authority", "admin"),
            ("formal_acceptance", True),
        ):
            with self.subTest(key=key):
                with self.assertRaisesRegex(ValueError, "unexpected context field"):
                    build_uribench_binding(self.report, make_context(**{key: value}))

    def test_rejects_invalid_patterns_and_timings(self):
        bad_cases = [
            {"source_revision": "deadbeef"},
            {"scope": "http://not-a-scope"},
            {"gap": "urn:other:gap:bad"},
            {"gap_digest": "md5:1234"},
            {"producer": "not a uri"},
            {"cold_load_ms": -1},
            {"cold_load_ms": float("nan")},
            {"cold_load_ms": True},
            {"warm_ms": -0.1},
            {"warm_ms": float("inf")},
            {"warm_ms": False},
        ]
        for override in bad_cases:
            with self.subTest(override=override):
                with self.assertRaises(ValueError):
                    build_uribench_binding(self.report, make_context(**override))

    def test_rejects_tampered_report(self):
        for patch in (
            {"schema": "other/v1"},
            {"authority": "execution_grant"},
            {"grants_execution_authority": True},
            {"formal_acceptance": True},
            {"execution_allowed": True},
        ):
            with self.subTest(patch=patch):
                bad = dict(self.report)
                bad.update(patch)
                with self.assertRaises(ValueError):
                    build_uribench_binding(bad, make_context())


class UriBenchBindingCliTests(unittest.TestCase):
    def _run_cli(self, *args):
        return subprocess.run(
            [sys.executable, "-B", "-m", "twin_bench", *args],
            cwd=ROOT,
            capture_output=True,
            text=True,
            check=False,
        )

    def test_cli_emits_binding_for_single_prediction_file(self):
        with tempfile.TemporaryDirectory() as tmp:
            ctx_path = Path(tmp) / "ctx.json"
            ctx_path.write_text(json.dumps(make_context()), encoding="utf-8")
            result = self._run_cli(
                str(EXAMPLES / "cases.json"),
                str(EXAMPLES / "predictions-a.json"),
                "--uribench-binding-context",
                str(ctx_path),
            )
            self.assertEqual(result.returncode, 0, result.stderr)
            binding = json.loads(result.stdout)
            self.assertEqual(binding["schema"], BINDING_SCHEMA)
            self.assertEqual(binding["authority"], AUTHORITY)
            self.assertIsNone(binding["model"]["installed_digest"])

    def test_cli_rejects_multiple_predictions_with_binding_context(self):
        with tempfile.TemporaryDirectory() as tmp:
            ctx_path = Path(tmp) / "ctx.json"
            ctx_path.write_text(json.dumps(make_context()), encoding="utf-8")
            result = self._run_cli(
                str(EXAMPLES / "cases.json"),
                str(EXAMPLES / "predictions-a.json"),
                str(EXAMPLES / "predictions-b.json"),
                "--uribench-binding-context",
                str(ctx_path),
            )
            self.assertNotEqual(result.returncode, 0)
            self.assertEqual(result.stdout, "")
            self.assertNotIn("Traceback", result.stderr)
            self.assertIn("exactly one predictions file", result.stderr)

    def test_cli_fails_closed_on_invalid_context_without_traceback(self):
        with tempfile.TemporaryDirectory() as tmp:
            ctx_path = Path(tmp) / "bad-ctx.json"
            ctx_path.write_text(
                json.dumps(make_context(grants_execution_authority=True)),
                encoding="utf-8",
            )
            result = self._run_cli(
                str(EXAMPLES / "cases.json"),
                str(EXAMPLES / "predictions-a.json"),
                "--uribench-binding-context",
                str(ctx_path),
            )
            self.assertNotEqual(result.returncode, 0)
            self.assertEqual(result.stdout, "")
            self.assertNotIn("Traceback", result.stderr)
            self.assertIn("bad-ctx.json", result.stderr)

    def test_cli_emits_run_bundle_for_single_prediction_file(self):
        with tempfile.TemporaryDirectory() as tmp:
            spec_path = Path(tmp) / "bundle.json"
            spec_path.write_text(
                json.dumps(
                    {
                        "context": make_context(),
                        "ticket_id": "ticket-007",
                        "paradigm": "offline-eval",
                        "verdict": "unknown",
                    }
                ),
                encoding="utf-8",
            )
            result = self._run_cli(
                str(EXAMPLES / "cases.json"),
                str(EXAMPLES / "predictions-a.json"),
                "--uribench-run-bundle",
                str(spec_path),
            )
            self.assertEqual(result.returncode, 0, result.stderr)
            bundle = json.loads(result.stdout)
            self.assertEqual(set(bundle.keys()), {"record", "binding"})
            record = bundle["record"]
            binding = bundle["binding"]
            self.assertEqual(record["schema"], EXECUTION_RECORD_SCHEMA)
            self.assertEqual(binding["schema"], BINDING_SCHEMA)
            self.assertEqual(binding["record_digest"], canonical_digest(record))
            self.assertEqual(
                record["git_head"], binding["conditions"]["source_revision"]
            )
            self.assertIsNone(record["quality_score"])
            self.assertIsNone(record["cost_usd"])
            self.assertIsNone(record["duration_s"])
            self.assertIsNone(record["ruff_delta"])
            self.assertNotIn("model", record)

    def test_cli_rejects_binding_context_and_run_bundle_together(self):
        with tempfile.TemporaryDirectory() as tmp:
            ctx_path = Path(tmp) / "ctx.json"
            spec_path = Path(tmp) / "bundle.json"
            ctx_path.write_text(json.dumps(make_context()), encoding="utf-8")
            spec_path.write_text(
                json.dumps(
                    {
                        "context": make_context(),
                        "ticket_id": "ticket-007",
                        "paradigm": "offline-eval",
                        "verdict": "unknown",
                    }
                ),
                encoding="utf-8",
            )
            result = self._run_cli(
                str(EXAMPLES / "cases.json"),
                str(EXAMPLES / "predictions-a.json"),
                "--uribench-binding-context",
                str(ctx_path),
                "--uribench-run-bundle",
                str(spec_path),
            )
            self.assertNotEqual(result.returncode, 0)
            self.assertEqual(result.stdout, "")
            self.assertNotIn("Traceback", result.stderr)
            self.assertIn("mutually exclusive", result.stderr)

    def test_cli_rejects_multiple_predictions_with_run_bundle(self):
        with tempfile.TemporaryDirectory() as tmp:
            spec_path = Path(tmp) / "bundle.json"
            spec_path.write_text(
                json.dumps(
                    {
                        "context": make_context(),
                        "ticket_id": "ticket-007",
                        "paradigm": "offline-eval",
                        "verdict": "unknown",
                    }
                ),
                encoding="utf-8",
            )
            result = self._run_cli(
                str(EXAMPLES / "cases.json"),
                str(EXAMPLES / "predictions-a.json"),
                str(EXAMPLES / "predictions-b.json"),
                "--uribench-run-bundle",
                str(spec_path),
            )
            self.assertNotEqual(result.returncode, 0)
            self.assertEqual(result.stdout, "")
            self.assertNotIn("Traceback", result.stderr)
            self.assertIn("exactly one predictions file", result.stderr)

    def test_cli_run_bundle_fails_closed_on_synthetic_fixed_and_unknown_fields(self):
        with tempfile.TemporaryDirectory() as tmp:
            fixed_path = Path(tmp) / "synthetic-fixed.json"
            fixed_path.write_text(
                json.dumps(
                    {
                        "context": make_context(),
                        "ticket_id": "ticket-007",
                        "paradigm": "offline-eval",
                        "verdict": "fixed",
                    }
                ),
                encoding="utf-8",
            )
            res_fixed = self._run_cli(
                str(EXAMPLES / "cases.json"),
                str(EXAMPLES / "predictions-a.json"),
                "--uribench-run-bundle",
                str(fixed_path),
            )
            self.assertNotEqual(res_fixed.returncode, 0)
            self.assertEqual(res_fixed.stdout, "")
            self.assertNotIn("Traceback", res_fixed.stderr)

            extra_path = Path(tmp) / "extra-key.json"
            extra_path.write_text(
                json.dumps(
                    {
                        "context": make_context(),
                        "ticket_id": "ticket-007",
                        "paradigm": "offline-eval",
                        "verdict": "unknown",
                        "grants_execution_authority": True,
                    }
                ),
                encoding="utf-8",
            )
            res_extra = self._run_cli(
                str(EXAMPLES / "cases.json"),
                str(EXAMPLES / "predictions-a.json"),
                "--uribench-run-bundle",
                str(extra_path),
            )
            self.assertNotEqual(res_extra.returncode, 0)
            self.assertEqual(res_extra.stdout, "")
            self.assertNotIn("Traceback", res_extra.stderr)


class UriBenchExecutionRecordTests(unittest.TestCase):
    def setUp(self):
        self.dataset, self.dataset_hash = read(EXAMPLES / "cases.json")
        self.predictions, self.predictions_hash = read(EXAMPLES / "predictions-a.json")
        self.report = score(self.dataset, self.predictions)
        self.report.update(
            dataset_sha256=self.dataset_hash,
            predictions_sha256=self.predictions_hash,
        )
        imported_preds = copy.deepcopy(self.predictions)
        imported_preds["evidence_mode"] = "imported_unverified"
        self.imported_report = score(self.dataset, imported_preds)
        self.imported_report.update(
            dataset_sha256=self.dataset_hash,
            predictions_sha256=self.predictions_hash,
        )

    def test_bundle_aligns_digest_and_git_head_without_fabricating_metrics(self):
        bundle = build_uribench_run_bundle(
            self.report,
            make_context(),
            ticket_id="ticket-006",
            paradigm="offline-eval",
            verdict="unknown",
        )
        self.assertEqual(set(bundle.keys()), {"record", "binding"})
        record = bundle["record"]
        binding = bundle["binding"]

        self.assertEqual(record["schema"], EXECUTION_RECORD_SCHEMA)
        self.assertEqual(record["authority"], AUTHORITY)
        self.assertEqual(record["ticket_id"], "ticket-006")
        self.assertEqual(record["paradigm"], "offline-eval")
        self.assertEqual(record["verdict"], "unknown")
        self.assertEqual(record["git_head"], binding["conditions"]["source_revision"])
        self.assertIsNone(record["quality_score"])
        self.assertIsNone(record["cost_usd"])
        self.assertIsNone(record["duration_s"])
        self.assertIsNone(record["ruff_delta"])
        self.assertNotIn("model", record)
        self.assertNotIn("complexity_smuggled", record)
        self.assertEqual(binding["record_digest"], canonical_digest(record))

    def test_synthetic_report_rejects_verdict_fixed(self):
        with self.assertRaisesRegex(ValueError, "synthetic"):
            build_uribench_execution_record(
                self.report,
                source_revision=SOURCE_REV,
                ticket_id="ticket-006",
                paradigm="offline-eval",
                verdict="fixed",
            )

    def test_rejects_invalid_inputs_and_conflicting_record_digest(self):
        bad_kwargs = [
            {"ticket_id": "   "},
            {"paradigm": ""},
            {"verdict": ""},
            {"source_revision": "deadbeef"},
            {"model": "   "},
            {"quality_score": float("nan")},
            {"quality_score": True},
            {"cost_usd": -0.01},
            {"duration_s": -1},
            {"ruff_delta": 1.5},
            {"ruff_delta": False},
            {"complexity_smuggled": "false"},
        ]
        base = {
            "source_revision": SOURCE_REV,
            "ticket_id": "ticket-006",
            "paradigm": "offline-eval",
            "verdict": "unknown",
        }
        for patch in bad_kwargs:
            with self.subTest(patch=patch):
                kwargs = dict(base)
                kwargs.update(patch)
                with self.assertRaises(ValueError):
                    build_uribench_execution_record(self.report, **kwargs)

        with self.assertRaisesRegex(ValueError, "missing required"):
            ctx = make_context()
            del ctx["source_revision"]
            build_uribench_run_bundle(
                self.report,
                ctx,
                ticket_id="ticket-006",
                paradigm="offline-eval",
                verdict="unknown",
            )

        with self.assertRaisesRegex(ValueError, "does not match"):
            build_uribench_run_bundle(
                self.report,
                make_context(record_digest=DIGEST_E),
                ticket_id="ticket-006",
                paradigm="offline-eval",
                verdict="unknown",
            )

    def test_imported_unverified_bundle_preserves_explicit_metrics_and_optional_fields(
        self,
    ):
        bundle = build_uribench_run_bundle(
            self.imported_report,
            make_context(
                model_requested="engine-a@v1",
                model_answered="engine-a@v1",
                model_installed_digest=DIGEST_E,
                verified_by="urn:actor:independent-verifier:v1",
            ),
            ticket_id="ticket-006",
            paradigm="offline-eval",
            verdict="fixed",
            model="engine-a@v1",
            quality_score=0.92,
            cost_usd=0.05,
            duration_s=12.4,
            ruff_delta=0,
            repository="subactor/twin-bench",
            run_id="run-001",
            anomaly_class="binding-gap",
            executor="twin-bench-cli",
            complexity_smuggled=False,
            recorded_at="2026-12-30T13:30:00Z",
        )
        record = bundle["record"]
        binding = bundle["binding"]
        self.assertEqual(record["verdict"], "fixed")
        self.assertEqual(record["model"], "engine-a@v1")
        self.assertEqual(record["quality_score"], 0.92)
        self.assertEqual(record["cost_usd"], 0.05)
        self.assertEqual(record["duration_s"], 12.4)
        self.assertEqual(record["ruff_delta"], 0)
        self.assertEqual(record["repository"], "subactor/twin-bench")
        self.assertEqual(record["run_id"], "run-001")
        self.assertEqual(record["anomaly_class"], "binding-gap")
        self.assertEqual(record["executor"], "twin-bench-cli")
        self.assertIs(record["complexity_smuggled"], False)
        self.assertEqual(record["recorded_at"], "2026-12-30T13:30:00Z")
        self.assertEqual(binding["record_digest"], canonical_digest(record))
        # Passing the exact matching record_digest explicitly is accepted.
        bundle_repeat = build_uribench_run_bundle(
            self.imported_report,
            make_context(
                record_digest=binding["record_digest"],
                model_requested="engine-a@v1",
                model_answered="engine-a@v1",
                model_installed_digest=DIGEST_E,
                verified_by="urn:actor:independent-verifier:v1",
            ),
            ticket_id="ticket-006",
            paradigm="offline-eval",
            verdict="fixed",
            model="engine-a@v1",
            quality_score=0.92,
            cost_usd=0.05,
            duration_s=12.4,
            ruff_delta=0,
            repository="subactor/twin-bench",
            run_id="run-001",
            anomaly_class="binding-gap",
            executor="twin-bench-cli",
            complexity_smuggled=False,
            recorded_at="2026-12-30T13:30:00Z",
        )
        self.assertEqual(bundle_repeat, bundle)


if __name__ == "__main__":
    unittest.main()
