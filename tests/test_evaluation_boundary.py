"""Synthetic checks for the prediction-time information boundary."""

import copy
import unittest

from scenario_eval.core import evaluate, validate


def state(x, y=0.0, valid=True):
    return {"valid": valid, **({"x": x, "y": y} if valid else {})}


def scenario():
    times = [i / 10 for i in range(51)]
    tracks = []
    # One target plus three distinct neighbors inside the dense radius.
    for ident, x in (("target", 0.0), ("n1", 6.0), ("n2", 12.0), ("n3", 18.0)):
        tracks.append({"id": ident, "type": "vehicle",
                       "states": [state(x + t * .1) for t in range(len(times))]})
    # Missing at prediction time: its future position must not make a slice.
    tracks.append({"id": "absent", "type": "vehicle",
                   "states": [state(100.0) for _ in times]})
    tracks[-1]["states"][10] = state(None, valid=False)
    return {"scenario_id": "boundary", "timestamps_seconds": times,
            "current_time_index": 10, "tracks": tracks}


class PredictionBoundaryTests(unittest.TestCase):
    def test_future_coordinates_and_validity_cannot_change_prediction_inputs_or_slices(self):
        original = scenario()
        changed = copy.deepcopy(original)
        # Alter every future coordinate, and invalidate selected target truths.
        for track in changed["tracks"]:
            for index in range(11, len(track["states"])):
                if track["states"][index]["valid"]:
                    track["states"][index]["x"] += 1000 + index
                    track["states"][index]["y"] -= 300
        changed["tracks"][0]["states"][20] = state(None, valid=False)

        before = evaluate(validate(original))
        after = evaluate(validate(changed))
        # Forecasts and membership are computed without future truth. Compare
        # only surviving scores because changed validity may exclude a score.
        def predictions(rows):
            return [(r["scenario_id"], r["track_id"], r["horizon_s"],
                     r["baseline"], r["pred_x"], r["pred_y"], r["elapsed_s"])
                    for r in rows]
        self.assertEqual({(m["track_id"], m["slice"]) for m in before[1]},
                         {(m["track_id"], m["slice"]) for m in after[1]})
        survivor_keys = {(r["track_id"], r["horizon_s"], r["baseline"])
                         for r in after[0]}
        self.assertEqual(
            [r for r in predictions(before[0]) if (r[1], r[2], r[3]) in survivor_keys],
            predictions(after[0]))
        self.assertIn("missing_future_truth", {e["reason"] for e in after[2]})

    def test_missing_current_actor_is_not_an_eligible_neighbor_and_duplicate_positions_count(self):
        raw = scenario()
        # The absent actor has an extreme future coordinate, but no current state.
        raw["tracks"][-1]["states"][20] = state(-1e9)
        result = evaluate(validate(raw))
        memberships = {(m["track_id"], m["slice"])
                       for m in result[1] if m["horizon_s"] == 1}
        self.assertNotIn(("target", "close_interaction"), memberships)
        self.assertIn(("target", "dense"), memberships)

        # A separate valid actor at the target's exact position is one distinct
        # eligible neighbor and establishes close interaction.
        raw["tracks"].append({"id": "coincident", "type": "vehicle",
                              "states": [state(0.0) for _ in raw["timestamps_seconds"]]})
        result = evaluate(validate(raw))
        memberships = {(m["track_id"], m["slice"])
                       for m in result[1] if m["horizon_s"] == 1}
        self.assertIn(("target", "close_interaction"), memberships)
        target_errors = [e for e in result[0] if e["track_id"] == "target" and e["horizon_s"] == 1]
        self.assertEqual(len(target_errors), 2)

    def test_duplicate_track_ids_are_rejected_before_eligibility_counting(self):
        raw = scenario()
        duplicate = copy.deepcopy(raw["tracks"][1])
        duplicate["id"] = raw["tracks"][0]["id"]
        raw["tracks"].append(duplicate)
        with self.assertRaisesRegex(ValueError, "duplicate track"):
            validate(raw)


if __name__ == "__main__":
    unittest.main()
