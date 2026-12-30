"""Regression tests for the offline module's command-line interface."""

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from twin_bench import __version__
from twin_bench.__main__ import read, score

ROOT = Path(__file__).resolve().parents[1]
EXAMPLES = ROOT / "examples"


class CommandLineTests(unittest.TestCase):
    def run_scorer(self, *predictions):
        return subprocess.run(
            [
                sys.executable,
                "-B",
                "-m",
                "twin_bench",
                EXAMPLES / "cases.json",
                *(EXAMPLES / name for name in predictions),
            ],
            cwd=ROOT,
            capture_output=True,
            text=True,
            check=False,
        )

    def test_two_series_reproduce_the_reference_report(self):
        result = self.run_scorer("predictions-a.json", "predictions-b.json")
        self.assertEqual(result.returncode, 0, result.stderr)
        reference = json.loads((EXAMPLES / "report.json").read_text(encoding="utf-8"))
        self.assertEqual(json.loads(result.stdout), reference)

    def test_invalid_second_series_never_emits_a_partial_report(self):
        result = self.run_scorer("predictions-a.json", "cases.json")
        self.assertNotEqual(result.returncode, 0)
        self.assertEqual(result.stdout, "")
        self.assertNotIn("Traceback", result.stderr)
        self.assertIn("cases.json", result.stderr)

    def test_version_needs_no_files(self):
        result = subprocess.run(
            [sys.executable, "-B", "-m", "twin_bench", "--version"],
            cwd=ROOT,
            capture_output=True,
            text=True,
            check=True,
        )
        self.assertEqual(result.stdout.strip(), f"twin-bench {__version__}")
        self.assertEqual(result.stderr, "")


class InputTests(unittest.TestCase):
    def setUp(self):
        self.dataset, _ = read(EXAMPLES / "cases.json")
        self.predictions, _ = read(EXAMPLES / "predictions-a.json")

    def test_missing_scope_on_both_sides_is_not_a_match(self):
        del self.dataset["cutoff"]
        del self.predictions["cutoff"]
        with self.assertRaisesRegex(ValueError, "cutoff"):
            score(self.dataset, self.predictions)

    def test_boolean_is_not_a_latency(self):
        self.predictions["predictions"][0]["latency_ms"] = True
        with self.assertRaisesRegex(ValueError, "latency"):
            score(self.dataset, self.predictions)

    def test_nonstandard_numbers_and_duplicate_keys_are_rejected(self):
        for raw in ('{"key":1,"key":2}', '{"value":NaN}', '{"value":Infinity}'):
            with self.subTest(raw=raw), tempfile.TemporaryDirectory() as folder:
                path = Path(folder) / "input.json"
                path.write_text(raw, encoding="utf-8")
                with self.assertRaises(ValueError):
                    read(path)

    def test_only_measured_latencies_count(self):
        for row, value in zip(self.predictions["predictions"], [0, 5, 15, 20]):
            row["latency_ms"] = value
        report = score(self.dataset, self.predictions)
        self.assertEqual(report["latency_samples"], 4)
        self.assertEqual(report["p50_ms"], 10)
        self.assertEqual(report["p95_ms"], 20)
        self.assertFalse(report["formal_acceptance"])
        self.assertFalse(report["grants_execution_authority"])
