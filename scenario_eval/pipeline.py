"""Build immutable local runs and publish them with one atomic pointer update."""

from concurrent.futures import ProcessPoolExecutor
import hashlib
import json
import os
from pathlib import Path
import shutil
import sqlite3
import statistics
import tempfile
import time

from . import VERSION
from .core import evaluate
from .ingest import file_sha256, parse_file


def encoded(value):
    return (json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False) + "\n").encode()


def _database(path, inputs, scenarios, states, rejected, excluded, errors, members, summary):
    connection = sqlite3.connect(path)
    try:
        connection.executescript("""
        PRAGMA journal_mode=DELETE;
        CREATE TABLE inputs (name TEXT NOT NULL, sha256 TEXT NOT NULL, PRIMARY KEY(name,sha256));
        CREATE TABLE scenarios (scenario_id TEXT PRIMARY KEY, track_count INTEGER NOT NULL, current_time_s REAL NOT NULL);
        CREATE TABLE states (scenario_id TEXT NOT NULL, track_id TEXT NOT NULL, object_type TEXT NOT NULL,
                             time_index INTEGER NOT NULL, time_s REAL NOT NULL, valid INTEGER NOT NULL,
                             x REAL, y REAL, PRIMARY KEY (scenario_id,track_id,time_index));
        CREATE INDEX ix_states_time ON states(scenario_id,time_index,object_type);
        CREATE TABLE rejected (source TEXT NOT NULL, scenario_id TEXT, reason TEXT NOT NULL, detail TEXT NOT NULL);
        CREATE TABLE exclusions (scenario_id TEXT NOT NULL, track_id TEXT NOT NULL, horizon_s INTEGER,
                                 reason TEXT NOT NULL);
        CREATE TABLE errors (scenario_id TEXT NOT NULL, track_id TEXT NOT NULL, horizon_s INTEGER NOT NULL,
                             elapsed_s REAL NOT NULL, baseline TEXT NOT NULL, error_m REAL NOT NULL, pred_x REAL NOT NULL,
                             pred_y REAL NOT NULL, truth_x REAL NOT NULL, truth_y REAL NOT NULL,
                             PRIMARY KEY (scenario_id,track_id,horizon_s,baseline));
        CREATE TABLE memberships (scenario_id TEXT NOT NULL, track_id TEXT NOT NULL, horizon_s INTEGER NOT NULL,
                                  baseline TEXT NOT NULL, slice TEXT NOT NULL,
                                  PRIMARY KEY (scenario_id,track_id,horizon_s,baseline,slice));
        CREATE TABLE slice_results (slice TEXT NOT NULL, horizon_s INTEGER NOT NULL, baseline TEXT NOT NULL,
                                    count INTEGER NOT NULL, mean_displacement_error_m REAL,
                                    PRIMARY KEY (slice,horizon_s,baseline));
        CREATE INDEX ix_slices ON memberships(slice,horizon_s,baseline);
        """)
        connection.executemany("INSERT INTO inputs VALUES (?,?)", ((x["name"], x["sha256"]) for x in inputs))
        connection.executemany("INSERT INTO scenarios VALUES (?,?,?)", (
            (s["scenario_id"], len(s["tracks"]), s["timestamps"][s["current"]]) for s in scenarios))
        connection.executemany("INSERT INTO states VALUES (?,?,?,?,?,?,?,?)", (
            (r["scenario_id"], r["track_id"], r["object_type"], r["time_index"],
             r["time_s"], r["valid"], r["x"], r["y"]) for r in states))
        connection.executemany("INSERT INTO rejected VALUES (?,?,?,?)", (
            (r["source"], r["scenario_id"], r["reason"], r["detail"]) for r in rejected))
        connection.executemany("INSERT INTO exclusions VALUES (?,?,?,?)", (
            (x["scenario_id"], x["track_id"], x.get("horizon_s"), x["reason"]) for x in excluded))
        connection.executemany("INSERT INTO errors VALUES (?,?,?,?,?,?,?,?,?,?)", (
            tuple(e[k] for k in ("scenario_id", "track_id", "horizon_s", "elapsed_s", "baseline", "error_m",
                                 "pred_x", "pred_y", "truth_x", "truth_y")) for e in errors))
        connection.executemany("INSERT INTO memberships VALUES (?,?,?,?,?)", (
            tuple(m[k] for k in ("scenario_id", "track_id", "horizon_s", "baseline", "slice"))
            for m in members))
        connection.executemany("INSERT INTO slice_results VALUES (?,?,?,?,?)", (
            (r["slice"], r["horizon_s"], r["baseline"], r["count"],
             r["mean_displacement_error_m"]) for r in summary))
        connection.commit()
    finally:
        connection.close()


def run(paths, fmt, out, workers=1, limit=20, fail_after=None):
    if not paths or workers < 1 or workers > 64 or limit < 1:
        raise ValueError("provide inputs, 1..64 workers and a positive per-file limit")
    paths = [Path(p).resolve() for p in paths]
    if len(set(paths)) != len(paths) or any(not p.is_file() for p in paths):
        raise ValueError("missing or repeated input path")
    started = time.perf_counter_ns()
    files = sorted(((p, file_sha256(p)) for p in paths), key=lambda x: (x[0].name, x[1]))
    inputs = [{"name": p.name, "sha256": digest} for p, digest in files]
    if len(set(item["name"] for item in inputs)) != len(inputs):
        raise ValueError("input filenames must be unique to preserve manifest identity")
    jobs = [(str(p), fmt, limit) for p, _ in files]
    if workers == 1:
        batches = [parse_file(job) for job in jobs]
    else:
        with ProcessPoolExecutor(max_workers=workers) as pool:
            batches = list(pool.map(parse_file, jobs))
    if any(file_sha256(p) != digest for p, digest in files):
        raise RuntimeError("input file changed during ingestion")
    scenarios, rejected = [], []
    for batch, bad in batches:
        scenarios.extend(batch)
        rejected.extend(bad)
    groups = {}
    for s in scenarios:
        groups.setdefault(s["scenario_id"], []).append(s)
    duplicates = {sid for sid, values in groups.items() if len(values) != 1}
    rejected.extend({"source": item["source"], "scenario_id": sid,
                     "reason": "duplicate_scenario_id", "detail": "scenario id appears more than once"}
                    for sid in sorted(duplicates) for item in groups[sid])
    scenarios = sorted((v[0] for sid, v in groups.items() if sid not in duplicates),
                       key=lambda s: s["scenario_id"])
    states = [{"scenario_id": s["scenario_id"], "track_id": track["id"], "object_type": track["type"],
               "time_index": i, "time_s": s["timestamps"][i], "valid": int(position is not None),
               "x": position[0] if position else None, "y": position[1] if position else None}
              for s in scenarios for track in s["tracks"] for i, position in enumerate(track["states"])]
    rejected.sort(key=lambda r: (r["source"], str(r["scenario_id"]), r["reason"], r["detail"]))
    ingested_ns = time.perf_counter_ns() - started
    eval_started = time.perf_counter_ns()
    errors, members, excluded = [], [], []
    for scenario in scenarios:
        e, m, x = evaluate(scenario)
        errors.extend(e)
        members.extend(m)
        excluded.extend(x)
    errors.sort(key=lambda x: (x["scenario_id"], x["track_id"], x["horizon_s"], x["baseline"]))
    members.sort(key=lambda x: (x["scenario_id"], x["track_id"], x["horizon_s"], x["baseline"], x["slice"]))
    excluded.sort(key=lambda x: (x["scenario_id"], x["track_id"], x.get("horizon_s", -1), x["reason"]))
    lookup = {(e["scenario_id"], e["track_id"], e["horizon_s"], e["baseline"]): e["error_m"]
              for e in errors}
    slices = {}
    for m in members:
        key = (m["slice"], m["horizon_s"], m["baseline"])
        slices.setdefault(key, []).append(lookup[(m["scenario_id"], m["track_id"],
                                                    m["horizon_s"], m["baseline"])])
    from .core import SLICES, HORIZONS_S, BASELINES
    summary = [{"slice": tag, "horizon_s": h, "baseline": baseline, "count": len(values),
                "mean_displacement_error_m": statistics.fmean(values) if values else None}
               for tag in SLICES for h in HORIZONS_S for baseline in BASELINES
               for values in (slices.get((tag, h, baseline), []),)]
    evaluated_ns = time.perf_counter_ns() - eval_started
    canonical = b"".join(encoded({"table": table, "row": row})
                         for table, records in (("scenarios", [{"scenario_id": s["scenario_id"],
                                                                "track_count": len(s["tracks"]),
                                                                "current_time_s": s["timestamps"][s["current"]]}
                                                               for s in scenarios]),
                                                ("states", states),
                                                ("rejected", rejected), ("exclusions", excluded),
                                                ("errors", errors), ("memberships", members),
                                                ("slice_results", summary)) for row in records)
    canonical_sha = hashlib.sha256(canonical).hexdigest()
    manifest = {"schema_version": 2, "pipeline_version": VERSION, "input_format": fmt,
                "max_scenarios_per_file": limit, "inputs": inputs, "canonical_sha256": canonical_sha,
                "accepted_scenarios": len(scenarios), "accepted_tracks": sum(len(s["tracks"]) for s in scenarios),
                "state_rows": len(states),
                "rejected_scenarios": len(rejected),
                "track_exclusions": len(excluded), "forecast_rows": len(errors)}
    run_id = hashlib.sha256(encoded(manifest)).hexdigest()[:20]
    materialization_started = time.perf_counter_ns()
    out = Path(out).resolve()
    out.mkdir(parents=True, exist_ok=True)
    runs = out / "runs"
    runs.mkdir(exist_ok=True)
    stage = Path(tempfile.mkdtemp(prefix=".stage-", dir=out))
    destination = runs / run_id
    try:
        (stage / "canonical.jsonl").write_bytes(canonical)
        (stage / "manifest.json").write_bytes(encoded(manifest))
        (stage / "summary.json").write_bytes(encoded({"slices": summary, "rejected": rejected,
                                                       "excluded": excluded}))
        _database(stage / "results.sqlite", inputs, scenarios, states, rejected, excluded, errors, members, summary)
        if fail_after == "staged":
            raise RuntimeError("injected interruption before publishing")
        if destination.exists():
            if ((destination / "canonical.jsonl").read_bytes() != canonical or
                    (destination / "manifest.json").read_bytes() != encoded(manifest)):
                raise RuntimeError("existing run differs from canonical output")
        else:
            os.replace(stage, destination)
        pointer = out / ".CURRENT.tmp"
        pointer.write_text(run_id + "\n")
        os.replace(pointer, out / "CURRENT")
    finally:
        if stage.exists():
            shutil.rmtree(stage)
    return {"run_id": run_id, "path": str(destination), "manifest": manifest,
            "rejected_preview": rejected[:5], "exclusion_preview": excluded[:5],
            "ingestion_seconds": ingested_ns / 1e9, "evaluation_seconds": evaluated_ns / 1e9,
            "materialization_seconds": (time.perf_counter_ns() - materialization_started) / 1e9,
            "end_to_end_seconds": (time.perf_counter_ns() - started) / 1e9,
            "slices": summary}
