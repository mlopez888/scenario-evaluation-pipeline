# Three-shard first-100 results

This completed local run used the first 100 records from each of private Waymo
Open Motion Dataset v1.3.1 validation Scenario-proto shards 00000, 00007, and
00008. First-100-per-shard selection is a convenience sample, not representative
sampling. Shards and derived records remain outside Git.

The run accepted 300 scenarios and rejected 0, with 18,792 tracks, 1,710,072
state rows, 31,058 baseline-specific forecast rows, and 12,409 exclusion rows.
Exclusion rows may describe a track or a track/horizon pair; they are not a
count of distinct tracks. The run ID was `b38ed41ab3cd9102917c`; the exact
canonical SHA-256 was
`94cf3d93b45146648379095a10c2b25677b05140812d6b71359bd65a902d6b2b`.

Three one-worker runs were performed before three three-worker runs:

| Workers | Internal end-to-end samples (s) | Median (s) |
| ---: | --- | ---: |
| 1 | 82.115327166, 82.53167025, 82.009284917 | 82.115327166 |
| 3 | 41.547099416, 42.910825625, 43.2767375 | 42.910825625 |

The internal end-to-end timer runs inside `scenario_eval` and excludes Python
interpreter startup. Query medians were 33.39525 ms (one worker) and 32.346125
ms (three workers). Each query opened a read-only SQLite connection and fetched
the grouped `errors`/`memberships` join filtered to the `close_interaction`
slice, grouped by horizon and baseline, and ordered by those fields. Query
timing includes connection opening and fetching the result.

The primary three-repetition comparison grouped all one-worker runs before all
three-worker runs. An alternating check then changed run order:

| Order | Workers | External wall time (s) | Internal `run()` time (s) | Run ID | Canonical SHA-256 |
| ---: | ---: | ---: | ---: | --- | --- |
| 1 | 1 | 85.84 | 85.373847583 | `b38ed41ab3cd9102917c` | `94cf3d93b45146648379095a10c2b25677b05140812d6b71359bd65a902d6b2b` |
| 2 | 3 | 44.63 | 44.304092334 | `b38ed41ab3cd9102917c` | `94cf3d93b45146648379095a10c2b25677b05140812d6b71359bd65a902d6b2b` |
| 3 | 3 | 43.16 | 42.834549625 | `b38ed41ab3cd9102917c` | `94cf3d93b45146648379095a10c2b25677b05140812d6b71359bd65a902d6b2b` |
| 4 | 1 | 112.39 | 84.652719875 | `b38ed41ab3cd9102917c` | `94cf3d93b45146648379095a10c2b25677b05140812d6b71359bd65a902d6b2b` |

All four runs produced identical canonical output. The last external wall time
is much higher than its internal `run()` time; this discrepancy is recorded
without assigning a cause. The alternating order complements the grouped
primary comparison, but these observations do not support a precise full-process
speedup claim. The workload uses local multiprocessing and custom endpoint
metrics, not distributed processing or official Waymo metrics. Keep raw shards,
SQLite databases, and per-track or other derived records private and outside
Git.

## Reproduce this subset

Follow the [data-access instructions](../README.md#real-data-access-and-adapter)
to obtain the v1.3.1 validation Scenario-proto shards. The inputs used here
were shards 00000, 00007, and 00008, with SHA-256 hashes:

| Shard | SHA-256 |
| --- | --- |
| 00000 | `272260d9e724f429fd41ede3bbbb4776a6eb08aa419486317f6a2896205d3e18` |
| 00007 | `c017ab0a5f0f8d0396bcd238c1f54321198ede495060c488a897e12f30d50f78` |
| 00008 | `2d42c0751ba13fc60ee5b69288876a117f9e055db877332c25a8e87af2737daf` |

Set these paths to private local copies and keep the outputs outside the Git
checkout:

```sh
SHARD_00000="/private/path/to/uncompressed_scenario_validation_validation.tfrecord-00000-of-00150"
SHARD_00007="/private/path/to/uncompressed_scenario_validation_validation.tfrecord-00007-of-00150"
SHARD_00008="/private/path/to/uncompressed_scenario_validation_validation.tfrecord-00008-of-00150"
OUT_ONE="/private/tmp/multishard-first-100-one"
OUT_THREE="/private/tmp/multishard-first-100-three"

python3 -m scenario_eval benchmark "$SHARD_00000" "$SHARD_00007" "$SHARD_00008" \
  --format waymo-tfrecord --max-scenarios-per-file 100 --workers 1 \
  --repetitions 3 --out "$OUT_ONE"
python3 -m scenario_eval benchmark "$SHARD_00000" "$SHARD_00007" "$SHARD_00008" \
  --format waymo-tfrecord --max-scenarios-per-file 100 --workers 3 \
  --repetitions 3 --out "$OUT_THREE"
```

The measured run order was three one-worker repetitions followed by three
three-worker repetitions. Compare canonical output with
`python3 -m scenario_eval compare "$OUT_ONE" "$OUT_THREE"`. First-100 selection
is a convenience sample, not representative sampling. See the separate
[first-20 three-shard smoke guide](multishard-guide.md) for that reproduction.
