import copy
from contextlib import closing
import json
from pathlib import Path
import sqlite3
import struct
import tempfile
import unittest

from scenario_eval.core import InvalidScenario, evaluate, validate
from scenario_eval.ingest import _crc32c, parse_file, tfrecords
from scenario_eval.pipeline import run
from scenario_eval.waymo_wire import decode_scenario


ROOT = Path(__file__).resolve().parents[1]
FIXTURE = ROOT / "fixtures" / "synthetic_scenarios.json"


class PipelineTests(unittest.TestCase):
    def setUp(self):
        self.s = json.loads(FIXTURE.read_text())

    def test_fixture_query_and_exclusions(self):
        with tempfile.TemporaryDirectory() as td:
            result = run([FIXTURE], "json", Path(td) / "out", workers=1)
            self.assertEqual((result["manifest"]["accepted_scenarios"],
                              result["manifest"]["rejected_scenarios"]), (2, 1))
            self.assertTrue(any(r["slice"] == "turn" for r in result["slices"]))
            self.assertTrue(any(r["slice"] == "dense" for r in result["slices"]))
            self.assertTrue(any(r["slice"] == "close_interaction" for r in result["slices"]))
            with closing(sqlite3.connect(Path(result["path"]) / "results.sqlite")) as db:
                self.assertEqual(db.execute("SELECT COUNT(*) FROM scenarios").fetchone()[0], 2)
                self.assertEqual(db.execute("SELECT COUNT(*) FROM states").fetchone()[0], 8 * 41)
                self.assertEqual(db.execute("SELECT COUNT(*) FROM rejected").fetchone()[0], 1)
                self.assertIn("missing_future_truth", {r[0] for r in db.execute("SELECT reason FROM exclusions")})
                self.assertEqual(db.execute("SELECT COUNT(*) FROM errors").fetchone()[0],
                                 result["manifest"]["forecast_rows"])
                self.assertEqual(db.execute("SELECT COUNT(*) FROM slice_results").fetchone()[0], 16)
                self.assertEqual(db.execute("SELECT COUNT(*) FROM slice_results WHERE count=0 AND mean_displacement_error_m IS NULL").fetchone()[0],
                                 sum(row["count"] == 0 for row in result["slices"]))
                self.assertFalse(db.execute("SELECT scenario_id,track_id,horizon_s FROM errors "
                                            "GROUP BY scenario_id,track_id,horizon_s HAVING COUNT(*) != 2").fetchall())

    def test_workers_order_retry_and_interruption(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            p, q = root / "a.json", root / "b.json"
            p.write_text(json.dumps(self.s[:2]))
            q.write_text(json.dumps(self.s[2:]))
            left, right = root / "left", root / "right"
            one = run([p, q], "json", left, workers=1)
            many = run([q, p], "json", right, workers=3)
            self.assertEqual(one["run_id"], many["run_id"])
            self.assertEqual((Path(one["path"]) / "canonical.jsonl").read_bytes(),
                             (Path(many["path"]) / "canonical.jsonl").read_bytes())
            old = (left / "CURRENT").read_bytes()
            self.assertEqual(run([q, p], "json", left, workers=2)["run_id"], one["run_id"])
            self.assertEqual(old, (left / "CURRENT").read_bytes())
            with self.assertRaisesRegex(RuntimeError, "injected interruption"):
                run([p], "json", left, workers=2, fail_after="staged")
            self.assertEqual(old, (left / "CURRENT").read_bytes())
            self.assertFalse(list(left.glob(".stage-*")))
            new = run([p], "json", left, workers=1)
            self.assertNotEqual(new["run_id"], one["run_id"])
            self.assertEqual((left / "CURRENT").read_text().strip(), new["run_id"])

    def test_reordered_tracks_and_duplicate_id_rejected(self):
        with tempfile.TemporaryDirectory() as td:
            p, q = Path(td) / "one.json", Path(td) / "two.json"
            p.write_text(json.dumps(self.s[0]))
            q.write_text(json.dumps({**self.s[0], "tracks": list(reversed(self.s[0]["tracks"]))}))
            # Same logical records even though source bytes and input hashes differ.
            a, b = validate(json.loads(p.read_text())), validate(json.loads(q.read_text()))
            self.assertEqual(evaluate(a), evaluate(b))
            left = run([p], "json", Path(td) / "left")
            right = run([q], "json", Path(td) / "right")
            self.assertNotEqual(left["run_id"], right["run_id"])
            self.assertEqual(left["manifest"]["canonical_sha256"], right["manifest"]["canonical_sha256"])
            duplicate = copy.deepcopy(self.s[0])
            duplicate["tracks"][1]["id"] = duplicate["tracks"][0]["id"]
            with self.assertRaisesRegex(InvalidScenario, "duplicate track"):
                validate(duplicate)
            q.write_text(json.dumps(self.s[0]))
            result = run([p, q], "json", Path(td) / "out")
            self.assertEqual(result["manifest"]["accepted_scenarios"], 0)
            self.assertEqual(result["manifest"]["rejected_scenarios"], 2)

    def test_scenario_record_reordering_and_bad_json(self):
        with tempfile.TemporaryDirectory() as td:
            p = Path(td) / "a.json"
            p.write_text(json.dumps(self.s))
            left = run([p], "json", Path(td) / "left")
            p.write_text(json.dumps(list(reversed(self.s))))
            right = run([p], "json", Path(td) / "right")
            self.assertEqual(left["manifest"]["canonical_sha256"], right["manifest"]["canonical_sha256"])
            self.assertNotEqual(left["run_id"], right["run_id"])
            p.write_text("not json")
            accepted, rejected = parse_file((str(p), "json", 20))
            self.assertFalse(accepted)
            self.assertEqual(rejected[0]["reason"], "invalid_json")

    def test_no_future_leak_into_forecast_or_slices(self):
        original = validate(self.s[0])
        altered = copy.deepcopy(self.s[0])
        altered["tracks"][0]["states"][20]["x"] += 900
        altered["tracks"][0]["states"][40]["y"] -= 700
        before = evaluate(original)
        after = evaluate(validate(altered))
        self.assertEqual(before[1], after[1])
        self.assertEqual([(e["scenario_id"], e["track_id"], e["horizon_s"],
                           e["baseline"], e["pred_x"], e["pred_y"]) for e in before[0]],
                         [(e["scenario_id"], e["track_id"], e["horizon_s"],
                           e["baseline"], e["pred_x"], e["pred_y"]) for e in after[0]])
        self.assertNotEqual([e["error_m"] for e in before[0]], [e["error_m"] for e in after[0]])

    def test_malformed_and_missing_states(self):
        for edit in (lambda s: s["timestamps_seconds"].__setitem__(2, .1),
                     lambda s: s["tracks"][0]["states"].pop(),
                     lambda s: s["tracks"][0]["states"][0].__setitem__("x", float("nan"))):
            s = copy.deepcopy(self.s[0])
            edit(s)
            with self.assertRaises(InvalidScenario):
                validate(s)
        s = copy.deepcopy(self.s[0])
        s["tracks"][0]["states"][10] = {"valid": False}
        self.assertIn("missing_history", {r["reason"] for r in evaluate(validate(s))[2]})

    def test_tfrecord_crc_and_truncation(self):
        self.assertEqual(_crc32c(b"123456789"), 0xe3069283)
        def masked(data):
            value = _crc32c(data)
            return struct.pack("<I", (((value >> 15) | (value << 17)) + 0xa282ead8) & 0xffffffff)
        payload = b"example"
        head = struct.pack("<Q", len(payload))
        record = head + masked(head) + payload + masked(payload)
        with tempfile.TemporaryDirectory() as td:
            path = Path(td) / "one.tfrecord"
            path.write_bytes(record)
            self.assertEqual(list(tfrecords(path, 10)), [payload])
            path.write_bytes(record[:-1])
            with self.assertRaisesRegex(ValueError, "truncated"):
                list(tfrecords(path, 10))
            path.write_bytes(record[:-4] + b"\0\0\0\0")
            with self.assertRaisesRegex(ValueError, "CRC32C"):
                list(tfrecords(path, 10))

    def test_waymo_wire_fields_and_tfrecord_without_real_data(self):
        def vint(n):
            out = bytearray()
            while n > 127:
                out.append((n & 127) | 128)
                n >>= 7
            return bytes(out + bytes([n]))
        def field(n, wire, value):
            return vint(n * 8 + wire) + (vint(len(value)) if wire == 2 else b"") + value
        packed_times = b"".join(struct.pack("<d", i / 10) for i in range(41))
        states = [field(2, 1, struct.pack("<d", i * .3)) +
                  field(3, 1, struct.pack("<d", 1.25)) + field(11, 0, vint(1))
                  for i in range(41)]
        track = field(1, 0, vint(7)) + field(2, 0, vint(1)) + b"".join(field(3, 2, st) for st in states)
        payload = (field(1, 2, packed_times) + field(2, 2, track) +
                   field(5, 2, b"synthetic_proto") + field(10, 0, vint(10)) +
                   field(8, 2, b"ignored map data"))
        s = validate(decode_scenario(payload))
        self.assertEqual((s["scenario_id"], s["current"], s["tracks"][0]["states"][10]),
                         ("synthetic_proto", 10, (3.0, 1.25)))
        def masked(data):
            value = _crc32c(data)
            return struct.pack("<I", (((value >> 15) | (value << 17)) + 0xa282ead8) & 0xffffffff)
        head = struct.pack("<Q", len(payload))
        with tempfile.TemporaryDirectory() as td:
            path = Path(td) / "synthetic.tfrecord"
            path.write_bytes(head + masked(head) + payload + masked(payload))
            result = run([path], "waymo-tfrecord", Path(td) / "out")
            self.assertEqual(result["manifest"]["accepted_scenarios"], 1)
            self.assertEqual(result["manifest"]["forecast_rows"], 4)

    def test_jittered_timestamps_use_actual_elapsed_time(self):
        times = [round(j * .1 + (j % 3 - 1) * .0002, 5) for j in range(91)]
        states = [{"valid": True, "x": float(j), "y": 0.0} for j in range(91)]
        sample = validate({"scenario_id": "jittered_synthetic", "current_time_index": 10,
                           "timestamps_seconds": times,
                           "tracks": [{"id": 1, "type": "vehicle", "states": states}]})
        errors, _, excluded = evaluate(sample)
        self.assertEqual(len(errors), 4)
        self.assertFalse(excluded)
        for error in errors:
            index = 20 if error["horizon_s"] == 1 else 40
            self.assertAlmostEqual(error["elapsed_s"], times[index] - times[10])
            if error["baseline"] == "constant_velocity":
                self.assertAlmostEqual(error["pred_x"], 10 +
                                       (times[index] - times[10]) / (times[10] - times[9]))
        sparse = copy.deepcopy(sample)
        sparse["timestamps"][20] = 2.08
        self.assertEqual(len([e for e in evaluate(sparse)[0] if e["horizon_s"] == 1]), 0)


if __name__ == "__main__":
    unittest.main()
