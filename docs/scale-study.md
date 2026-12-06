# Exploratory single-shard scale study

Measured on the frozen `main` implementation at `468e23e`, in the `validation/scale` worktree. These are fixed first-N prefixes of **one** Waymo Open Motion Dataset v1.3.1 validation TFRecord shard, not a representative or multi-shard sample. No worker-count speedup is inferred. Agent A or B may change the implementation; **final published timings require a rerun on the integrated version**.

Input: `uncompressed_scenario_validation_validation.tfrecord-00000-of-00150` (262,636,608 bytes), SHA-256 `272260d9e724f429fd41ede3bbbb4776a6eb08aa419486317f6a2896205d3e18`. Machine: macOS 15.0.1, arm64; Python 3.14.2. One worker. Each N had one warmup followed by five measured repetitions. All repetitions for a given N produced the same manifest and run ID. Pipeline outputs and the machine-readable `timings.json` are under `/private/tmp/scenario-scale-study`, outside Git. Peak memory was not measured reliably; no peak figure is claimed.

Run again with:

```sh
python3 scripts/benchmark_scale.py /path/to/private/shard \
  --output /private/tmp/scenario-scale-study --limits 20 100 200
```

The ingestion span includes full-file SHA-256 checks and first-N parsing/validation. It is **not** a parse-only timer, and hashing reads the entire 262 MB shard even at N=20. Evaluation includes baselines, slicing, and summary computation. Materialization includes canonical serialization, SQLite creation/inserts, and publication; it is not a SQLite-only timer. Full process time is measured outside the Python subprocess and includes interpreter startup. The phase spans do not sum to full process time because the pipeline also builds state rows and canonical records outside those spans. SQL time includes connection open and query execution. Units below are seconds except SQL milliseconds; vectors are the five measured repetitions in execution order.

| First N | Accepted / rejected | Tracks | State rows | Forecast rows | Exclusions: history / future / nonvehicle | Full process median (range) |
| ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 20 | 20 / 0 | 1,135 | 103,285 | 1,752 | 528 / 198 / 70 | 5.489 (5.438–6.053) s |
| 100 | 100 / 0 | 6,808 | 619,528 | 11,032 | 2,797 / 1,046 / 730 | 29.235 (28.656–29.260) s |
| 200 | 200 / 0 | 12,811 | 1,165,801 | 21,896 | 4,996 / 1,816 / 1,433 | 56.009 (55.309–57.987) s |

An exclusion row can refer to a track or a track/horizon pair, so exclusion totals are not counts of distinct tracks. Forecast rows are baseline-specific eligible predictions (two baselines per eligible track/horizon pair).

| N | Span | Five measured samples | Median |
| ---: | --- | --- | ---: |
| 20 | Hashing/parsing (ingestion), s | 4.445529, 4.170283, 4.160896, 4.596095, 4.252599 | 4.252599 |
| 20 | Evaluation, s | 0.021104, 0.020027, 0.019897, 0.021344, 0.020017 | 0.020027 |
| 20 | SQLite/materialization, s | 0.436554, 0.435915, 0.416517, 0.414322, 0.388266 | 0.416517 |
| 20 | Full process, s | 5.722976, 5.464062, 5.437514, 6.053400, 5.489248 | 5.489248 |
| 20 | SQL query, ms | 4.016374, 1.410833, 3.788916, 3.619666, 3.904084 | 3.788916 |
| 100 | Hashing/parsing (ingestion), s | 22.195781, 21.802581, 22.213772, 22.415827, 21.756026 | 22.195781 |
| 100 | Evaluation, s | 0.130487, 0.131639, 0.135541, 0.131027, 0.137023 | 0.131639 |
| 100 | SQLite/materialization, s | 2.537519, 2.460556, 2.586086, 2.470526, 2.406430 | 2.470526 |
| 100 | Full process, s | 29.260197, 28.884511, 29.235492, 29.238793, 28.655754 | 29.235492 |
| 100 | SQL query, ms | 13.173375, 14.681167, 13.376083, 14.695625, 14.307792 | 14.307792 |
| 200 | Hashing/parsing (ingestion), s | 42.770619, 42.523877, 42.865961, 44.040131, 43.940751 | 42.865961 |
| 200 | Evaluation, s | 0.257348, 0.283058, 0.257419, 0.257128, 0.267670 | 0.257419 |
| 200 | SQLite/materialization, s | 4.902681, 4.599820, 4.683732, 4.856714, 4.789854 | 4.789854 |
| 200 | Full process, s | 56.009061, 55.309392, 55.782630, 57.545728, 57.987097 | 56.009061 |
| 200 | SQL query, ms | 24.394709, 23.845875, 24.839000, 25.322083, 24.790625 | 24.790625 |

Representative read-only SQL query, with parameter `close_interaction`:

```sql
SELECT e.horizon_s, e.baseline, COUNT(*), AVG(e.error_m)
FROM errors AS e
JOIN memberships AS m USING (scenario_id, track_id, horizon_s, baseline)
WHERE m.slice = ?
GROUP BY e.horizon_s, e.baseline
ORDER BY e.horizon_s, e.baseline;
```

These measurements cover only this one shard and current machine. They support observed local costs and variability, not a projected multi-shard throughput claim. Raw data, SQLite databases, canonical records, and per-track outputs remain outside Git. This software was made using the Waymo Open Dataset, provided by Waymo LLC under the [Waymo Dataset License Agreement for Non-Commercial Use](https://waymo.com/open/terms/); access and use are governed by those terms. These custom endpoint errors are not official Waymo challenge metrics.
