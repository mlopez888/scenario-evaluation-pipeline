"""Render a fixture-only endpoint-evaluation diagram with the standard library."""

import argparse
import json
from pathlib import Path
import sys
from xml.sax.saxutils import escape

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
FIXTURE = ROOT / "fixtures" / "synthetic_scenarios.json"
OUTPUT = ROOT / "docs" / "figures" / "forecast-boundary.svg"

# Equal x/y scale: one meter occupies 25 SVG units on both axes.
LEFT, BOTTOM, SCALE = 130, 810, 25


def point(x, y):
    return LEFT + SCALE * x, BOTTOM - SCALE * y


def circle(x, y, radius, fill, stroke="none", width=1):
    px, py = point(x, y)
    return (f'<circle cx="{px:.2f}" cy="{py:.2f}" r="{radius}" '
            f'fill="{fill}" stroke="{stroke}" stroke-width="{width}"/>')


def diamond(x, y, fill):
    px, py = point(x, y)
    return (f'<path d="M {px:.2f} {py-8:.2f} L {px+8:.2f} {py:.2f} '
            f'L {px:.2f} {py+8:.2f} L {px-8:.2f} {py:.2f} Z" '
            f'fill="{fill}" stroke="#ffffff" stroke-width="2"/>')


def triangle(x, y, fill):
    px, py = point(x, y)
    return (f'<path d="M {px:.2f} {py-9:.2f} L {px+9:.2f} {py+8:.2f} '
            f'L {px-9:.2f} {py+8:.2f} Z" '
            f'fill="{fill}" stroke="#ffffff" stroke-width="2"/>')


def polyline(states, stroke, dash=""):
    points = " ".join(f"{point(*state)[0]:.2f},{point(*state)[1]:.2f}" for state in states)
    dash_attr = f' stroke-dasharray="{dash}"' if dash else ""
    return (f'<polyline points="{points}" fill="none" stroke="{stroke}" '
            f'stroke-width="3" stroke-linecap="round" stroke-linejoin="round"{dash_attr}/>')


def render():
    from scenario_eval.core import evaluate, validate

    raw = json.loads(FIXTURE.read_text(encoding="utf-8"))
    source = next(s for s in raw if s["scenario_id"] == "fixture_turn")
    scenario = validate(source)
    track = next(t for t in scenario["tracks"] if t["id"] == "v1" and t["type"] == "vehicle")
    current = scenario["current"]
    states = track["states"]
    observed = [p for p in states[:current + 1] if p is not None]
    future = [p for p in states[current + 1:] if p is not None]
    if len(observed) != current + 1 or len(future) != len(states) - current - 1:
        raise ValueError("fixture_turn/v1 must have valid positions throughout this figure")
    rows = [row for row in evaluate(scenario)[0]
            if row["scenario_id"] == "fixture_turn" and row["track_id"] == "v1"]
    forecasts = {(r["horizon_s"], r["baseline"]): r for r in rows}
    expected = {(h, baseline) for h in (1, 3)
                for baseline in ("constant_position", "constant_velocity")}
    if set(forecasts) != expected:
        raise ValueError("fixture_turn/v1 needs both baselines at 1 s and 3 s")
    cp1, cp3 = (forecasts[(h, "constant_position")] for h in (1, 3))
    cv1, cv3 = (forecasts[(h, "constant_velocity")] for h in (1, 3))
    now = states[current]
    if (cp1["pred_x"], cp1["pred_y"]) != now or (cp3["pred_x"], cp3["pred_y"]) != now:
        raise ValueError("constant-position endpoints must overlap the current point")
    for h in (1, 3):
        a, b = forecasts[(h, "constant_position")], forecasts[(h, "constant_velocity")]
        if (a["truth_x"], a["truth_y"], a["elapsed_s"]) != (
                b["truth_x"], b["truth_y"], b["elapsed_s"]):
            raise ValueError("both baselines must use the same endpoint truth")

    svg = ['<svg xmlns="http://www.w3.org/2000/svg" width="1100" height="900" viewBox="0 0 1100 900" role="img" aria-labelledby="figure-title figure-desc">',
           '<title id="figure-title">Synthetic fixture: endpoint forecast evaluation for vehicle v1</title>',
           '<desc id="figure-desc">X and Y positions in meters for synthetic fixture_turn vehicle v1. Solid blue points and line are observed through the current prediction point. A dashed gray line and points are held-out future truth. A magenta ring at the current point marks both constant-position endpoints. Orange and red triangles mark constant-velocity endpoints at one and three seconds. Green diamonds mark their corresponding future truth points. Only endpoints are predicted; the lines show observed and truth states, not predicted trajectories.</desc>',
           '<rect width="1100" height="900" fill="#ffffff"/>',
           '<text x="70" y="44" font-family="Arial,sans-serif" font-size="27" font-weight="700" fill="#152336">How one endpoint forecast is evaluated</text>',
           '<text x="70" y="71" font-family="Arial,sans-serif" font-size="16" fill="#46576b">SYNTHETIC FIXTURE · fixture_turn / vehicle v1 · x/y in meters</text>',
           '<rect x="98" y="87" width="422" height="755" rx="10" fill="#fafcff" stroke="#cbd5df"/>']
    for x in (0, 5, 10):
        px, _ = point(x, 0)
        svg += [f'<line x1="{px:.2f}" y1="100" x2="{px:.2f}" y2="810" stroke="#e2e9f0"/>',
                f'<text x="{px:.2f}" y="835" text-anchor="middle" font-family="Arial,sans-serif" font-size="13" fill="#46576b">{x}</text>']
    for y in (0, 5, 10, 15, 20, 25):
        _, py = point(0, y)
        svg += [f'<line x1="130" y1="{py:.2f}" x2="480" y2="{py:.2f}" stroke="#e2e9f0"/>',
                f'<text x="117" y="{py+5:.2f}" text-anchor="end" font-family="Arial,sans-serif" font-size="13" fill="#46576b">{y}</text>']
    svg += ['<text x="305" y="867" text-anchor="middle" font-family="Arial,sans-serif" font-size="15" fill="#25364a">x (m)</text>',
            '<text x="61" y="470" transform="rotate(-90 61 470)" text-anchor="middle" font-family="Arial,sans-serif" font-size="15" fill="#25364a">y (m)</text>',
            polyline(observed, "#1769aa"), polyline([now] + future, "#7a8795", "7 6")]
    svg += [circle(*p, 3, "#1769aa") for p in observed[:-1]]
    svg += [circle(*p, 2.6, "#a9b3bf") for p in future]
    svg += [circle(*now, 12, "none", "#b03a9b", 4), circle(*now, 5, "#1769aa", "#ffffff", 2)]
    svg += [triangle(cv1["pred_x"], cv1["pred_y"], "#e58a20"),
            triangle(cv3["pred_x"], cv3["pred_y"], "#a94b3c"),
            diamond(cv1["truth_x"], cv1["truth_y"], "#24845e"),
            diamond(cv3["truth_x"], cv3["truth_y"], "#24845e")]
    labels = [(now[0], now[1], "Current + CP 1 s / 3 s", -20, -25),
              (cv1["pred_x"], cv1["pred_y"], "CV 1 s", 14, 4),
              (cv3["pred_x"], cv3["pred_y"], "CV 3 s", -82, 3),
              (cv1["truth_x"], cv1["truth_y"], "Truth 1 s", 14, -5),
              (cv3["truth_x"], cv3["truth_y"], "Truth 3 s", -92, -12)]
    for x, y, label, dx, dy in labels:
        px, py = point(x, y)
        svg.append(f'<text x="{px+dx:.2f}" y="{py+dy:.2f}" font-family="Arial,sans-serif" font-size="14" font-weight="700" fill="#25364a">{escape(label)}</text>')
    svg += ['<rect x="550" y="100" width="490" height="725" rx="12" fill="#f4f8fc"/>',
            '<text x="580" y="144" font-family="Arial,sans-serif" font-size="22" font-weight="700" fill="#152336">What the model can see</text>',
            '<line x1="580" y1="178" x2="625" y2="178" stroke="#1769aa" stroke-width="4"/>',
            '<text x="645" y="184" font-family="Arial,sans-serif" font-size="16" fill="#25364a">Observed positions through current time</text>',
            '<circle cx="602" cy="217" r="7" fill="#1769aa"/>',
            '<text x="645" y="223" font-family="Arial,sans-serif" font-size="16" fill="#25364a">Current prediction point</text>',
            '<text x="580" y="278" font-family="Arial,sans-serif" font-size="22" font-weight="700" fill="#152336">Held out for scoring</text>',
            '<line x1="580" y1="313" x2="625" y2="313" stroke="#7a8795" stroke-width="4" stroke-dasharray="7 6"/>',
            '<text x="645" y="319" font-family="Arial,sans-serif" font-size="16" fill="#25364a">Future truth positions only</text>',
            '<path d="M 602 344 L 610 352 L 602 360 L 594 352 Z" fill="#24845e"/>',
            '<text x="645" y="358" font-family="Arial,sans-serif" font-size="16" fill="#25364a">Scored truth at 1 s and 3 s</text>',
            '<text x="580" y="421" font-family="Arial,sans-serif" font-size="22" font-weight="700" fill="#152336">Endpoint predictions</text>',
            '<circle cx="602" cy="455" r="11" fill="none" stroke="#b03a9b" stroke-width="4"/>',
            '<text x="645" y="461" font-family="Arial,sans-serif" font-size="16" fill="#25364a">Constant position · 1 s and 3 s</text>',
            '<path d="M 602 485 L 611 502 L 593 502 Z" fill="#e58a20"/>',
            '<text x="645" y="500" font-family="Arial,sans-serif" font-size="16" fill="#25364a">Constant velocity · 1 s</text>',
            '<path d="M 602 525 L 611 542 L 593 542 Z" fill="#a94b3c"/>',
            '<text x="645" y="540" font-family="Arial,sans-serif" font-size="16" fill="#25364a">Constant velocity · 3 s</text>',
            '<line x1="580" y1="580" x2="1010" y2="580" stroke="#cbd5df"/>',
            '<text x="580" y="620" font-family="Arial,sans-serif" font-size="18" font-weight="700" fill="#152336">Endpoint comparison, not a path forecast</text>',
            '<text x="580" y="654" font-family="Arial,sans-serif" font-size="15" fill="#46576b">The blue and gray lines connect known states.</text>',
            '<text x="580" y="681" font-family="Arial,sans-serif" font-size="15" fill="#46576b">Only the colored endpoint markers are predictions.</text>',
            '<text x="580" y="724" font-family="Arial,sans-serif" font-size="15" fill="#46576b">Each baseline is scored against the same future truth.</text>',
            '<text x="580" y="778" font-family="Arial,sans-serif" font-size="14" fill="#46576b">Custom fixture illustration · not a Waymo benchmark</text>',
            '</svg>']
    return ("\n".join(svg) + "\n").encode("utf-8")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true", help="verify the committed SVG byte for byte")
    args = parser.parse_args()
    generated = render()
    if args.check:
        if not OUTPUT.exists() or OUTPUT.read_bytes() != generated:
            parser.exit(1, f"SVG differs from renderer: {OUTPUT}\n")
        print(f"SVG matches renderer: {OUTPUT}")
    else:
        OUTPUT.parent.mkdir(parents=True, exist_ok=True)
        OUTPUT.write_bytes(generated)
        print(OUTPUT)


if __name__ == "__main__":
    main()
