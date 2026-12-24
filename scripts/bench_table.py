"""Micron maps-style tables and machine-readable records for both runners."""

import json
import sys
from collections import defaultdict

from prepare import ROOT


def format_cell(value):
    if value is None:
        return "-"
    if isinstance(value, float):
        return f"{value:.2g}" if 0 < abs(value) < 0.1 else f"{value:.2f}"
    return str(value)


def table(section, columns, rows, stream):
    headings = ("op", "impl", "N", *columns)
    widths = [24, 18, 10, *[max(12, len(key) + 2) for key in columns]]
    formatted = []
    for row in rows:
        cells = [format_cell(x) for x in row]
        for i, cell in enumerate(cells):
            widths[i] = max(widths[i], len(cell) + 2)
        formatted.append(cells)

    def line(cells):
        return "".join(
            cell.ljust(w) if i < 2 else cell.rjust(w)
            for i, (cell, w) in enumerate(zip(cells, widths, strict=True))
        )

    print(f"\n[{section}]", line(headings), "-" * sum(widths), sep="\n", file=stream)
    for row in formatted:
        print(line(row), file=stream)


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
        table(section, columns, rows, stream)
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
