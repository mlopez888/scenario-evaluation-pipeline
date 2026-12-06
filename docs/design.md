# Data and evaluation contract

## Small local scope

The synthetic JSON fixture and optional Waymo Scenario-proto TFRecord adapter yield the same normalized schema: unique scenario ID, strictly increasing finite timestamps, `current_time_index`, unique track IDs and object types, and state samples with a validity flag and finite x/y for valid samples. A malformed scenario in a readable file is rejected with a reason; syntactically invalid JSON or corruption in a *selected* TFRecord record aborts the entire run before publication, even when another input file is valid. A malformed decoded scenario is rejected individually, so valid scenarios from its file can still be published. Records after the per-file limit are not decoded or CRC-checked. Duplicate scenario IDs across files exclude every copy. Inputs are SHA-256 checked again after parsing so files changed during processing cannot silently use the wrong manifest. This prototype limits ingestion to the first `--max-scenarios-per-file` records of each listed file; selection is deliberately deterministic and **not** representative sampling.

The baseline uses only vehicle positions at `current_time_index` and the immediately preceding time step. Constant position holds the current x/y; constant velocity extrapolates `(position_current - position_previous) / (time_current - time_previous)`. Baselines never read provided future velocity or future state. For each nominal 1 s or 3 s horizon, scoring selects the unique nearest future timestamp if its distance from the target is strictly less than half the smaller adjacent sample interval, capped at 50 ms. A tie, gap, or missing target state is excluded. The selected actual elapsed time is stored in `errors.elapsed_s` and is used for constant-velocity extrapolation. Nominal horizon groups can thus contain slightly different elapsed times; compare their errors as approximate-horizon results and inspect the elapsed-time range. This is not interpolation. Future validity affects **which results can be scored**, but cannot affect slice assignment or forecast inputs. Exclusions record missing history, missing future truth, missing future timestamp, nonvehicles, or nonfinite forecast.

Past-only slices are computed at the current time, regardless of target availability:

| Slice | Definition |
| --- | --- |
| `all` | Every history-eligible vehicle. |
| `turn` | Its last two history displacement vectors exceed 0.1 m each and differ in direction by at least 0.2 rad. |
| `dense` | At least three other valid vehicles within a **strictly** 20 m center-distance radius at current time. |
| `close_interaction` | Another valid vehicle within a **strictly** 5 m center-distance radius at current time; a geometric proxy, not a collision label. |

Slices overlap. Each result's `count` is the number of scored **vehicle-track and scenario pairs** at that horizon for that baseline. Per-slice error is the arithmetic mean of Euclidean 2D endpoint position error in meters. These custom slices and metrics are **not** official Waymo protocols. They omit maps, traffic signals, actor headings, scenario overlap de-duplication, and long-tail weighting.

## Query and output model

`results.sqlite` has `inputs`, `scenarios`, `states`, `rejected`, `exclusions`, `errors`, `memberships`, and `slice_results`. Every accepted track's time, validity, object type, and optional x/y appears in `states`; `errors` stores actual elapsed time, predicted and future-truth endpoint x/y, and distance. `slice_results` includes all slice/horizon/baseline cells; empty cells have count zero and NULL mean. Input SHA-256s and per-file limit are in `manifest.json`. Example SQL:

```sql
SELECT e.scenario_id, e.track_id, m.slice, e.horizon_s, e.baseline, e.error_m
FROM errors AS e JOIN memberships AS m
  USING (scenario_id, track_id, horizon_s, baseline)
WHERE m.slice = 'close_interaction'
ORDER BY e.scenario_id, e.track_id, e.horizon_s, e.baseline;
```

Data are sorted by stable scenario and track IDs. The hash in `manifest.json` covers `canonical.jsonl`, including accepted states, exclusions, forecasts, and per-slice results; it excludes runtime and worker count. Input file hashes are separately included in the run ID so provenance changes remain visible. Exact canonical equality is required across runs on the **same environment**. `compare --tolerance X` permits an absolute numeric difference up to X for eligible floating-point fields across environments; `time_s` and `current_time_s` must still match exactly, as must record schema, IDs, and categorical values. It prints the largest permitted numeric difference.

One run writes a new staging directory and publishes an immutable run directory, then atomically replaces the `CURRENT` pointer. A simulated interruption just before publication leaves `CURRENT` unchanged. Repeating an input recreates and verifies the canonical records; an existing run with different manifest or canonical bytes raises an error. Processing restarts on retry, rather than checkpointing individual records. A single writer per output directory is assumed; concurrent writers and crashes during operating-system writeback are outside this local prototype.

## Benchmark definition

`benchmark` reruns hashing (including a post-parse consistency check), parsing and validation, including the cost of process creation (ingestion timer); separately times computing forecasts and slices (evaluation timer); times SQLite build and publishing (materialization timer); and measures a read-only `errors`/`memberships` join filtered to close interactions, including opening the SQLite connection (query timer). It prints all samples and medians, plus elapsed time measured inside `run`; that internal timer excludes interpreter startup. Ingestion throughput is accepted scenarios divided by ingestion time and excludes SQLite materialization; end-to-end time includes it. This tiny fixture cannot establish real-shard performance. Record Python version, CPU, exact input shard hash, sample count, workers, and full samples before interpreting real-data numbers.
