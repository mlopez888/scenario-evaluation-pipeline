# Staged build and remaining work

| Stage | Status | Evidence / exit condition |
| --- | --- | --- |
| 1. Define subset and data contract | Done | [Design](design.md): first N records per supplied file (default 20), 1 s and 3 s custom endpoint metrics, vehicle-only targets, past-only slices, SQLite and canonical records. |
| 2. Fixture end to end | Done locally | Ingest, validate, query, score, and report from synthetic JSON without optional packages. |
| 3. Reliability and local fixture timing | Done locally | Unit tests for corrupted data, missing states, repeated input, record order, workers, future-leak checks, and an injected interruption; [fixture measurements](results.md). |
| 4. Real Waymo adapter integration | Completed for documented smoke samples; generated-parser comparison not done | The adapter processed private validation Scenario-proto shards. See [decoder validation](decoder-validation.md) for an independent reader comparison; it does not establish agreement with Waymo's generated parser. |
| 5. Real subset benchmark and public release | Measured subsets documented; broader validation remains open | [Single-shard scale study](scale-study.md) and [three-shard smoke](multishard-guide.md) record counts, hashes, canonical comparison and limits. First-N selection is a convenience sample. Keep raw and per-track data private; do not claim representative throughput, worker speedup, or official Waymo metrics. |

Main risks: gated access and substantial shard size; no comparison with Waymo's generated parser; sample selection bias from first-N records; missing historical or future states; memory use when materializing full per-scenario track states; differences in floating-point output across machines. Processing uses local multiprocessing, not a distributed system. Endpoint scores and slices are custom metrics, not official Waymo metrics; measured smoke runs do not establish representative speed or predictive quality.
