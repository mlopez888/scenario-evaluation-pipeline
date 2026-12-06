# Exploratory single-shard scale study

The original measurements used frozen `main` at `468e23e`; the integrated benchmark output was measured afterward. The integrated `timings.json` does not record a source commit, so this report identifies it by its supplied output directory rather than asserting a code revision. Both use fixed first-N prefixes of **one** Waymo Open Motion Dataset v1.3.1 validation TFRecord shard. This is not a representative or multi-shard sample, and no worker-count speedup is inferred. The integrated report is a measured rerun, not a projection.

Input: `uncompressed_scenario_validation_validation.tfrecord-00000-of-00150` (262,636,608 bytes), SHA-256 `272260d9e724f429fd41ede3bbbb4776a6eb08aa419486317f6a2896205d3e18`. Both reports identify macOS 15.0.1, arm64, Python 3.14.2, and one worker. Each N had one warmup followed by five measured repetitions. Each report's repetitions for a given N produced the same manifest and run ID. The original and integrated machine-readable reports and pipeline outputs are under `/private/tmp/scenario-scale-study` and `/private/tmp/scenario-scale-study-integrated`, respectively, outside Git. Peak memory was not measured reliably; no peak figure is claimed.

Run again with:

```sh
python3 scripts/benchmark_scale.py /path/to/private/shard \
  --output /private/tmp/scenario-scale-study --limits 20 100 200
```

The ingestion timer starts before the first full-file SHA-256 pass and ends after the second full-file integrity hash, first-N parsing/validation, duplicate handling, sorting, and in-memory state-row construction. It cannot separate hashing from parsing; both passes read the entire 262 MB shard even at N=20. Evaluation includes baselines, slicing, sorting, and summary computation. The materialization timer starts **after** canonical JSON encoding, canonical hashing, manifest creation, and run-ID calculation. It includes writing those already encoded records, SQLite creation/inserts, and publication, so it is not a SQLite-only timer. The pipeline's internal end-to-end timer starts inside `run`; the reported full process timer is external to the Python subprocess and includes interpreter startup. Canonical encoding and other work between phase timers explain why the three phase spans do not sum to either total. SQL time includes connection open and query execution after each run and is outside full process time. Units below are seconds except SQL milliseconds; vectors are the five measured repetitions in execution order.

## Frozen-main measurements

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

## Integrated-branch results and comparison

The integrated report used the same input hash and selection. For N=20, 100, and 200, respectively, it accepted 20, 100, and 200 scenarios with zero rejections; track counts were 1,135, 6,808, and 12,811; state rows were 103,285, 619,528, and 1,165,801; and forecast rows were 1,752, 11,032, and 21,896. Exclusions by missing history / missing future truth / nonvehicle were 528 / 198 / 70, 2,797 / 1,046 / 730, and 4,996 / 1,816 / 1,433. These counts match frozen `main` exactly.

| N | Run ID | Canonical SHA-256 |
| ---: | --- | --- |
| 20 | `7c44050db92081ff31ba` | `1575df8bb574dd9b4aae000e0240c5e1f3c5514b6e117639b8a3baf779045d79` |
| 100 | `9d105be972710906b91b` | `cea39037819276925ff3daf1d52a99a8a148e39547077ae6821fbfa3405df267` |
| 200 | `cb3b34e1fdffc8c5819b` | `fd1926e458e16c4f1de7e310bc02fb2f69c5ed185cc2950766fb65be960c0a56` |

Each integrated run ID and canonical hash matches its frozen-main counterpart. The representative SQL query below returned identical rows in both databases at every N, including the unrounded averages. The measured query results are:

| N | Horizon | Rows per baseline | Average error: constant position / constant velocity (m) |
| ---: | ---: | ---: | ---: |
| 20 | 1 s | 160 | 1.212001 / 0.133217 |
| 20 | 3 s | 116 | 3.673389 / 1.035981 |
| 100 | 1 s | 1,272 | 1.157457 / 0.118016 |
| 100 | 3 s | 1,049 | 3.454209 / 0.839688 |
| 200 | 1 s | 2,551 | 1.126698 / 0.112740 |
| 200 | 3 s | 2,211 | 3.296504 / 0.804647 |

Equality of these local artifacts establishes matching outputs for these prefixes; it does not establish coverage of other shards.

| N | Span | Five integrated samples | Median |
| ---: | --- | --- | ---: |
| 20 | Hashing/parsing (ingestion), s | 4.260262, 4.168612, 4.182350, 4.167655, 4.250952 | 4.182350 |
| 20 | Evaluation, s | 0.020070, 0.019964, 0.019955, 0.019941, 0.019742 | 0.019955 |
| 20 | SQLite/materialization, s | 0.430869, 0.390290, 0.424147, 0.413498, 0.402858 | 0.413498 |
| 20 | Full process, s | 5.525823, 5.403442, 5.418926, 5.411311, 5.459674 | 5.418926 |
| 20 | SQL query, ms | 3.668667, 1.348500, 3.724875, 1.313126, 3.578583 | 3.578583 |
| 100 | Hashing/parsing (ingestion), s | 22.232593, 21.668211, 21.609708, 21.594607, 21.687821 | 21.668211 |
| 100 | Evaluation, s | 0.131568, 0.158990, 0.129983, 0.129774, 0.130588 | 0.130588 |
| 100 | SQLite/materialization, s | 2.531076, 2.388682, 2.407757, 2.404140, 2.367220 | 2.404140 |
| 100 | Full process, s | 29.127821, 28.445186, 28.354451, 28.344171, 28.395514 | 28.395514 |
| 100 | SQL query, ms | 15.650917, 14.961583, 15.376542, 14.489792, 14.404084 | 14.961583 |
| 200 | Hashing/parsing (ingestion), s | 42.111393, 42.290859, 41.898369, 41.930161, 41.978053 | 41.978053 |
| 200 | Evaluation, s | 0.258267, 0.257471, 0.255478, 0.255740, 0.255964 | 0.255964 |
| 200 | SQLite/materialization, s | 4.652967, 4.605933, 4.636507, 4.540791, 5.235035 | 4.636507 |
| 200 | Full process, s | 54.928818, 55.085942, 54.694233, 54.692523, 57.279080 | 54.928818 |
| 200 | SQL query, ms | 23.971084, 25.319249, 25.519209, 24.622333, 25.956499 | 25.319249 |

Integrated full-process medians were 5.419, 28.396, and 54.929 s versus frozen-main 5.489, 29.235, and 56.009 s. Integrated SQL medians were 3.579, 14.962, and 25.319 ms versus 3.789, 14.308, and 24.791 ms. The samples overlap and individual spans move in both directions; these observations do not isolate implementation effects from machine state, filesystem cache, scheduling, or query-cache variation. In particular, the 200-record integrated fifth materialization/process sample is higher than its other four samples. No speedup or regression is inferred from these exploratory runs.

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
