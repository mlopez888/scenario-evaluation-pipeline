# Private three-shard smoke reproduction

This reproduces a local smoke run on Waymo Open Motion Dataset v1.3.1
validation Scenario-proto TFRecord shards `00000`, `00007`, and `00008`, using
the first 20 records from each. First-20-per-shard selection is a convenience
sample, not representative sampling. Obtain the shards under the dataset terms
and keep them and every generated output outside this repository.

Set the three paths to your private local copies and choose an output directory
outside Git:

```sh
SHARD_00000="/private/path/to/uncompressed_scenario_validation_validation.tfrecord-00000-of-00150"
SHARD_00007="/private/path/to/uncompressed_scenario_validation_validation.tfrecord-00007-of-00150"
SHARD_00008="/private/path/to/uncompressed_scenario_validation_validation.tfrecord-00008-of-00150"
OUT_ONE="/private/tmp/scenario-multishard-one"
OUT_THREE="/private/tmp/scenario-multishard-three"
```

Run once in ascending shard order with one worker, then in reversed order with
three workers:

```sh
python3 -m scenario_eval run "$SHARD_00000" "$SHARD_00007" "$SHARD_00008" \
  --format waymo-tfrecord --max-scenarios-per-file 20 --workers 1 --out "$OUT_ONE"
python3 -m scenario_eval run "$SHARD_00008" "$SHARD_00007" "$SHARD_00000" \
  --format waymo-tfrecord --max-scenarios-per-file 20 --workers 3 --out "$OUT_THREE"
python3 -m scenario_eval compare "$OUT_ONE" "$OUT_THREE"
```

The measured smoke result was 60 accepted scenarios, 0 rejected scenarios,
3,464 tracks, 315,224 state rows, 5,620 baseline-specific forecast rows, and
2,342 exclusion rows. Exclusion rows can be per-track or per-track/horizon;
they are not counts of distinct tracks. Both runs had run ID
`0e54cf75f9f3bba28ed1` and canonical SHA-256
`100be77d000eabdf9a7922f531a70858820e044635e07bd1bfcefc90ce1f69ee`.
Reversing input order and changing from one to three workers established
canonical output equality for this run; it did not measure worker speedup.

The evaluator uses local multiprocessing. Its endpoint errors and slices are
custom metrics, not official Waymo metrics. The run used private source data;
keep shards, SQLite databases, canonical per-track records, and other generated
outputs outside Git. No comparison with Waymo's generated parser was performed.
