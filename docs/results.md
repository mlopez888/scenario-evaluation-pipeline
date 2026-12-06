# Measured fixture results and limited local real-data results

The checked-in sample is **synthetic** and deliberately tiny. The fixture measurements below were recorded for the original 0.1.0 contract; schema and canonical hashes change under 0.2.0. With Python 3.12.16, `python3 -m unittest discover -s tests -v` passed eight tests in this workspace. A local run with two workers accepted two fixture scenarios and eight tracks (328 state rows), rejected one malformed scenario with duplicate timestamps, and produced 22 vehicle/horizon/baseline forecast rows. Tests separately checked missing history/future states, duplicate IDs and scenarios, malformed JSON or tracks, CRC/truncated records, changed future truth, input and worker order, retry and interruption.

Five fixture-only benchmark repetitions with two workers in this workspace produced the following. The measured SQL query joins `errors` and `memberships`, filters to `close_interaction`, and groups by horizon and baseline; query time includes opening the SQLite connection.

| Fixture measure | Observed value |
| --- | ---: |
| Accepted scenarios / tracks / state rows | 2 / 8 / 328 |
| Rejected scenarios / forecast rows | 1 / 22 |
| Median ingestion (hashing, parsing, process creation) | 0.009585 s |
| Approximate fixture ingestion throughput | 209 accepted scenarios/s |
| Median evaluation (baselines and slicing) | 0.000197 s |
| Median materialization (SQLite and publish) | 0.024036 s |
| Median end-to-end process time | 0.036032 s |
| Median read-only join query | 0.251 ms |

Ingestion samples (s): `0.014547, 0.009585, 0.008551, 0.010519, 0.008022`; evaluation samples (s): `0.000302, 0.000194, 0.000196, 0.000197, 0.000233`; materialization samples (s): `0.024522, 0.023809, 0.021997, 0.025563, 0.024036`; complete run samples (s): `0.041923, 0.036032, 0.032681, 0.038356, 0.034293`; SQL query samples (ms): `0.890, 0.251, 0.243, 0.243, 0.254`. All five repetitions had the same run ID. A separate one-worker versus two-worker comparison reported exact canonical equality with SHA-256 `8646aad535edebf565cc17148a0c565d6d2f260b295221a57d2cac7eac97f426`.

For the `turn` slice at 1 s, this hand-authored fixture produced one eligible vehicle with constant-position error **5.745 m** and constant-velocity error **2.20 m**. These are synthetic demonstration results; this small workload is dominated by startup and does not predict real-shard speed. The ingestion timer excludes SQLite materialization, which is reported separately; the full process time includes all pipeline phases.

## Real-data results

The independent local run used Waymo Open Motion Dataset v1.3.1, validation split, Scenario-proto TFRecord `uncompressed_scenario_validation_validation.tfrecord-00000-of-00150`, SHA-256 `272260d9e724f429fd41ede3bbbb4776a6eb08aa419486317f6a2896205d3e18`. Selection was the first 20 records of this one shard, with two workers. The machine ran macOS 15.0.1 on arm64 and Python 3.14.2. This is a convenience subset, not a representative sample. The Waymo generated parser is unavailable here, so an official-parser comparison remains open. These custom endpoint errors are not official Waymo challenge metrics; this project is not affiliated with Waymo.

The initial five-scenario run produced zero forecasts because every nominal target missed the former one-microsecond requirement. All five scenarios had 91 time steps and `current_time_index = 10`; nearest 1 s and 3 s samples differed by 20–600 microseconds. A unique nearest sample within half a local step and at most 50 ms is now selected. Its actual elapsed time is recorded and used by constant velocity. The fixed five-scenario run accepted 5 scenarios and 305 tracks, produced 500 forecast rows, and excluded 144 vehicles for missing current or previous history, 56 vehicle/horizon pairs for missing future truth, and 8 nonvehicles. Of those 144 missing-history vehicles, 141 had invalid current states and 143 had invalid previous states, with 140 invalid at both steps. The selected elapsed ranges were 0.99972–1.00006 s and 2.9994–3.00003 s.

For the fixed 20-scenario subset: 20 scenarios, 1,135 tracks, 103,285 state rows, zero rejected scenarios, and 1,752 forecast rows (two baselines per eligible vehicle/horizon pair). Exclusions were 528 missing-history vehicles, 198 missing-future-truth vehicle/horizon pairs, and 70 nonvehicles. Selected elapsed ranges were 0.99912–1.00019 s and 2.99772–3.00049 s. All slice/horizon/baseline cells, including empty ones, appear in `slice_results` with counts. Forecast counts for the two baselines are identical by construction.

Three benchmark repetitions used run ID `7c44050db92081ff31ba` and canonical SHA-256 `1575df8bb574dd9b4aae000e0240c5e1f3c5514b6e117639b8a3baf779045d79` each time. Ingestion samples (s): `4.370786333, 4.284004208, 4.416280875` (median 4.370786333); evaluation: `0.01866975, 0.018503542, 0.018608792` (median 0.018608792); materialization: `0.437595625, 0.448958584, 0.449535083` (median 0.448958584); end-to-end: `5.48177075, 5.405131958, 5.585367459` (median 5.48177075). The read-only close-interaction SQL join, including connection open, took `1.238083, 1.249042, 3.927792` ms (median 1.249042). End-to-end time includes work outside the three phase timers.

This report contains only summary counts and aggregate timings. Raw shards, SQLite files, and canonical records remain private. [Waymo's terms](https://waymo.com/open/terms/) require attribution and restrict sharing of dataset copies and modifications; do not publish private outputs. This software was made using the Waymo Open Dataset, provided by Waymo LLC under the Waymo Dataset License Agreement for Non-Commercial Use, available at that link, and access and use are governed by those terms.

A one-worker run, the two-worker benchmark, and a two-worker retry after an injected pre-publication interruption had identical canonical SHA-256 `1575df8bb574dd9b4aae000e0240c5e1f3c5514b6e117639b8a3baf779045d79`. The interruption left `CURRENT` at the previous run. For an input-order check, the first 20 records were re-framed into two private temporary TFRecord files of 10 records each. The two file orders with one and two workers matched each other and the original one-shard subset exactly at canonical SHA-256 `1575df8bb574dd9b4aae000e0240c5e1f3c5514b6e117639b8a3baf779045d79`. The split files and all per-record outputs remain outside the repository; their manifest/run IDs differ because source files differ. Exact comparison applies to this same environment; cross-environment numerical comparison requires a stated absolute tolerance.
