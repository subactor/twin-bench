"""Regression tests for the offline module's command-line interface."""

import importlib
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


def _assert_schema_closed(testcase, schema, path="$"):
    node_type = schema.get("type")
    types = [node_type] if isinstance(node_type, str) else (node_type or [])
    if "object" in types:
        ap = schema.get("additionalProperties")
        testcase.assertTrue(
            ap is False or (isinstance(ap, dict) and bool(ap)),
            f"{path} must close additionalProperties",
        )
        for key, prop in (schema.get("properties") or {}).items():
            _assert_schema_closed(testcase, prop, f"{path}.properties.{key}")
        if isinstance(ap, dict):
            _assert_schema_closed(testcase, ap, f"{path}.additionalProperties")
    if "array" in types:
        items = schema.get("items")
        testcase.assertIsInstance(items, dict, f"{path} must declare dict items")
        _assert_schema_closed(testcase, items, f"{path}.items")
    for keyword in ("oneOf", "anyOf", "allOf"):
        for index, branch in enumerate(schema.get(keyword) or []):
            _assert_schema_closed(testcase, branch, f"{path}.{keyword}[{index}]")


def _assert_no_ref(testcase, node, path="$"):
    if isinstance(node, dict):
        testcase.assertNotIn("$ref", node, f"{path} must not contain $ref")
        for key, value in node.items():
            _assert_no_ref(testcase, value, f"{path}.{key}")
    elif isinstance(node, list):
        for index, item in enumerate(node):
            _assert_no_ref(testcase, item, f"{path}[{index}]")


def _assert_value_matches_schema(testcase, value, schema, path="$"):
    if "const" in schema:
        testcase.assertEqual(value, schema["const"], path)
    if "enum" in schema:
        testcase.assertIn(value, schema["enum"], path)
    node_type = schema.get("type")
    if isinstance(node_type, str):
        types = [node_type]
    elif isinstance(node_type, list):
        types = node_type
    else:
        types = []
    if types:
        ok = False
        for t in types:
            if t == "null" and value is None:
                ok = True
            elif t == "boolean" and isinstance(value, bool):
                ok = True
            elif t == "integer" and isinstance(value, int) and not isinstance(value, bool):
                ok = True
            elif t == "number" and isinstance(value, (int, float)) and not isinstance(value, bool):
                ok = True
            elif t == "string" and isinstance(value, str):
                ok = True
            elif t == "array" and isinstance(value, list):
                ok = True
            elif t == "object" and isinstance(value, dict):
                ok = True
        testcase.assertTrue(ok, f"{path}: {value!r} not in types {types}")
    if isinstance(value, dict) and ("properties" in schema or "required" in schema or schema.get("additionalProperties") is False):
        props = schema.get("properties") or {}
        for req in schema.get("required") or []:
            testcase.assertIn(req, value, f"{path}.{req} missing")
        if schema.get("additionalProperties") is False:
            extra = sorted(set(value.keys()) - set(props.keys()))
            testcase.assertEqual(extra, [], f"{path} unexpected keys: {extra}")
        for key, item in value.items():
            if key in props:
                _assert_value_matches_schema(testcase, item, props[key], f"{path}.{key}")
    if isinstance(value, list) and "items" in schema:
        for index, item in enumerate(value):
            _assert_value_matches_schema(testcase, item, schema["items"], f"{path}[{index}]")


class DockUriManifestTests(unittest.TestCase):
    def test_dockuri_manifest_exposes_closed_pure_operations(self):
        manifest = json.loads(
            (ROOT / "operations" / "dockuri.json").read_text(encoding="utf-8")
        )
        self.assertEqual(manifest["schema"], "wellmanifest.dockuri/manifest/v1")
        self.assertEqual(manifest["authority"], "catalog_only_no_execution_grant")
        self.assertIs(manifest["grants_execution_authority"], False)
        _assert_no_ref(self, manifest)

        ops = manifest["operations"]
        self.assertEqual(
            [op["id"] for op in ops],
            [
                "score_predictions",
                "build_uribench_binding",
                "build_uribench_execution_record",
                "build_uribench_run_bundle",
            ],
        )
        uris = [op["uri"] for op in ops]
        self.assertEqual(len(uris), len(set(uris)))

        for op in ops:
            self.assertEqual(op["effects"], ["pure"])
            module_path, attr = op["runtimeRef"].split(":", 1)
            module_name = module_path.removesuffix(".py").replace("/", ".")
            target = getattr(importlib.import_module(module_name), attr)
            self.assertTrue(callable(target), op["runtimeRef"])
            self.assertIs(
                op["inputSchema"].get("additionalProperties"),
                False,
                f"{op['id']}.input must close top-level additionalProperties",
            )
            _assert_schema_closed(self, op["outputSchema"], f"{op['id']}.output")

    def test_dockuri_manifest_live_outputs_match_closed_schemas(self):
        manifest = json.loads(
            (ROOT / "operations" / "dockuri.json").read_text(encoding="utf-8")
        )
        ops_by_id = {op["id"]: op for op in manifest["operations"]}

        def resolve(op_id):
            module_path, attr = ops_by_id[op_id]["runtimeRef"].split(":", 1)
            module_name = module_path.removesuffix(".py").replace("/", ".")
            return getattr(importlib.import_module(module_name), attr)

        dataset, ds_hash = read(EXAMPLES / "cases.json")
        preds, p_hash = read(EXAMPLES / "predictions-a.json")
        imp_preds = json.loads(json.dumps(preds))
        imp_preds["evidence_mode"] = "imported_unverified"
        source_rev = "1" * 40
        context = {
            "scope": "scope://subactor/twin-bench/offline-eval",
            "source_revision": source_rev,
            "gap": "urn:uritime:gap:twin-bench-binding-v1",
            "gap_digest": "sha256:" + "a" * 64,
            "context_digest": "sha256:" + "b" * 64,
            "environment_digest": "sha256:" + "c" * 64,
            "harness_digest": "sha256:" + "d" * 64,
            "evidence": "urn:evidence:twin-bench:manifest-check",
            "producer": "urn:actor:twin-bench:cli",
            "verified_by": "urn:actor:independent-verifier:pending",
        }

        report = resolve("score_predictions")(dataset, preds)
        report.update(dataset_sha256=ds_hash, predictions_sha256=p_hash)
        _assert_value_matches_schema(
            self, report, ops_by_id["score_predictions"]["outputSchema"], "score_predictions"
        )

        binding = resolve("build_uribench_binding")(report, context)
        _assert_value_matches_schema(
            self, binding, ops_by_id["build_uribench_binding"]["outputSchema"], "build_uribench_binding"
        )

        syn_record = resolve("build_uribench_execution_record")(
            report,
            source_revision=source_rev,
            ticket_id="ticket-008",
            paradigm="offline-eval",
            verdict="unknown",
        )
        _assert_value_matches_schema(
            self,
            syn_record,
            ops_by_id["build_uribench_execution_record"]["outputSchema"],
            "build_uribench_execution_record[synthetic]",
        )

        imp_report = resolve("score_predictions")(dataset, imp_preds)
        imp_report.update(dataset_sha256=ds_hash, predictions_sha256=p_hash)
        imp_bundle = resolve("build_uribench_run_bundle")(
            imp_report,
            {
                **context,
                "model_requested": "engine-a@v1",
                "model_answered": "engine-a@v1",
                "model_installed_digest": "sha256:" + "e" * 64,
                "verified_by": "urn:actor:independent-verifier:v1",
            },
            ticket_id="ticket-008",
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
            recorded_at="2026-12-30T14:15:00Z",
        )
        _assert_value_matches_schema(
            self,
            imp_bundle,
            ops_by_id["build_uribench_run_bundle"]["outputSchema"],
            "build_uribench_run_bundle[imported]",
        )
