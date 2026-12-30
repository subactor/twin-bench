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
    import re

    if "oneOf" in schema:
        matches = 0
        errors = []
        for idx, branch in enumerate(schema["oneOf"]):
            try:
                _assert_value_matches_schema(testcase, value, branch, f"{path}.oneOf[{idx}]")
                matches += 1
            except AssertionError as exc:
                errors.append(str(exc))
        testcase.assertEqual(
            matches, 1, f"{path}: expected exactly one oneOf match, got {matches}: {errors}"
        )
        return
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
    if isinstance(value, str):
        if "minLength" in schema:
            testcase.assertGreaterEqual(len(value), schema["minLength"], path)
        if "pattern" in schema:
            testcase.assertRegex(value, schema["pattern"], path)
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        if "minimum" in schema:
            testcase.assertGreaterEqual(value, schema["minimum"], path)
        if "maximum" in schema:
            testcase.assertLessEqual(value, schema["maximum"], path)
    if isinstance(value, dict):
        if "minProperties" in schema:
            testcase.assertGreaterEqual(len(value), schema["minProperties"], path)
        if "maxProperties" in schema:
            testcase.assertLessEqual(len(value), schema["maxProperties"], path)
        props = schema.get("properties") or {}
        ap = schema.get("additionalProperties")
        for req in schema.get("required") or []:
            testcase.assertIn(req, value, f"{path}.{req} missing")
        if ap is False:
            extra = sorted(set(value.keys()) - set(props.keys()))
            testcase.assertEqual(extra, [], f"{path} unexpected keys: {extra}")
        for key, item in value.items():
            if key in props:
                _assert_value_matches_schema(testcase, item, props[key], f"{path}.{key}")
            elif isinstance(ap, dict):
                _assert_value_matches_schema(testcase, item, ap, f"{path}.{key}")
    if isinstance(value, list):
        if "minItems" in schema:
            testcase.assertGreaterEqual(len(value), schema["minItems"], path)
        if "maxItems" in schema:
            testcase.assertLessEqual(len(value), schema["maxItems"], path)
        if schema.get("uniqueItems") is True:
            testcase.assertEqual(len(value), len(set(json.dumps(x, sort_keys=True) for x in value)), path)
        if "items" in schema:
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
                "project_twin_graph_predictions",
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
            _assert_schema_closed(self, op["inputSchema"], f"{op['id']}.input")
            _assert_schema_closed(self, op["outputSchema"], f"{op['id']}.output")

    def test_nested_input_schemas_reject_empty_objects(self):
        manifest = json.loads(
            (ROOT / "operations" / "dockuri.json").read_text(encoding="utf-8")
        )
        ops_by_id = {op["id"]: op for op in manifest["operations"]}
        targets = [
            ("score_predictions", "dataset"),
            ("score_predictions", "pred"),
            ("build_uribench_binding", "report"),
            ("build_uribench_binding", "context"),
            ("build_uribench_execution_record", "report"),
            ("build_uribench_run_bundle", "report"),
            ("build_uribench_run_bundle", "context"),
            ("project_twin_graph_predictions", "graph_report"),
        ]
        for op_id, prop_name in targets:
            with self.subTest(op=op_id, prop=prop_name):
                prop_schema = ops_by_id[op_id]["inputSchema"]["properties"][prop_name]
                self.assertTrue(prop_schema.get("required"), f"{op_id}.{prop_name} must declare required fields")
                with self.assertRaises(AssertionError):
                    _assert_value_matches_schema(self, {}, prop_schema, f"{op_id}.{prop_name}")

    def test_dockuri_manifest_live_inputs_and_outputs_match_closed_schemas(self):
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

        _assert_value_matches_schema(
            self,
            {"dataset": dataset, "pred": preds},
            ops_by_id["score_predictions"]["inputSchema"],
            "score_predictions.input",
        )
        report = resolve("score_predictions")(dataset, preds)
        report.update(dataset_sha256=ds_hash, predictions_sha256=p_hash)
        _assert_value_matches_schema(
            self, report, ops_by_id["score_predictions"]["outputSchema"], "score_predictions"
        )

        _assert_value_matches_schema(
            self,
            {"report": report, "context": context},
            ops_by_id["build_uribench_binding"]["inputSchema"],
            "build_uribench_binding.input",
        )
        binding = resolve("build_uribench_binding")(report, context)
        _assert_value_matches_schema(
            self, binding, ops_by_id["build_uribench_binding"]["outputSchema"], "build_uribench_binding"
        )

        _assert_value_matches_schema(
            self,
            {
                "report": report,
                "source_revision": source_rev,
                "ticket_id": "ticket-011",
                "paradigm": "offline-eval",
                "verdict": "unknown",
            },
            ops_by_id["build_uribench_execution_record"]["inputSchema"],
            "build_uribench_execution_record.input",
        )
        syn_record = resolve("build_uribench_execution_record")(
            report,
            source_revision=source_rev,
            ticket_id="ticket-011",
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
        imp_ctx = {
            **context,
            "model_requested": "engine-a@v1",
            "model_answered": "engine-a@v1",
            "model_installed_digest": "sha256:" + "e" * 64,
            "verified_by": "urn:actor:independent-verifier:v1",
        }
        _assert_value_matches_schema(
            self,
            {
                "report": imp_report,
                "context": imp_ctx,
                "ticket_id": "ticket-011",
                "paradigm": "offline-eval",
                "verdict": "fixed",
                "model": "engine-a@v1",
                "quality_score": 0.92,
                "cost_usd": 0.05,
                "duration_s": 12.4,
                "ruff_delta": 0,
                "repository": "subactor/twin-bench",
                "run_id": "run-001",
                "anomaly_class": "binding-gap",
                "executor": "twin-bench-cli",
                "complexity_smuggled": False,
                "recorded_at": "2026-12-30T16:20:00Z",
            },
            ops_by_id["build_uribench_run_bundle"]["inputSchema"],
            "build_uribench_run_bundle.input",
        )
        imp_bundle = resolve("build_uribench_run_bundle")(
            imp_report,
            imp_ctx,
            ticket_id="ticket-011",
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
            recorded_at="2026-12-30T16:20:00Z",
        )
        _assert_value_matches_schema(
            self,
            imp_bundle,
            ops_by_id["build_uribench_run_bundle"]["outputSchema"],
            "build_uribench_run_bundle[imported]",
        )

        real_shape_graph = {
            "schema": "twin-graph.read-only-assessment/v1",
            "graph_id": "fictional-catalogue",
            "revision": "1",
            "snapshot_id": "fictional-001",
            "graph_sha256": "a" * 64,
            "snapshot_sha256": "b" * 64,
            "note": "Assessment of supplied observations only.",
            "counts": {"PASS": 1, "FAIL": 1, "UNKNOWN": 1},
            "nodes": {
                "draft": {"label": "Draft", "assessment": "PASS", "dependencies": {}, "evidence": {"draft_exists": "PASS"}},
                "print": {"label": "Print", "assessment": "FAIL", "dependencies": {"draft": "PASS"}, "evidence": {"print_proof": "FAIL"}},
                "web": {"label": "Web", "assessment": "UNKNOWN", "dependencies": {"draft": "PASS"}, "evidence": {"web_proof": "UNKNOWN"}},
            },
            "authority": "observation_only_no_execution_grant",
            "grants_execution_authority": False,
            "acceptance_granted": False,
        }
        _assert_value_matches_schema(
            self,
            {
                "graph_report": real_shape_graph,
                "cutoff": "2026-12-30",
                "fail_label_map": {"print": "MISSING_EVIDENCE"},
                "pass_label": "UNKNOWN",
            },
            ops_by_id["project_twin_graph_predictions"]["inputSchema"],
            "project_twin_graph_predictions.input",
        )
        projected = resolve("project_twin_graph_predictions")(
            real_shape_graph,
            cutoff="2026-12-30",
            fail_label_map={"print": "MISSING_EVIDENCE"},
            pass_label="UNKNOWN",
        )
        _assert_value_matches_schema(
            self,
            projected,
            ops_by_id["project_twin_graph_predictions"]["outputSchema"],
            "project_twin_graph_predictions.output",
        )
        # Projected predictions must chain directly into score_predictions.input.pred.
        _assert_value_matches_schema(
            self,
            projected,
            ops_by_id["score_predictions"]["inputSchema"]["properties"]["pred"],
            "score_predictions.input.pred[from_twin_graph]",
        )

    def test_uribench_run_bundle_example_reproduces_byte_for_byte(self):
        from twin_bench.uribench_binding import canonical_digest

        spec_path = EXAMPLES / "uribench-run-bundle-spec.json"
        bundle_path = EXAMPLES / "uribench-run-bundle.json"
        result = subprocess.run(
            [
                sys.executable,
                "-B",
                "-m",
                "twin_bench",
                str(EXAMPLES / "cases.json"),
                str(EXAMPLES / "predictions-a.json"),
                "--uribench-run-bundle",
                str(spec_path),
            ],
            cwd=ROOT,
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        expected_text = bundle_path.read_text(encoding="utf-8")
        self.assertEqual(result.stdout, expected_text)

        bundle = json.loads(expected_text)
        self.assertEqual(set(bundle.keys()), {"record", "binding"})
        self.assertEqual(bundle["record"]["verdict"], "unknown")
        self.assertEqual(bundle["record"]["authority"], "observation_only_no_execution_grant")
        self.assertEqual(bundle["binding"]["authority"], "observation_only_no_execution_grant")
        self.assertEqual(
            bundle["binding"]["record_digest"], canonical_digest(bundle["record"])
        )
