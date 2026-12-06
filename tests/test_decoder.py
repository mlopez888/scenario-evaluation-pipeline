"""Synthetic checks for the published Waymo Scenario field subset."""

import struct
import unittest

from scenario_eval.waymo_wire import decode_scenario


def varint(value):
    out = bytearray()
    while value > 127:
        out.append((value & 127) | 128)
        value >>= 7
    return bytes(out + bytes([value]))


def field(number, wire, value):
    return varint(number * 8 + wire) + (
        varint(len(value)) if wire == 2 else b""
    ) + value


def scenario(kind=1, track_id=7):
    state = (
        field(2, 1, struct.pack("<d", 1.25))
        + field(3, 1, struct.pack("<d", -2.5))
        + field(11, 0, varint(1))
    )
    track = (
        field(1, 0, varint(track_id))
        + field(2, 0, varint(kind))
        + field(3, 2, state)
    )
    return (
        field(1, 2, struct.pack("<3d", 0.0, 0.1, 0.2))
        + field(2, 2, track)
        + field(5, 2, b"synthetic_decoder")
        + field(10, 0, varint(1))
    )


class DecoderTests(unittest.TestCase):
    def test_published_fields(self):
        decoded = decode_scenario(scenario())
        self.assertEqual(decoded["scenario_id"], "synthetic_decoder")
        self.assertEqual(decoded["timestamps_seconds"], [0.0, 0.1, 0.2])
        self.assertEqual(decoded["current_time_index"], 1)
        self.assertEqual(decoded["tracks"][0]["id"], 7)
        self.assertEqual(decoded["tracks"][0]["type"], "vehicle")
        self.assertEqual(
            decoded["tracks"][0]["states"][0],
            {"valid": True, "x": 1.25, "y": -2.5},
        )

    def test_unset_and_unknown_object_types(self):
        for kind in (0, 5):
            with self.subTest(kind=kind):
                with self.assertRaisesRegex(ValueError, "object type"):
                    decode_scenario(scenario(kind=kind))

    def test_track_id_must_fit_nonnegative_int32(self):
        for track_id in (2**31, 2**64 - 1):
            with self.subTest(track_id=track_id):
                with self.assertRaisesRegex(ValueError, "nonnegative int32"):
                    decode_scenario(scenario(track_id=track_id))


if __name__ == "__main__":
    unittest.main()
