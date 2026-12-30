"""Compare recorded classifications against a fixed set of labels offline."""

import argparse
import hashlib
import json
import math
import statistics
from pathlib import Path

from . import __version__
from .uribench_binding import build_uribench_binding

MAX_INPUT_BYTES = 8_000_000
LABELS = {
    "VERSION_DRIFT",
    "MISSING_EVIDENCE",
    "CONTRACT_MISMATCH",
    "ENVIRONMENT_FAILURE",
    "VERIFIED_SOURCE",
    "UNKNOWN",
}


def read(path):
    with Path(path).open("rb") as stream:
        raw = stream.read(MAX_INPUT_BYTES + 1)
    if len(raw) > MAX_INPUT_BYTES:
        raise ValueError("input exceeds 8,000,000 bytes")

    def pairs(xs):
        d = {}
        for k, v in xs:
            if k in d:
                raise ValueError("duplicate key")
            d[k] = v
        return d

    def nonfinite(value):
        raise ValueError(f"nonfinite number: {value}")

    data = json.loads(raw, object_pairs_hook=pairs, parse_constant=nonfinite)
    if not isinstance(data, dict):
        raise ValueError("expected a JSON object")
    return data, hashlib.sha256(raw).hexdigest()


def indexed(rows):
    if not isinstance(rows, list):
        raise ValueError("expected list")
    result = {}
    for row in rows:
        if not isinstance(row, dict):
            raise ValueError("expected an object for each case or prediction")
        k = row.get("id")
        if not isinstance(k, str) or not k or k in result:
            raise ValueError("bad or duplicate case ID")
        result[k] = row
    return result


def ratio(n, d):
    return n / d if d else None


def wilson(n, d):
    if not d:
        return None
    z = 1.96
    p = n / d
    den = 1 + z * z / d
    center = (p + z * z / (2 * d)) / den
    half = z * math.sqrt(p * (1 - p) / d + z * z / (4 * d * d)) / den
    return [max(0, center - half), min(1, center + half)]


def score(dataset, pred):
    for field in ("dataset_id", "cutoff"):
        value = dataset.get(field)
        if (
            value is None
            or value == ""
            or type(value) is not type(pred.get(field))
            or value != pred[field]
        ):
            raise ValueError(f"missing or mismatched {field}")
    if pred.get("evidence_mode") not in {"synthetic", "imported_unverified"}:
        raise ValueError("unsupported evidence mode")
    if not pred.get("engine") or not pred.get("revision"):
        raise ValueError("engine revision required")
    cases = indexed(dataset.get("cases"))
    predictions = indexed(pred.get("predictions"))
    if set(cases) != set(predictions):
        raise ValueError("coverage mismatch")
    if any(c.get("label") not in LABELS for c in cases.values()):
        raise ValueError("unknown label")
    n = len(cases)
    correct = top3 = abstain = overclaim = 0
    lat = []
    detail = []
    for k, c in cases.items():
        q = predictions[k]
        options = q.get("ranked_labels")
        if (
            not isinstance(options, list)
            or not 1 <= len(options) <= 3
            or len(set(options)) != len(options)
            or any(x not in LABELS for x in options)
        ):
            raise ValueError("invalid ranking")
        label = c["label"]
        choice = options[0]
        correct += choice == label
        top3 += label in options
        abstain += choice == "UNKNOWN"
        overclaim += choice == "VERIFIED_SOURCE" and label != "VERIFIED_SOURCE"
        ms = q.get("latency_ms")
        if ms is not None:
            if (
                isinstance(ms, bool)
                or not isinstance(ms, (int, float))
                or not math.isfinite(ms)
                or ms < 0
            ):
                raise ValueError("bad latency")
            lat.append(ms)
        detail.append(
            {
                "id": k,
                "expected": label,
                "predicted": choice,
                "correct": choice == label,
            }
        )
    lat.sort()
    return {
        "schema": "twin-bench.offline-advisory/v1",
        "dataset_id": dataset["dataset_id"],
        "cutoff": dataset["cutoff"],
        "engine": pred["engine"],
        "revision": pred["revision"],
        "evidence_mode": pred["evidence_mode"],
        "dataset_kind": dataset.get("kind"),
        "n": n,
        "correct_top1": correct,
        "top1": ratio(correct, n),
        "top1_wilson_95": wilson(correct, n),
        "top3": ratio(top3, n),
        "unknown_count": abstain,
        "unsubstantiated_source_claims": overclaim,
        "latency_samples": len(lat),
        "p50_ms": statistics.median(lat) if lat else None,
        "p95_ms": lat[math.ceil(0.95 * len(lat)) - 1] if lat else None,
        "authority": "observation_only_no_execution_grant",
        "grants_execution_authority": False,
        "formal_acceptance": False,
        "details": detail,
    }


def main():
    parser = argparse.ArgumentParser(prog="twin-bench", description=__doc__)
    parser.add_argument(
        "--version", action="version", version=f"%(prog)s {__version__}"
    )
    parser.add_argument("dataset", help="JSON file of independently labelled cases")
    parser.add_argument(
        "predictions",
        nargs="+",
        help="JSON prediction files for the same dataset and cutoff",
    )
    parser.add_argument(
        "--uribench-binding-context",
        help=(
            "Optional JSON context file to emit a single "
            "wellmanifest.uribench/benchmark-binding/v1 document"
        ),
    )
    args = parser.parse_args()
    reports = []
    current_path = args.dataset
    try:
        if args.uribench_binding_context is not None and len(args.predictions) != 1:
            raise ValueError(
                "--uribench-binding-context requires exactly one predictions file"
            )
        dataset, dataset_hash = read(current_path)
        for current_path in args.predictions:
            predictions, prediction_hash = read(current_path)
            report = score(dataset, predictions)
            report.update(
                dataset_sha256=dataset_hash, predictions_sha256=prediction_hash
            )
            reports.append(report)
        if args.uribench_binding_context is not None:
            current_path = args.uribench_binding_context
            binding_context, _ = read(current_path)
            binding = build_uribench_binding(reports[0], binding_context)
            output = json.dumps(binding, indent=2, sort_keys=True, allow_nan=False)
        else:
            output = json.dumps(
                {
                    "reports": reports,
                    "comparability": "same dataset and cutoff only; synthetic/imported unverified, no deployment conclusion",
                },
                indent=2,
                allow_nan=False,
            )
    except (OSError, ValueError, TypeError, OverflowError, RecursionError) as error:
        parser.error(f"{current_path}: {error}")
    print(output)


if __name__ == "__main__":
    main()
