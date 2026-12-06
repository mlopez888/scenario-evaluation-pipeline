"""Synthetic multi-file publication and rejection contracts."""

from contextlib import closing
import copy
import hashlib
import json
from pathlib import Path
import sqlite3
import struct
import tempfile
import unittest

from scenario_eval.ingest import _crc32c, file_sha256
from scenario_eval.pipeline import run


FIXTURE = Path(__file__).resolve().parents[1] / "fixtures" / "synthetic_scenarios.json"


def scenario(source, sid):
    item = copy.deepcopy(source)
    item["scenario_id"] = sid
    return item


def varint(value):
    result = bytearray()
    while value > 127:
        result.append((value & 127) | 128)
        value >>= 7
    return bytes(result + bytes([value]))


def field(number, wire, value):
    return varint(number * 8 + wire) + (varint(len(value)) if wire == 2 else b"") + value


def proto(sid):
    state = field(2, 1, struct.pack("<d", 1.0)) + field(3, 1, struct.pack("<d", 2.0)) + field(11, 0, varint(1))
    track = field(1, 0, varint(7)) + field(2, 0, varint(1)) + b"".join(field(3, 2, state) for _ in range(41))
    times = b"".join(struct.pack("<d", i / 10) for i in range(41))
    return field(1, 2, times) + field(2, 2, track) + field(5, 2, sid.encode()) + field(10, 0, varint(10))


def tfrecord(payload):
    def masked(data):
        crc = _crc32c(data)
        return struct.pack("<I", (((crc >> 15) | (crc << 17)) + 0xa282ead8) & 0xffffffff)
    length = struct.pack("<Q", len(payload))
    return length + masked(length) + payload + masked(payload)


class MultiFileTests(unittest.TestCase):
    def setUp(self):
        self.good = json.loads(FIXTURE.read_text())[0]

    def test_duplicates_and_malformed_scenario_keep_distinct_valid_records(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            a, b = root / "a.json", root / "b.json"
            malformed = scenario(self.good, "malformed")
            malformed["timestamps_seconds"][2] = malformed["timestamps_seconds"][1]
            a.write_text(json.dumps([scenario(self.good, "shared"), scenario(self.good, "alpha"), malformed]))
            b.write_text(json.dumps([scenario(self.good, "shared"), scenario(self.good, "beta")]))
            result = run([b, a], "json", root / "out", workers=2)
            manifest = result["manifest"]
            self.assertEqual((manifest["accepted_scenarios"], manifest["rejected_scenarios"]), (2, 3))
            self.assertEqual(manifest["inputs"], [{"name": p.name, "sha256": file_sha256(p)} for p in (a, b)])
            canonical = (Path(result["path"]) / "canonical.jsonl").read_bytes()
            self.assertEqual(manifest["canonical_sha256"], hashlib.sha256(canonical).hexdigest())
            rows = [json.loads(line) for line in canonical.splitlines()]
            self.assertEqual([r["row"]["scenario_id"] for r in rows if r["table"] == "scenarios"], ["alpha", "beta"])
            self.assertEqual([(r["row"]["source"], r["row"]["reason"]) for r in rows if r["table"] == "rejected"],
                             [("a.json", "invalid_scenario"), ("a.json", "duplicate_scenario_id"),
                              ("b.json", "duplicate_scenario_id")])
            with closing(sqlite3.connect(Path(result["path"]) / "results.sqlite")) as db:
                self.assertEqual(db.execute("SELECT scenario_id FROM scenarios ORDER BY scenario_id").fetchall(),
                                 [("alpha",), ("beta",)])
                self.assertEqual(db.execute("SELECT reason,COUNT(*) FROM rejected GROUP BY reason ORDER BY reason").fetchall(),
                                 [("duplicate_scenario_id", 2), ("invalid_scenario", 1)])
            self.assertEqual((root / "out" / "CURRENT").read_text().strip(), result["run_id"])

    def test_selected_tfrecord_corruption_aborts_multifile_run(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            healthy, damaged = root / "healthy.tfrecord", root / "damaged.tfrecord"
            healthy.write_bytes(tfrecord(proto("healthy")))
            bad = bytearray(tfrecord(proto("bad")))
            bad[-1] ^= 1
            damaged.write_bytes(tfrecord(proto("prefix")) + bad)
            out = root / "out"
            first = run([healthy], "waymo-tfrecord", out)
            previous = (out / "CURRENT").read_bytes()
            with self.assertRaisesRegex(ValueError, "invalid TFRecord"):
                run([healthy, damaged], "waymo-tfrecord", out, workers=2)
            self.assertEqual((out / "CURRENT").read_bytes(), previous)
            self.assertEqual([p.name for p in (out / "runs").iterdir()], [first["run_id"]])
            self.assertFalse(list(out.glob(".stage-*")))

    def test_invalid_json_file_aborts_without_replacing_current(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            healthy, invalid = root / "healthy.json", root / "invalid.json"
            healthy.write_text(json.dumps(scenario(self.good, "healthy")))
            invalid.write_text("{")
            out = root / "out"
            first = run([healthy], "json", out)
            previous = (out / "CURRENT").read_bytes()
            with self.assertRaisesRegex(ValueError, "invalid JSON"):
                run([healthy, invalid], "json", out, workers=2)
            self.assertEqual((out / "CURRENT").read_bytes(), previous)
            self.assertEqual({p.name for p in (out / "runs").iterdir()}, {first["run_id"]})
            self.assertFalse(list(out.glob(".stage-*")))

    def test_multifile_interruption_then_retry(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            a, b = root / "a.json", root / "b.json"
            a.write_text(json.dumps(scenario(self.good, "alpha")))
            b.write_text(json.dumps(scenario(self.good, "beta")))
            out = root / "out"
            first = run([a], "json", out)
            previous = (out / "CURRENT").read_bytes()
            with self.assertRaisesRegex(RuntimeError, "injected interruption"):
                run([a, b], "json", out, workers=2, fail_after="staged")
            self.assertEqual((out / "CURRENT").read_bytes(), previous)
            self.assertEqual([p.name for p in (out / "runs").iterdir()], [first["run_id"]])
            self.assertFalse(list(out.glob(".stage-*")))
            retry = run([b, a], "json", out, workers=1)
            repeat = run([a, b], "json", root / "repeat", workers=2)
            self.assertEqual(retry["run_id"], repeat["run_id"])
            self.assertEqual(retry["manifest"]["canonical_sha256"], repeat["manifest"]["canonical_sha256"])
            self.assertEqual((out / "CURRENT").read_text().strip(), retry["run_id"])
            self.assertEqual(retry["manifest"]["inputs"],
                             [{"name": p.name, "sha256": file_sha256(p)} for p in (a, b)])


if __name__ == "__main__":
    unittest.main()
