"""Render a readable one-worker ingestion comparison using standard-library SVG."""

import argparse
from pathlib import Path
from statistics import median
from xml.sax.saxutils import escape


ROOT = Path(__file__).resolve().parents[1]
OUTPUT = ROOT / "docs" / "figures" / "ingestion-performance.svg"
PANELS = (
    ("Ingest and validate", "23% lower", 142,
     ("64.007805041", "63.705394", "63.168061583"),
     ("48.842210167", "50.724937458", "48.956370708")),
    ("Complete internal pipeline", "18% lower", 336,
     ("82.115327166", "82.53167025", "82.009284917"),
     ("67.110574667", "69.576223708", "67.225273041")),
)
AXIS_LEFT, AXIS_RIGHT, AXIS_MAX = 244, 724, 90


def x_position(value):
    return AXIS_LEFT + float(value) / AXIS_MAX * (AXIS_RIGHT - AXIS_LEFT)


def render():
    lines = [
        '<svg xmlns="http://www.w3.org/2000/svg" width="920" height="630" viewBox="0 0 920 630" role="img" aria-labelledby="title desc">',
        '<title id="title">Faster input checks, identical results</title>',
        '<desc id="desc">Three local runs per version. Median ingest and validate time fell from 63.7 to 49.0 seconds; complete internal pipeline time fell from 82.1 to 67.2 seconds. Small dots show individual runs.</desc>',
        '<style>text{font-family:system-ui,-apple-system,BlinkMacSystemFont,"Segoe UI",sans-serif;fill:#15243a} .title{font-size:32px;font-weight:750} .subtitle{font-size:19px} .head{font-size:22px;font-weight:700} .summary{font-size:30px;font-weight:750} .change{font-size:20px;font-weight:700;fill:#075f46} .label{font-size:18px;font-weight:650} .value{font-size:23px;font-weight:750} .note{font-size:16px} .tick{font-size:16px;fill:#40536c} .axis{stroke:#53667d;stroke-width:1.5} .baseline{fill:#174ea6} .optimized{fill:#087f5b}</style>',
        '<rect width="920" height="630" fill="#fff"/>',
        '<text class="title" x="32" y="48">Faster input checks, identical results</text>',
        '<text class="subtitle" x="32" y="82">300 scenarios · 3 private shards · 1 worker · 3 runs per version</text>',
        '<rect class="baseline" x="33" y="107" width="15" height="15" rx="3"/>',
        '<text class="note" x="56" y="120">Before</text>',
        '<rect class="optimized" x="145" y="107" width="15" height="15" rx="3"/>',
        '<text class="note" x="168" y="120">After</text>',
        '<circle cx="271" cy="114" r="4" fill="#15243a"/>',
        '<text class="note" x="283" y="120">Dots: individual runs · bars: medians</text>',
    ]
    for title, change, top, before, after in PANELS:
        before_median = median(float(v) for v in before)
        after_median = median(float(v) for v in after)
        lines.extend((
            f'<rect x="20" y="{top}" width="880" height="180" rx="12" fill="#f7f9fc" stroke="#d1dbe8"/>',
            f'<text class="head" x="36" y="{top + 34}">{escape(title)}</text>',
            f'<text class="summary" x="36" y="{top + 76}">{before_median:.1f} → {after_median:.1f} s</text>',
            f'<text class="change" x="660" y="{top + 76}">{change}</text>',
        ))
        for label, css, values, mid, y in (("Before", "baseline", before, before_median, top + 103),
                                            ("After", "optimized", after, after_median, top + 150)):
            lines.extend((
                f'<text class="label" x="36" y="{y + 7}">{label}</text>',
                f'<rect class="{css}" x="{AXIS_LEFT}" y="{y - 8}" width="{x_position(mid) - AXIS_LEFT:.2f}" height="15" rx="5"/>',
                f'<text class="value" x="756" y="{y + 8}">{mid:.1f} s</text>',
            ))
            for value in values:
                lines.append(f'<circle class="{css}" cx="{x_position(value):.3f}" cy="{y + 15}" r="3.5" data-value="{value}"><title>{value} s</title></circle>')
    lines.append(f'<line class="axis" x1="{AXIS_LEFT}" y1="553" x2="{AXIS_RIGHT}" y2="553"/>')
    for value in (0, 30, 60, 90):
        x = x_position(value)
        lines.extend((
            f'<line class="axis" x1="{x:.2f}" y1="553" x2="{x:.2f}" y2="561"/>',
            f'<text class="tick" x="{x:.2f}" y="583" text-anchor="middle">{value}</text>',
        ))
    lines.extend((
        '<text class="note" x="742" y="583">Time (seconds)</text>',
        '<text class="note" x="32" y="615">Internal timing excludes Python startup · Canonical output matched exactly</text>',
        '</svg>',
    ))
    return ("\n".join(lines) + "\n").encode("utf-8")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true", help="fail if the committed SVG differs byte for byte")
    args = parser.parse_args()
    expected = render()
    if args.check:
        if not OUTPUT.is_file() or OUTPUT.read_bytes() != expected:
            parser.exit(1, f"out of date: {OUTPUT}\n")
        print(f"up to date: {OUTPUT}")
    else:
        OUTPUT.parent.mkdir(parents=True, exist_ok=True)
        OUTPUT.write_bytes(expected)
        print(f"wrote: {OUTPUT}")


if __name__ == "__main__":
    main()
