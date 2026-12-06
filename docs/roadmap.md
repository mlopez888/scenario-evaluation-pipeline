# Staged build and remaining work

| Stage | Status | Evidence / exit condition |
| --- | --- | --- |
| 1. Define subset and data contract | Done for a fixture | [Design](design.md): first 20 scenarios per supplied shard, 1 s and 3 s endpoints, vehicle-only targets, past-only slices, SQLite and canonical records. |
| 2. Fixture end to end | Done locally | Ingest, validate, query, score, and report from synthetic JSON without optional packages. |
| 3. Reliability and local fixture timing | Done locally | Unit tests for corrupted data, missing states, repeated input, record order, workers, future-leak checks, and an injected interruption; [fixture measurements](results.md). |
| 4. Real Waymo adapter integration | In progress: five-record smoke passed after timestamp selection fix | After user accepts terms and obtains a private v1.3.1 training/validation Scenario-proto shard, run on 20 records, inspect exclusions and cross-check a parsed sample against the official parser if available. Fix any real-data parsing differences. |
| 5. Real subset benchmark and public release | In progress: fixed 20-record benchmark and review | Record actual scenario/track counts, input hash, machine, ingestion and evaluation samples, SQL query timing, canonical comparisons, known exclusions and limits. Recheck data terms before publishing results; keep raw and per-track data private. Publish code, fixture and docs, then propose resume bullets supported by real measurements. |

Main risks: gated access and substantial shard size; the narrow wire decoder must be validated on real Waymo bytes; sample selection bias from the first 20 records; missing historical or future states; memory use when materializing full per-scenario track states; differences in floating-point output across machines. The fixture pipeline addresses data validation and repeat runs, but none of its measured values demonstrate real-shard speed or predictive quality.
