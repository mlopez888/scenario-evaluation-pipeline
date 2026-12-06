# CRC32C ingestion profile

On the same local workload—one worker and the first 100 records from each of
validation shards 00000, 00007, and 00008 (300 scenarios, 18,792 tracks, and
31,058 baseline-specific forecast rows)—the optimized version had lower
ingestion and internal end-to-end times. The sample is a convenience subset,
not representative of other shards or machines.

| Measure | Baseline samples (s) | Median (s) | Optimized samples (s) | Median (s) | Median change |
| --- | --- | ---: | --- | ---: | ---: |
| Ingestion | 64.007805041, 63.705394, 63.168061583 | 63.705394 | 48.842210167, 50.724937458, 48.956370708 | 48.956370708 | 23.2% lower |
| Internal end-to-end | 82.115327166, 82.53167025, 82.009284917 | 82.115327166 | 67.110574667, 69.576223708, 67.225273041 | 67.225273041 | 18.1% lower |

![Two comparisons of median time before and after the CRC32C change, with individual runs shown as small dots](figures/ingestion-performance.svg)

CRC32C is the input record integrity check. The figure shows medians and individual runs on a shared seconds scale; the table above preserves exact values. Regenerate it with `python3 scripts/render_ingestion_figure.py`; verify the committed bytes with `python3 scripts/render_ingestion_figure.py --check`.

These internal timers exclude interpreter startup. Both versions returned run ID
`b38ed41ab3cd9102917c` and byte-identical canonical output with SHA-256
`94cf3d93b45146648379095a10c2b25677b05140812d6b71359bd65a902d6b2b`. An
additional three-worker candidate run also matched the baseline canonical
output, but it was not a repeated three-worker performance comparison.

Profiling the first 20 records per shard identified `_crc32c` as the ingestion
hotspot. Profiling time is diagnostic and is not part of the benchmark
baseline. The optimization uses a four-byte CRC32C implementation using only the
standard library; its result is checked against an independent bitwise test
oracle. The local suite passed 21/21 tests.

## Reproduce

See the [private-shard access instructions](../README.md#real-data-access-and-adapter)
and [first-100 three-shard reproduction](multishard-results.md) for shard
details and hashes. Keep shard files and all generated outputs outside Git.
Set the three shard variables as shown in that reproduction. From a current
checkout of the repository, create detached worktrees for both measured
revisions and run the same command in each:

```sh
SHARD_00000="/private/path/to/uncompressed_scenario_validation_validation.tfrecord-00000-of-00150"
SHARD_00007="/private/path/to/uncompressed_scenario_validation_validation.tfrecord-00007-of-00150"
SHARD_00008="/private/path/to/uncompressed_scenario_validation_validation.tfrecord-00008-of-00150"

# Baseline: byte-at-a-time CRC32C implementation.
git worktree add --detach /private/tmp/scenario-eval-baseline 0ef8d31
cd /private/tmp/scenario-eval-baseline
python3 -m scenario_eval benchmark "$SHARD_00000" "$SHARD_00007" "$SHARD_00008" \
  --format waymo-tfrecord --max-scenarios-per-file 100 --workers 1 \
  --repetitions 3 --out /private/tmp/ingestion-profile-baseline

# Optimized: four-byte CRC32C implementation.
git worktree add --detach /private/tmp/scenario-eval-optimized 0e04537
cd /private/tmp/scenario-eval-optimized
python3 -m scenario_eval benchmark "$SHARD_00000" "$SHARD_00007" "$SHARD_00008" \
  --format waymo-tfrecord --max-scenarios-per-file 100 --workers 1 \
  --repetitions 3 --out /private/tmp/ingestion-profile-optimized
```

Revision `0ef8d31` is the pre-optimization baseline; `0e04537` introduces the
four-byte processing optimization. This records an observed reduction on this
local workload only. It does not establish general throughput, query
improvement, or a measured three-worker speedup from this change. The change is
CRC32C-focused; forecast and query semantics were not the subject of this
comparison.
