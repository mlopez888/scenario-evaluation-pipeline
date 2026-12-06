"""Measure fixed first-N prefixes of one private TFRecord shard.

Writes the pipeline artifacts and machine-readable samples outside the checkout.
"""

import argparse
import hashlib
import json
import os
from pathlib import Path
import platform
import sqlite3
import subprocess
import sys
import time


QUERY = ("SELECT e.horizon_s,e.baseline,COUNT(*),AVG(e.error_m) "
         "FROM errors AS e JOIN memberships AS m "
         "USING (scenario_id,track_id,horizon_s,baseline) "
         "WHERE m.slice=? GROUP BY e.horizon_s,e.baseline "
         "ORDER BY e.horizon_s,e.baseline")


def sha256(path):
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def measure(path, output, limit):
    command = [sys.executable, "-m", "scenario_eval", "run", str(path),
               "--format", "waymo-tfrecord", "--out", str(output),
               "--workers", "1", "--max-scenarios-per-file", str(limit)]
    started = time.perf_counter()
    result = subprocess.run(command, capture_output=True, text=True, check=True)
    process_s = time.perf_counter() - started
    run = json.loads(result.stdout)
    db = Path(run["path"]) / "results.sqlite"
    query_started = time.perf_counter()
    with sqlite3.connect(f"file:{db}?mode=ro", uri=True) as connection:
        query_rows = connection.execute(QUERY, ("close_interaction",)).fetchall()
    query_ms = (time.perf_counter() - query_started) * 1000
    return {"ingestion_s": run["ingestion_seconds"],
            "evaluation_s": run["evaluation_seconds"],
            "materialization_s": run["materialization_seconds"],
            "pipeline_s": run["end_to_end_seconds"], "process_s": process_s,
            "query_ms": query_ms, "query_rows": len(query_rows),
            "run_id": run["run_id"], "manifest": run["manifest"]}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("shard", type=Path)
    parser.add_argument("--output", type=Path, required=True,
                        help="directory outside Git for pipeline output and timing samples")
    parser.add_argument("--limits", type=int, nargs="+", default=[20, 100, 200])
    parser.add_argument("--repetitions", type=int, default=5)
    args = parser.parse_args()
    shard, output = args.shard.resolve(), args.output.resolve()
    checkout = Path(__file__).resolve().parents[1]
    if output == checkout or checkout in output.parents:
        parser.error("output must be outside the checkout")
    if not shard.is_file() or args.repetitions < 5 or any(n < 1 for n in args.limits):
        parser.error("provide an existing shard, at least five repetitions, and positive limits")
    output.mkdir(parents=True, exist_ok=True)
    report = {"input_name": shard.name, "input_sha256": sha256(shard),
              "input_bytes": shard.stat().st_size, "machine": platform.platform(),
              "machine_arch": platform.machine(), "python": sys.version,
              "workers": 1, "selection": "first N records of one shard",
              "repetitions": args.repetitions, "query_sql": QUERY,
              "query_parameter": "close_interaction", "subsets": {}}
    for limit in args.limits:
        runs = output / f"n{limit}"
        warmup = measure(shard, runs, limit)
        print(f"N={limit} warmup process={warmup['process_s']:.3f}s", flush=True)
        samples = []
        for index in range(args.repetitions):
            sample = measure(shard, runs, limit)
            samples.append(sample)
            print(f"N={limit} sample {index + 1}/{args.repetitions} process={sample['process_s']:.3f}s", flush=True)
        if any(sample["manifest"] != warmup["manifest"] or sample["run_id"] != warmup["run_id"] for sample in samples):
            raise RuntimeError(f"N={limit}: outputs changed between repetitions")
        report["subsets"][str(limit)] = {"warmup": warmup, "samples": samples}
        (output / "timings.json").write_text(json.dumps(report, indent=2) + "\n")


if __name__ == "__main__":
    main()
