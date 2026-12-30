# Twin Bench

Twin Bench scores **recorded classifications** against a labelled JSON dataset.
It runs offline on Python 3.10 or later using the standard library. The scorer
never calls a model, dispatches work, changes a ticket or grants approval.

## Try the included examples

Install the package in a virtual environment and locate the bundled JSON files.

```sh
python -m pip install twin-bench
twin-bench --version
examples=$(python -c 'from importlib.resources import files; print(files("twin_bench") / "examples")')
twin-bench "$examples/cases.json" "$examples/predictions-a.json" "$examples/predictions-b.json"
```

The two handwritten series score **10/12** and **8/12** first choices on
fictional cases. Series B also makes one unsupported `VERIFIED_SOURCE` claim.
The [reference report](https://github.com/subactor/twin-bench/blob/main/examples/report.json)
lets you check your installation. These examples measure the scorer's behavior.
They provide no evidence about the performance of any real engine.

## Score your own records

```sh
twin-bench labels.json first-run.json second-run.json > comparison.json
```

Use a frozen, permitted snapshot with labels reviewed independently of the
classifiers. All input files must share a dataset ID and cutoff. Each prediction
file must cover every case exactly once. Input files are limited to 8,000,000
bytes each. Keep personal information and secrets out of the files.

A minimal dataset contains a case ID and its expected label.

```json
{
  "dataset_id": "example",
  "cutoff": "fixed",
  "cases": [{"id": "c1", "label": "VERSION_DRIFT"}]
}
```

Each prediction gives one to three distinct labels in order of preference.
Record latency only when it was measured.

```json
{
  "dataset_id": "example",
  "cutoff": "fixed",
  "engine": "handwritten",
  "revision": "1",
  "evidence_mode": "synthetic",
  "predictions": [{"id": "c1", "ranked_labels": ["VERSION_DRIFT", "UNKNOWN"]}]
}
```

- Labels are `VERSION_DRIFT`, `MISSING_EVIDENCE`, `CONTRACT_MISMATCH`,
  `ENVIRONMENT_FAILURE`, `VERIFIED_SOURCE` and `UNKNOWN`.
- Evidence mode is `synthetic` or `imported_unverified`. Optional `latency_ms`
  values must be finite and nonnegative.
- Each report includes top-1 and top-3 accuracy, a 95% Wilson interval for
  top-1, abstentions, unsupported source claims, per-case results and SHA-256
  hashes of the original files. Latency percentiles are `null` without samples.
- If any file fails validation, the command exits with an error and emits no
  partial report. Both `formal_acceptance` and `grants_execution_authority`
  stay false on every successful run.

## Run from a checkout

```sh
python -m unittest discover -s tests -v
python -m twin_bench examples/cases.json examples/predictions-a.json examples/predictions-b.json
```

See the [Atlas notes](https://github.com/subactor/twin-bench/blob/main/docs/README.md)
for the original advisory backlog. Native [UriBench](https://github.com/wellmanifest/uribench)
compatibility and independent review of historical labels remain open.
Compare systems only within the same task and snapshot.
