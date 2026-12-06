# Scenario Evaluation Pipeline

A local evaluation pipeline for driving-like trajectories. It ingests synthetic fixtures and private Waymo Scenario-proto shards, validates tracks and timestamps, writes queryable SQLite tables, scores custom constant-position and constant-velocity endpoint errors at 1 s and 3 s, and checks canonical output across input order, worker counts, and retries. Real-data results are limited to the measured convenience samples described below.

![Synthetic fixture_turn vehicle v1 x/y plot: solid blue observed positions end at the current prediction point; dashed gray positions are held-out future truth. A magenta ring marks both constant-position endpoints, orange and red triangles mark constant-velocity endpoints at 1 s and 3 s, and green diamonds mark the matching truth points.](docs/figures/forecast-boundary.svg)

*Fixture-only endpoint evaluation for one vehicle. Lines connect observed or held-out states; the baselines predict endpoint positions, not full future trajectories.* Regenerate with `python3 scripts/render_forecast_boundary.py` and verify with `python3 scripts/render_forecast_boundary.py --check`.

It complements [Dispatch Replay Lab](https://github.com/mlopez888/dispatch-replay-lab) (dispatch policy simulation) and [Robot Dynamics Validation Lab](https://github.com/mlopez888/robot-dynamics-validation) (dynamics validation) by emphasizing external scenario ingestion, SQL-backed evaluation, and reproducible outputs. It is local multiprocessing, not a distributed system.

The [CI workflow](.github/workflows/ci.yml) runs the fixture suite on pushes and pull requests.

## Run without any dataset access

Requires Python 3.10+; fixture ingestion and all tests use only the standard library. From this directory:

```sh
python3 -m unittest discover -s tests -v
python3 -m scenario_eval run fixtures/synthetic_scenarios.json --out results/local --workers 2
python3 -m scenario_eval query --out results/local --slice all
python3 -m scenario_eval benchmark fixtures/synthetic_scenarios.json --out results/local --workers 2 --repetitions 5
```

`results/local/CURRENT` points at an immutable `runs/<run_id>/` containing `results.sqlite`, `manifest.json`, `canonical.jsonl`, and `summary.json`. The tracked fixture is explicitly synthetic; its numbers do not measure prediction performance on real roads.

Try the same input with a different worker count and compare the outputs:

```sh
python3 -m scenario_eval run fixtures/synthetic_scenarios.json --out results/second --workers 1
python3 -m scenario_eval compare results/local results/second
```

The comparison checks sorted, schema-aware canonical records exactly by default. A finite absolute `--tolerance` is available for explicitly reported cross-environment numerical comparisons; nonnumeric records still must match. The input manifest records shard filenames and SHA-256 hashes, so changed source bytes remain visible even if normalized results are equivalent.

## Real-data access and adapter

The intended real source is the [Waymo Open Motion Dataset v1.3.1](https://waymo.com/open/download/) in **Scenario-proto TFRecord**, from the **training or validation** split. Waymo describes each scenario's tracks and timestamps, the prediction-time `current_time_index`, and future labels in its [Motion format guide](https://waymo.com/open/data/motion/) and [Scenario proto](https://github.com/waymo-research/waymo-open-dataset/blob/master/src/waymo_open_dataset/protos/scenario.proto). Test-split future states are hidden and cannot support this evaluation.

Waymo's [dataset terms](https://waymo.com/open/terms/) specify noncommercial use and an attribution form for work made using its data. The terms offer this citation:

```bibtex
@misc{waymo_open_dataset,
  title={Waymo Open Dataset: An autonomous driving dataset},
  website={\url{https://www.waymo.com/open}},
  year={2019-2025}
}
```

1. Visit [Waymo Open Dataset](https://waymo.com/open/), select **Access Waymo Open Dataset**, sign in, read and accept the [dataset terms](https://waymo.com/open/terms/) if you agree.
2. From Motion Dataset **v1.3.1**, download **one training or validation Scenario-proto TFRecord shard** to a private directory outside this repo. Do not select the `tf.Example` format. Note its exact version, split, filename and SHA-256 hash in your private experiment notes.
3. From this project directory, run the selected shard. The adapter checks TFRecord CRC32C and decodes only the published Scenario fields it needs (scenario ID, timestamps, current index, track IDs/types, and valid x/y); no TensorFlow or Waymo Python package is required for this narrow read path:

```sh
python3 -m scenario_eval run /private/path/to/your-shard.tfrecord --format waymo-tfrecord --max-scenarios-per-file 20 --out "$HOME/waymo-data/pipeline-output"
python3 -m scenario_eval query --out "$HOME/waymo-data/pipeline-output" --slice turn
```

The TFRecord adapter has passed synthetic binary fixtures and parsed private real validation subsets. A comparison with Waymo’s generated parser has not been performed. Its narrow Protocol Buffers decoder follows the linked official field definitions, skips unrelated fields, and rejects unexpected types for fields it uses; it is not a replacement for Waymo's full generated parser. First-N records are convenience samples, not representative random samples. Do not publish raw shards, queryable databases, canonical track records, or extracts from the dataset without checking the agreement and sharing scope. The code and synthetic fixture can be shared separately; this project does not claim Waymo affiliation or an official benchmark result.

The observed local subset and its limits are recorded in [results](docs/results.md). This is an independent project, not an official Waymo benchmark or a Waymo-affiliated project.

The [single-shard scale study](docs/scale-study.md) measured the first 200 records of one private validation shard: 200 accepted scenarios, 12,811 tracks, and 21,896 baseline-specific forecast rows. The integrated run's five-run median was 54.929 s for the full process, and its canonical outputs matched the frozen-`main` run. These exploratory measurements do not establish representative throughput or an official Waymo metric; the shard and per-track outputs remain private.

A separate [three-shard smoke reproduction guide](docs/multishard-guide.md) covers the first 20 records from private validation shards 00000, 00007, and 00008. It records 60 accepted scenarios, 3,464 tracks, 315,224 state rows, and exact canonical equality when input order and worker count changed. This checked output reproducibility for that run; it did not measure worker speedup.

The completed [three-shard first-100 results](docs/multishard-results.md) record the 300-scenario canonical output, a grouped one-worker/three-worker timing comparison, and a four-run alternating-order check. The observed timings do not establish a precise full-process speedup.

The [CRC32C ingestion profile](docs/ingestion-performance.md) compares repeated one-worker runs of the same first-100-per-shard subset before and after the CRC32C optimization. It reports an observed local reduction with identical canonical output, not a general throughput or three-worker speedup claim.

![Dot plots of baseline and optimized ingestion and internal run times](docs/figures/ingestion-performance.svg)

*Three local runs per version on the first 100 records from each of three private shards; the internal timer excludes Python startup. See the [ingestion profile](docs/ingestion-performance.md) for exact values and limits.*

## Design and outputs

See [design](docs/design.md) for the time boundary, slice and eligibility definitions, tables, and retry semantics. The [staged roadmap](docs/roadmap.md) records completed and pending work. [Results and gaps](docs/results.md) separates measured fixture results from the limited local real-data measurements. The canonical JSONL contains all accepted track states, including held-out future truth, plus eligibility and evaluation tables. Keep output directories private for real inputs.

Run the example SQL query directly if you have the SQLite CLI:

```sh
sqlite3 results/local/runs/$(cat results/local/CURRENT)/results.sqlite "SELECT slice, horizon_s, baseline, count, mean_displacement_error_m FROM slice_results ORDER BY slice, horizon_s, baseline;"
```

`mean_displacement_error_m` is this project's mean **endpoint** position error for eligible vehicles at an approximately 1 s or 3 s future sample. Actual elapsed time is stored per forecast. It is not a verified Waymo challenge metric, a full-trajectory ADE, or evidence of on-road driving quality.

## Reproduce the measured private subset

With the licensed v1.3.1 validation Scenario-proto shard in a private directory, run:

```sh
python3 -m unittest discover -s tests -v
python3 -m scenario_eval benchmark /private/path/to/uncompressed_scenario_validation_validation.tfrecord-00000-of-00150 --format waymo-tfrecord --max-scenarios-per-file 20 --workers 2 --repetitions 3 --out /private/path/to/output
python3 -m scenario_eval query --out /private/path/to/output --slice all
```

Keep the output path outside this repository. Check the input SHA-256 against [results](docs/results.md) before comparing values. The first 20 records are a fixed convenience sample; they do not measure population performance.
