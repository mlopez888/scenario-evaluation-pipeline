"""CLI: run, query, compare and benchmark local scenario evaluation."""

import argparse
import hashlib
import json
import math
from pathlib import Path
import sqlite3
import statistics
import time

from .pipeline import run


def current(out):
    out = Path(out)
    return out / "runs" / (out / "CURRENT").read_text().strip()


def main():
    parser = argparse.ArgumentParser(prog="scenario_eval")
    commands = parser.add_subparsers(dest="command", required=True)
    for name in ("run", "benchmark"):
        cmd = commands.add_parser(name)
        cmd.add_argument("inputs", nargs="+", help="one or more JSON fixtures or Scenario-proto TFRecord shards")
        cmd.add_argument("--format", choices=("json", "waymo-tfrecord"), default="json")
        cmd.add_argument("--out", default="results/local")
        cmd.add_argument("--workers", type=int, default=1)
        cmd.add_argument("--max-scenarios-per-file", type=int, default=20)
        if name == "run":
            cmd.add_argument("--fail-after", choices=("staged",), help="simulate interruption before publish")
        else:
            cmd.add_argument("--repetitions", type=int, default=5)
    query = commands.add_parser("query")
    query.add_argument("--out", default="results/local")
    query.add_argument("--slice", default="all")
    compare = commands.add_parser("compare")
    compare.add_argument("first", help="run directory or output directory containing CURRENT")
    compare.add_argument("second", help="run directory or output directory containing CURRENT")
    compare.add_argument("--tolerance", type=float, default=0)
    args = parser.parse_args()
    if args.command in ("run", "benchmark"):
        options = dict(paths=args.inputs, fmt=args.format, out=args.out,
                       workers=args.workers, limit=args.max_scenarios_per_file)
        if args.command == "run":
            result = run(**options, fail_after=args.fail_after)
            print(json.dumps(result, sort_keys=True, indent=2))
        else:
            if args.repetitions < 1:
                parser.error("repetitions must be positive")
            runs, query_latencies = [], []
            for _ in range(args.repetitions):
                result = run(**options)
                runs.append(result)
                db = Path(result["path"]) / "results.sqlite"
                started = time.perf_counter_ns()
                with sqlite3.connect(f"file:{db}?mode=ro", uri=True) as conn:
                    conn.execute("SELECT e.horizon_s,e.baseline,COUNT(*),AVG(e.error_m) "
                                 "FROM errors AS e JOIN memberships AS m "
                                 "USING (scenario_id,track_id,horizon_s,baseline) "
                                 "WHERE m.slice=? GROUP BY e.horizon_s,e.baseline "
                                 "ORDER BY e.horizon_s,e.baseline", ("close_interaction",)).fetchall()
                query_latencies.append((time.perf_counter_ns() - started) / 1e6)
            report = {"repetitions": args.repetitions, "scenario_count": result["manifest"]["accepted_scenarios"],
                      "track_count": result["manifest"]["accepted_tracks"],
                      "forecast_rows": result["manifest"]["forecast_rows"],
                      "run_ids": [r["run_id"] for r in runs],
                      "ingestion_s_median": statistics.median(r["ingestion_seconds"] for r in runs),
                      "evaluation_s_median": statistics.median(r["evaluation_seconds"] for r in runs),
                      "materialization_s_median": statistics.median(r["materialization_seconds"] for r in runs),
                      "end_to_end_s_median": statistics.median(r["end_to_end_seconds"] for r in runs),
                      "query_ms_median": statistics.median(query_latencies),
                      "ingestion_s_samples": [r["ingestion_seconds"] for r in runs],
                      "evaluation_s_samples": [r["evaluation_seconds"] for r in runs],
                      "materialization_s_samples": [r["materialization_seconds"] for r in runs],
                      "end_to_end_s_samples": [r["end_to_end_seconds"] for r in runs],
                      "query_ms_samples": query_latencies}
            print(json.dumps(report, sort_keys=True, indent=2))
    elif args.command == "query":
        db = current(args.out) / "results.sqlite"
        with sqlite3.connect(f"file:{db}?mode=ro", uri=True) as conn:
            conn.row_factory = sqlite3.Row
            rows = conn.execute("SELECT * FROM slice_results WHERE slice=? "
                                "ORDER BY horizon_s,baseline", (args.slice,)).fetchall()
        print(json.dumps([dict(row) for row in rows], indent=2))
    elif args.command == "compare":
        if not math.isfinite(args.tolerance) or args.tolerance < 0:
            parser.error("tolerance must be finite and nonnegative")
        dirs = [current(p) if (Path(p) / "CURRENT").exists() else Path(p) for p in (args.first, args.second)]
        paths = [p / "canonical.jsonl" for p in dirs]
        data = [p.read_bytes() for p in paths]
        if data[0] == data[1]:
            print(json.dumps({"exact": True, "sha256": hashlib.sha256(data[0]).hexdigest()}))
            return
        left, right = ([json.loads(line) for line in blob.splitlines()] for blob in data)
        if len(left) != len(right):
            raise SystemExit("different record counts")
        max_delta = 0.0
        for index, (a, b) in enumerate(zip(left, right)):
            if a["table"] != b["table"] or a["row"].keys() != b["row"].keys():
                raise SystemExit(f"different schema at record {index}")
            for key, value in a["row"].items():
                other = b["row"][key]
                if isinstance(value, float) and isinstance(other, float) and key not in ("time_s", "current_time_s"):
                    delta = abs(value - other)
                    max_delta = max(max_delta, delta)
                    if delta > args.tolerance:
                        raise SystemExit(f"numeric difference at record {index} field {key}: {delta}")
                elif value != other:
                    raise SystemExit(f"structural difference at record {index} field {key}")
        print(json.dumps({"exact": False, "within_tolerance": args.tolerance,
                          "max_abs_numeric_difference": max_delta}))


if __name__ == "__main__":
    main()
