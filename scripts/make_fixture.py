"""Create entirely synthetic, tiny driving-like records for fixture-only testing."""

import json
from pathlib import Path


def track(tid, kind, fn, missing=()):
    return {"id": tid, "type": kind,
            "states": [{"valid": False} if i in missing else
                       {"valid": True, "x": round(fn(i)[0], 5), "y": round(fn(i)[1], 5)}
                       for i in range(41)]}


def main():
    times = [i / 10 for i in range(41)]
    scenarios = [
        {"scenario_id": "fixture_turn", "timestamps_seconds": times, "current_time_index": 10,
         "tracks": [track("v1", "vehicle", lambda i: (i * .3, max(0, i - 9) * .25 + max(0, i - 9)**2 * .02)),
                    track("v2", "vehicle", lambda i: (i * .3 + 2, i * .05)),
                    track("v3", "vehicle", lambda i: (i * .2 + 4, i * .05)),
                    track("v4", "vehicle", lambda i: (i * .25 + 6, i * .05)),
                    track("p1", "pedestrian", lambda i: (9, i * .1))]},
        {"scenario_id": "fixture_gap", "timestamps_seconds": times, "current_time_index": 10,
         "tracks": [track("v5", "vehicle", lambda i: (20 + i * .15, 8), missing=(20,)),
                    track("v6", "vehicle", lambda i: (30, 9 + i * .12)),
                    track("v7", "vehicle", lambda i: (7 + i * .2, 2), missing=(9,))]},
        {"scenario_id": "fixture_rejected", "timestamps_seconds": [0, 1, 1],
         "current_time_index": 1, "tracks": [track("bad", "vehicle", lambda i: (i, i))]},
    ]
    path = Path(__file__).resolve().parents[1] / "fixtures" / "synthetic_scenarios.json"
    path.write_text(json.dumps(scenarios, sort_keys=True, indent=2) + "\n")
    print(path)


if __name__ == "__main__":
    main()
