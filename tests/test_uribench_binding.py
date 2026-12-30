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
    build_uribench_binding,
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


if __name__ == "__main__":
    unittest.main()
