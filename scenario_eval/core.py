"""Validate minimal scenarios and evaluate past-only trajectory baselines."""

import math

HORIZONS_S = (1, 3)
BASELINES = ("constant_position", "constant_velocity")
SLICES = ("all", "turn", "dense", "close_interaction")


class InvalidScenario(ValueError):
    pass


def finite(value, label):
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
        raise InvalidScenario(f"{label} must be a finite number")
    return float(value)


def validate(s):
    if not isinstance(s, dict):
        raise InvalidScenario("scenario must be an object")
    sid = s.get("scenario_id")
    if not isinstance(sid, str) or not sid or len(sid) > 160:
        raise InvalidScenario("invalid scenario_id")
    timestamps = s.get("timestamps_seconds")
    if not isinstance(timestamps, list) or len(timestamps) < 3:
        raise InvalidScenario("timestamps_seconds must contain at least three entries")
    ts = [finite(v, "timestamp") for v in timestamps]
    if any(b <= a for a, b in zip(ts, ts[1:])):
        raise InvalidScenario("timestamps must increase strictly")
    current = s.get("current_time_index")
    if isinstance(current, bool) or not isinstance(current, int) or not 1 <= current < len(ts) - 1:
        raise InvalidScenario("current_time_index must have history and future")
    tracks = s.get("tracks")
    if not isinstance(tracks, list) or not tracks:
        raise InvalidScenario("tracks must be nonempty")
    ids = set()
    normalized = []
    for track in tracks:
        if not isinstance(track, dict):
            raise InvalidScenario("track must be an object")
        tid = track.get("id")
        if isinstance(tid, bool) or not isinstance(tid, (str, int)) or str(tid) == "":
            raise InvalidScenario("invalid track id")
        tid = str(tid)
        if tid in ids:
            raise InvalidScenario("duplicate track id")
        ids.add(tid)
        kind = track.get("type")
        if kind not in ("vehicle", "pedestrian", "cyclist", "other"):
            raise InvalidScenario("invalid track type")
        states = track.get("states")
        if not isinstance(states, list) or len(states) != len(ts):
            raise InvalidScenario("track states must align with timestamps")
        clean = []
        for state in states:
            if not isinstance(state, dict) or type(state.get("valid")) is not bool:
                raise InvalidScenario("state requires a boolean valid flag")
            if state["valid"]:
                clean.append((finite(state.get("x"), "x"), finite(state.get("y"), "y")))
            else:
                clean.append(None)
        normalized.append({"id": tid, "type": kind, "states": clean})
    normalized.sort(key=lambda t: t["id"])
    return {"scenario_id": sid, "timestamps": ts, "current": current, "tracks": normalized}


def _target_index(times, current, horizon):
    target = times[current] + horizon
    future = range(current + 1, len(times))
    closest = min(future, key=lambda i: abs(times[i] - target))
    # A target must fall within half a local sample interval. Cap the window
    # at 50 ms so a sparse or damaged grid cannot masquerade as a 10 Hz grid.
    neighbors = [times[closest] - times[closest - 1]]
    if closest + 1 < len(times):
        neighbors.append(times[closest + 1] - times[closest])
    window = min(0.05, min(neighbors) / 2)
    distance = abs(times[closest] - target)
    if distance >= window or any(i != closest and abs(times[i] - target) <= distance for i in future):
        return None
    return closest


def _turning(states, current):
    if current < 2 or any(states[i] is None for i in (current - 2, current - 1, current)):
        return False
    a, b, c = (states[i] for i in (current - 2, current - 1, current))
    u = (b[0] - a[0], b[1] - a[1])
    v = (c[0] - b[0], c[1] - b[1])
    if math.hypot(*u) <= .1 or math.hypot(*v) <= .1:
        return False
    return abs(math.atan2(u[0] * v[1] - u[1] * v[0], u[0] * v[0] + u[1] * v[1])) >= .2


def evaluate(s):
    """Return track-level exclusions, forecast errors and past-only slice membership."""
    ts, i, tracks = s["timestamps"], s["current"], s["tracks"]
    targets = {h: _target_index(ts, i, h) for h in HORIZONS_S}
    errors, memberships, exclusions = [], [], []
    present = [t for t in tracks if t["type"] == "vehicle" and t["states"][i] is not None]
    for track in tracks:
        tid, states = track["id"], track["states"]
        key = {"scenario_id": s["scenario_id"], "track_id": tid}
        if track["type"] != "vehicle":
            exclusions.append({**key, "reason": "non_vehicle"})
            continue
        if states[i] is None or states[i - 1] is None:
            exclusions.append({**key, "reason": "missing_history"})
            continue
        x, y = states[i]
        px, py = states[i - 1]
        delta = ts[i] - ts[i - 1]
        neighbors = [math.hypot(x - other["states"][i][0], y - other["states"][i][1])
                     for other in present if other["id"] != tid]
        tags = ["all"]
        if _turning(states, i):
            tags.append("turn")
        if sum(d < 20 for d in neighbors) >= 3:
            tags.append("dense")
        if any(d < 5 for d in neighbors):
            tags.append("close_interaction")
        for h, index in targets.items():
            if index is None:
                exclusions.append({**key, "horizon_s": h, "reason": "missing_horizon_timestamp"})
                continue
            truth = states[index]
            if truth is None:
                exclusions.append({**key, "horizon_s": h, "reason": "missing_future_truth"})
                continue
            elapsed = ts[index] - ts[i]
            forecasts = (("constant_position", x, y),
                         ("constant_velocity", x + (x - px) / delta * elapsed,
                          y + (y - py) / delta * elapsed))
            distances = [math.hypot(fx - truth[0], fy - truth[1]) for _, fx, fy in forecasts]
            if any(not math.isfinite(v) for _, fx, fy in forecasts for v in (fx, fy)) or \
                    any(not math.isfinite(v) for v in distances):
                exclusions.append({**key, "horizon_s": h, "reason": "nonfinite_forecast"})
                continue
            for (baseline, fx, fy), distance in zip(forecasts, distances):
                errors.append({**key, "horizon_s": h, "elapsed_s": elapsed, "baseline": baseline, "error_m": distance,
                               "pred_x": fx, "pred_y": fy, "truth_x": truth[0], "truth_y": truth[1]})
                memberships.extend({**key, "horizon_s": h, "baseline": baseline, "slice": tag}
                                   for tag in tags)
    return errors, memberships, exclusions
