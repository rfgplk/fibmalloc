"""SVG and fixed-width tables and machine-readable records for both runners."""

import json
import sys
from collections import defaultdict
from xml.sax.saxutils import escape

from prepare import ROOT


def format_cell(value):
    if value is None:
        return "-"
    if isinstance(value, float):
        return f"{value:.2g}" if 0 < abs(value) < 0.1 else f"{value:.2f}"
    return str(value)


def table(section, headings, rows, stream, text_columns=2):
    formatted = [tuple(map(format_cell, row)) for row in rows]
    widths = [
        max(map(len, cells)) + 2 for cells in zip(headings, *formatted, strict=True)
    ]

    def line(cells):
        return (
            "│"
            + "│".join(
                f" {cell:{'<' if i < text_columns else '>'}{width - 2}} "
                for i, (cell, width) in enumerate(zip(cells, widths, strict=True))
            )
            + "│"
        )

    def rule(left, join, right):
        return left + join.join("─" * width for width in widths) + right

    print(f"\n[{section}]", rule("┌", "┬", "┐"), line(headings), sep="\n", file=stream)
    previous = None
    for cells in formatted:
        if cells[0] != previous:
            print(rule("├", "┼", "┤"), file=stream)
        print(line(cells), file=stream)
        previous = cells[0]
    print(rule("└", "┴", "┘"), file=stream)


def human(records, stream, comparison):
    title = "comparison" if comparison else "benchmark"
    print(f"=== fibmalloc {title} ===", file=stream)
    sections = defaultdict(list)
    for row in records:
        key = (row["section"], tuple(row["metrics"]))
        sections[key].append(
            (row["op"], row["impl"], row["n"], *row["metrics"].values())
        )
    for (section, columns), rows in sections.items():
        # Repeat the identity columns so timing and RSS fit in a terminal.
        for start in range(0, len(columns), 6):
            headings = ("op", "impl", "N", *columns[start : start + 6])
            cells = [row[:3] + row[3 + start : 9 + start] for row in rows]
            table(section, headings, cells, stream)
    print("\n=== done ===", file=stream)


def output(records, args):
    def write(stream):
        if args.json:
            for row in records:
                print(json.dumps(row, allow_nan=False), file=stream)
        else:
            human(records, stream, args.comparison)

    if args.output:
        args.output.parent.mkdir(exist_ok=True, parents=True)
        with args.output.open("w") as stream:
            write(stream)
    else:
        write(sys.stdout)
    if args.save:
        directory = ROOT / "benches/results"
        directory.mkdir(exist_ok=True)
        (directory / (args.save + ".json")).write_text(
            json.dumps(records, allow_nan=False, indent=2) + "\n"
        )
        with (directory / (args.save + ".bbench")).open("w") as stream:
            human(records, stream, args.comparison)


def svg_table(title, subtitle, profiles, panels, *, ranked=True):
    """Render square, contiguous cells with GitHub light and dark colors."""
    width, labels, row = 1248, 216, 40
    panel_height = (2 + len(profiles)) * row
    height = 88 + panel_height * len(panels) + 16 * (len(panels) - 1)
    colors = {
        "canvas": ("#0d1117", "#ffffff"),
        "layer": ("#161b22", "#f6f8fa"),
        "header": ("#21262d", "#eaeef2"),
        "rule": ("#30363d", "#d0d7de"),
        "text": ("#f0f6fc", "#1f2328"),
        "muted": ("#b1bac4", "#59636e"),
        "accent": ("#79c0ff", "#0969da"),
        "best": ("#125239", "#aceebb"),
        "near": ("#16372f", "#dafbe1"),
        "mid": ("#182d41", "#ddf4ff"),
        "slow": ("#272e39", "#eaeef2"),
        "last": ("#462b1c", "#fff1e5"),
    }
    scale = [
        (1, "Best", "best"),
        (1.25, "≤1.25×", "near"),
        (1.5, "≤1.5×", "mid"),
        (2, "≤2×", "slow"),
        (float("inf"), ">2×", "last"),
    ]

    def palette(index):
        return "".join(f".{key}{{fill:{pair[index]}}}" for key, pair in colors.items())

    svg = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}" role="img">',
        f"<title>{escape(title)} · {escape(subtitle)}</title>",
        "<desc>Median of seven matched rounds. "
        + (
            "Bold numbers mark the minimum in each column."
            if ranked
            else "RSS includes allocator and benchmark storage."
        )
        + "</desc>",
        "<style>",
        "text {font-family:'IBM Plex Sans',-apple-system,BlinkMacSystemFont,'Segoe UI',sans-serif;font-variant-numeric:tabular-nums}",
        palette(0),
        "@media (prefers-color-scheme:light) {" + palette(1) + "}",
        "</style>",
    ]

    def box(x, y, w, h, color):
        svg.append(f'<rect x="{x}" y="{y}" width="{w}" height="{h}" class="{color}"/>')

    def text(x, y, value, *, size=17, color="text", bold=False, anchor="start"):
        svg.append(
            f'<text x="{x}" y="{y}" text-anchor="{anchor}" font-size="{size}" '
            f'font-weight="{600 if bold else 400}" class="{color}">{escape(value)}</text>'
        )

    box(0, 0, width, height, "canvas")
    box(0, 0, width, 88, "layer")
    text(16, 34, title, size=24)
    text(16, 64, subtitle, color="muted")
    if ranked:
        x = width - 16 - 88 * len(scale)
        text(
            x, 27, "Relative to the lowest value in each column", size=16, color="muted"
        )
        for _, legend, color in scale:
            box(x, 38, 88, 32, color)
            text(x + 44, 60, legend, size=16, anchor="middle", bold=color == "best")
            x += 88

    # Keep the two panels aligned. Reserve extra width for long tail latencies.
    widths = []
    for _, groups in panels:
        col = 0
        for _, columns in groups:
            for _, digits, values in columns:
                if col == len(widths):
                    widths.append(6)
                widths[col] = max(widths[col], len(f"{max(values):,.{digits}f}"))
                col += 1
    edges = [
        labels + (width - labels) * sum(widths[:i]) // sum(widths)
        for i in range(len(widths) + 1)
    ]
    for index, (heading, groups) in enumerate(panels):
        top = 88 + index * (panel_height + 16)
        body = top + row * 2
        box(0, top, width, panel_height, "layer")
        box(0, top + row, width, row, "header")
        text(16, top + 26, heading, bold=True, color="accent")
        text(16, top + row + 26, "Allocator", bold=True)
        for i, profile in enumerate(profiles):
            text(
                16,
                body + i * row + 26,
                profile,
                color="accent" if not i else "text",
                bold=not i,
            )
        box(0, body, 4, row, "accent")
        col = 0
        for caption, columns in groups:
            left = edges[col]
            text(left + 16, top + 26, caption, bold=True)
            for column, digits, values in columns:
                x, end = edges[col : col + 2]
                col += 1
                text(end - 12, top + row + 26, column, anchor="end", bold=True, size=16)
                best = min(values)
                for i, value in enumerate(values):
                    y = body + i * row
                    if ranked:
                        fill = next(
                            color for limit, _, color in scale if value <= limit * best
                        )
                        box(x, y, end - x, row, fill)
                    number = f"{value:,.{digits}f}"
                    font = min(17, int((end - x - 18) / (0.58 * len(number))))
                    text(
                        end - 12,
                        y + 26,
                        number,
                        size=font,
                        bold=ranked and value == best,
                        anchor="end",
                    )
                box(x, top + row, 1, panel_height - row, "rule")
            box(left, top, 2, panel_height, "rule")
        for i in range(len(profiles) + 1):
            box(0, body + i * row - 1, width, 1, "rule")
    return "\n".join([*svg, "</svg>", ""])
