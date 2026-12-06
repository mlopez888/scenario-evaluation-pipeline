"""Fixture reader and an optional, gated Waymo Scenario-proto reader."""

import hashlib
import json
from pathlib import Path
import struct

from .core import InvalidScenario, validate
from .waymo_wire import decode_scenario


def file_sha256(path):
    digest = hashlib.sha256()
    with open(path, "rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def _crc_table():
    values = []
    for index in range(256):
        crc = index
        for _ in range(8):
            crc = (crc >> 1) ^ (0x82f63b78 if crc & 1 else 0)
        values.append(crc)
    return tuple(values)


CRC32C_TABLE = _crc_table()


def _crc_tables():
    tables = [CRC32C_TABLE]
    for _ in range(3):
        previous = tables[-1]
        tables.append(tuple(CRC32C_TABLE[value & 0xff] ^ (value >> 8)
                            for value in previous))
    return tuple(tables)


CRC32C_TABLES = _crc_tables()


def _crc32c(data):
    crc = 0xffffffff
    bulk = len(data) & ~3
    t0, t1, t2, t3 = CRC32C_TABLES
    for word, in struct.iter_unpack("<I", memoryview(data)[:bulk]):
        value = crc ^ word
        crc = (t3[value & 0xff] ^ t2[(value >> 8) & 0xff] ^
               t1[(value >> 16) & 0xff] ^ t0[(value >> 24) & 0xff])
    for byte in memoryview(data)[bulk:]:
        crc = CRC32C_TABLE[(crc ^ byte) & 0xff] ^ (crc >> 8)
    return crc ^ 0xffffffff


def _check_crc(data, expected):
    crc = _crc32c(data)
    masked = (((crc >> 15) | (crc << 17)) + 0xa282ead8) & 0xffffffff
    if masked != expected:
        raise ValueError("TFRecord CRC32C mismatch")


def tfrecords(path, limit):
    """Stream complete TFRecord records with length and payload checksums."""
    with open(path, "rb") as stream:
        count = 0
        while count < limit:
            length_bytes = stream.read(8)
            if not length_bytes:
                return
            if len(length_bytes) != 8:
                raise ValueError("truncated TFRecord length")
            length_crc = stream.read(4)
            if len(length_crc) != 4:
                raise ValueError("truncated TFRecord length CRC")
            _check_crc(length_bytes, struct.unpack("<I", length_crc)[0])
            length = struct.unpack("<Q", length_bytes)[0]
            if length > 128 * 1024 * 1024:
                raise ValueError("TFRecord record exceeds 128 MiB safety limit")
            payload = stream.read(length)
            payload_crc = stream.read(4)
            if len(payload) != length or len(payload_crc) != 4:
                raise ValueError("truncated TFRecord payload")
            _check_crc(payload, struct.unpack("<I", payload_crc)[0])
            yield payload
            count += 1


def parse_file(args):
    """Worker entry point. Return validated scenarios and actionable rejections."""
    raw_path, fmt, limit = args
    path = Path(raw_path)
    scenarios, rejects = [], []
    if fmt == "json":
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except (ValueError, UnicodeError) as exc:
            raise ValueError(f"invalid JSON in {path.name}: {exc}") from exc
        items = data if isinstance(data, list) else [data]
        items = items[:limit]
    elif fmt == "waymo-tfrecord":
        items = []
        try:
            for payload in tfrecords(path, limit):
                items.append(decode_scenario(payload))
        except (ValueError, struct.error) as exc:
            # A damaged selected record aborts the whole run before publication.
            raise ValueError(f"invalid TFRecord in {path.name}: {exc}") from exc
    else:
        raise ValueError("unsupported input format")
    for item in items:
        try:
            scenarios.append({**validate(item), "source": path.name})
        except InvalidScenario as exc:
            sid = item.get("scenario_id") if isinstance(item, dict) else None
            rejects.append({"source": path.name, "scenario_id": sid if isinstance(sid, str) else None,
                            "reason": "invalid_scenario", "detail": str(exc)})
    return scenarios, rejects
