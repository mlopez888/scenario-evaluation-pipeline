"""Read only fields required for evaluation from a Waymo Scenario proto.

Field numbers/types follow Waymo's public scenario.proto. Unknown fields are
skipped by wire type. This is not a general Protocol Buffers implementation.
"""

import struct


def _varint(data, pos):
    value = 0
    for shift in range(0, 70, 7):
        if pos >= len(data):
            raise ValueError("truncated protobuf varint")
        byte = data[pos]
        pos += 1
        value |= (byte & 0x7f) << shift
        if byte < 128:
            if shift == 63 and byte > 1:
                raise ValueError("protobuf varint exceeds 64 bits")
            return value, pos
    raise ValueError("protobuf varint exceeds 10 bytes")


def _fields(data):
    pos = 0
    while pos < len(data):
        tag, pos = _varint(data, pos)
        number, wire = tag >> 3, tag & 7
        if number == 0:
            raise ValueError("protobuf field number zero")
        if wire == 0:
            value, pos = _varint(data, pos)
        elif wire == 1:
            if pos + 8 > len(data):
                raise ValueError("truncated protobuf fixed64")
            value = data[pos:pos + 8]
            pos += 8
        elif wire == 2:
            size, pos = _varint(data, pos)
            if size > len(data) - pos:
                raise ValueError("truncated protobuf bytes")
            value = data[pos:pos + size]
            pos += size
        elif wire == 5:
            if pos + 4 > len(data):
                raise ValueError("truncated protobuf fixed32")
            value = data[pos:pos + 4]
            pos += 4
        else:
            raise ValueError(f"unsupported protobuf wire type {wire}")
        yield number, wire, value


def _expected(wire, actual, label):
    if wire != actual:
        raise ValueError(f"unexpected {label} protobuf wire type")


def _state(data):
    x = y = None
    valid = False
    for number, wire, value in _fields(data):
        if number == 2:
            _expected(wire, 1, "center_x")
            x = struct.unpack("<d", value)[0]
        elif number == 3:
            _expected(wire, 1, "center_y")
            y = struct.unpack("<d", value)[0]
        elif number == 11:
            _expected(wire, 0, "valid")
            valid = bool(value)
    return {"valid": valid, **({"x": x, "y": y} if valid else {})}


def _track(data):
    tid = None
    kind = 0
    states = []
    for number, wire, value in _fields(data):
        if number == 1:
            _expected(wire, 0, "track id")
            if value > 0x7fffffff:
                raise ValueError("track id must be a nonnegative int32")
            tid = value
        elif number == 2:
            _expected(wire, 0, "object type")
            kind = value
        elif number == 3:
            _expected(wire, 2, "state")
            states.append(_state(value))
    types = {1: "vehicle", 2: "pedestrian", 3: "cyclist", 4: "other"}
    if kind not in types:
        raise ValueError("unset or unknown track object type")
    return {"id": tid, "type": types[kind], "states": states}


def decode_scenario(data):
    """Decode a Scenario's ID, times, current index, and x/y/valid tracks."""
    scenario_id = None
    current = None
    times = []
    tracks = []
    for number, wire, value in _fields(data):
        if number == 1:
            if wire == 1:
                times.append(struct.unpack("<d", value)[0])
            elif wire == 2:
                if len(value) % 8:
                    raise ValueError("misaligned packed timestamps")
                times.extend(item[0] for item in struct.iter_unpack("<d", value))
            else:
                raise ValueError("unexpected timestamps protobuf wire type")
        elif number == 2:
            _expected(wire, 2, "track")
            tracks.append(_track(value))
        elif number == 5:
            _expected(wire, 2, "scenario id")
            scenario_id = value.decode("utf-8")
        elif number == 10:
            _expected(wire, 0, "current index")
            current = value
    return {"scenario_id": scenario_id, "current_time_index": current,
            "timestamps_seconds": times, "tracks": tracks}
