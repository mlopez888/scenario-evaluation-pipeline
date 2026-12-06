"""Render the published one-worker ingestion timing dot plot with stdlib only."""

import argparse
from pathlib import Path
from statistics import median
from xml.sax.saxutils import escape


ROOT = Path(__file__).resolve().parents[1]
OUTPUT = ROOT / "docs" / "figures" / "ingestion-performance.svg"
PANELS = (
    ("Ingestion", "23.2% lower", 130, 198,
     (("Baseline", ("64.007805041", "63.705394", "63.168061583")),
      ("Optimized", ("48.842210167", "50.724937458", "48.956370708")))),
    ("Internal end-to-end", "18.1% lower", 310, 378,
     (("Baseline", ("82.115327166", "82.53167025", "82.009284917")),
      ("Optimized", ("67.110574667", "69.576223708", "67.225273041")))),
)


def x_position(value):
    return 230 + (float(value) - 40) * 9.6  # Shared 40–90 s scale, 480 px.


def render():
    lines = [
        '<svg xmlns="http://www.w3.org/2000/svg" width="1000" height="530" viewBox="0 0 1000 530" role="img" aria-labelledby="title desc">',
        '<title id="title">One-worker CRC32C ingestion profile</title>',
        '<desc id="desc">Two dot-plot panels compare three baseline and three optimized local samples for ingestion and internal end-to-end time. Diamonds mark medians.</desc>',
        '<style>text{font-family:system-ui,-apple-system,sans-serif;fill:#17233b} .title{font-size:20px;font-weight:700} .head{font-size:16px;font-weight:700} .body{font-size:13px} .small{font-size:11px} .axis{stroke:#9aa8bc;stroke-width:1} .grid{stroke:#e3e9f2;stroke-width:1} .baseline{fill:#255da8} .optimized{fill:#bd5a20}</style>',
        '<rect width="1000" height="530" fill="#fff"/>',
        '<text class="title" x="30" y="34">CRC32C ingestion profile</text>',
        '<text class="body" x="30" y="56">One worker · first 100 records from each of three private validation shards · 300 accepted scenarios</text>',
    ]
    for title, change, baseline_y, optimized_y, rows in PANELS:
        top = baseline_y - 51
        lines.extend((
            f'<rect x="20" y="{top}" width="960" height="166" rx="8" fill="#f8fafd" stroke="#dce4ef"/>',
            f'<text class="head" x="36" y="{top + 25}">{escape(title)}</text>',
            f'<text class="body" x="760" y="{top + 25}">{change} median</text>',
        ))
        for label, values in rows:
            y = baseline_y if label == "Baseline" else optimized_y
            css = "baseline" if label == "Baseline" else "optimized"
            mid = median(float(v) for v in values)
            median_label = next(v for v in values if float(v) == mid)
            lines.append(f'<text class="body" x="36" y="{y + 4}">{label}</text>')
            for value, offset in zip(values, (-11, 0, 11)):
                lines.append(f'<circle class="{css}" cx="{x_position(value):.3f}" cy="{y + offset}" r="4.5" data-value="{value}"><title>{value} s</title></circle>')
            mx = x_position(median_label)
            my = y - 24
            lines.append(f'<path class="{css}" d="M {mx:.3f} {my-7} L {mx+7:.3f} {my} L {mx:.3f} {my+7} L {mx-7:.3f} {my} Z"><title>Median {median_label} s</title></path>')
            lines.append(f'<text class="small" x="230" y="{y + 29}">samples: {" · ".join(values)} s</text>')
            lines.append(f'<text class="body" x="760" y="{y + 4}">median {median_label} s</text>')
    lines.append('<line class="axis" x1="230" y1="453" x2="710" y2="453"/>')
    for value in range(40, 91, 10):
        x = x_position(value)
        lines.append(f'<line class="axis" x1="{x:.3f}" y1="453" x2="{x:.3f}" y2="459"/>')
        lines.append(f'<text class="small" x="{x:.3f}" y="475" text-anchor="middle">{value}</text>')
    lines.extend((
        '<text class="body" x="470" y="495" text-anchor="middle">Seconds · shared horizontal scale</text>',
        '<text class="small" x="30" y="518">Local measurements · circles: individual runs · diamonds: medians · internal timer excludes interpreter startup</text>',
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
