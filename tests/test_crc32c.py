"""CRC32C checked against an independent bitwise implementation."""

from pathlib import Path
import random
import struct
import tempfile
import unittest

from scenario_eval.ingest import _crc32c, tfrecords


POLYNOMIAL = 0x82f63b78  # Reflected Castagnoli polynomial, not zlib.crc32.


def bitwise_crc32c(data):
    crc = 0xffffffff
    for byte in data:
        crc ^= byte
        for _ in range(8):
            crc = (crc >> 1) ^ (POLYNOMIAL if crc & 1 else 0)
    return crc ^ 0xffffffff


def masked(data):
    crc = bitwise_crc32c(data)
    return struct.pack("<I", (((crc >> 15) | (crc << 17)) + 0xa282ead8) & 0xffffffff)


def record(payload):
    length = struct.pack("<Q", len(payload))
    return length + masked(length) + payload + masked(payload)


class CRC32CTests(unittest.TestCase):
    def test_known_check_value_and_seeded_binary_lengths(self):
        self.assertEqual(bitwise_crc32c(b"123456789"), 0xe3069283)
        self.assertEqual(_crc32c(b"123456789"), 0xe3069283)
        random_bytes = random.Random(0xc0dec0de)
        for length in (0, 1, 2, 3, 4, 5, 7, 8, 15, 16, 31, 32,
                       63, 64, 255, 256, 257, 4096, 65537):
            with self.subTest(length=length):
                data = random_bytes.randbytes(length)
                self.assertEqual(_crc32c(data), bitwise_crc32c(data))

    def test_tfrecord_framing_rejects_corrupt_length_and_payload_crc(self):
        payload = bytes(range(256)) * 3
        original = record(payload)
        with tempfile.TemporaryDirectory() as td:
            path = Path(td) / "synthetic.tfrecord"
            path.write_bytes(original)
            self.assertEqual(list(tfrecords(path, 1)), [payload])
            for offset in (8, len(original) - 1):
                with self.subTest(offset=offset):
                    changed = bytearray(original)
                    changed[offset] ^= 1
                    path.write_bytes(changed)
                    with self.assertRaisesRegex(ValueError, "CRC32C mismatch"):
                        list(tfrecords(path, 1))


if __name__ == "__main__":
    unittest.main()
