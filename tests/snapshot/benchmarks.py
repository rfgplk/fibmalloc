"""Regression checks for the hosted comparison traces and published tables."""

import io
import json
import sys
import unittest
from pathlib import Path
from unittest.mock import patch
from xml.etree import ElementTree

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts"))
import bench
import bench_table
import rebake_benches as report


class WorkerBenchmarks(unittest.TestCase):
    def test_worker_cpus(self):
        with (
            patch.object(bench.os, "sched_getaffinity", return_value=set(range(16))),
            patch.object(bench, "core", side_effect=lambda cpu: cpu % 8),
        ):
            cpus = bench.worker_cpus(15, 14, 16)
            self.assertEqual(cpus, list(reversed(range(16))))
            self.assertEqual(cpus[:8], bench.worker_cpus(15, 14, 8))

    def test_serial_bulk(self):
        rows = json.loads((report.RESULTS / "serial-bulk.json").read_text())
        first = rows[0]
        self.assertEqual(first["n"], 262144)
        sample = first["samples"][0]
        self.assertEqual(sample["n"] * sample["block_bytes"], 1 << 30)
        self.assertEqual(sample["chunk_bytes"], 256 << 20)
        self.assertEqual(sample["workers"], 8)
        for key, value in bench.bulk_metrics(first["samples"]).items():
            self.assertEqual(value, first["metrics"][key])
        for key, value in (
            ("n", 262143),
            ("workers", 16),
            ("block_bytes", 1024),
            ("chunk_bytes", 256000000),
            ("chunk_ns", sample["chunk_ns"][:-1]),
            ("rss_kib", sample["rss_kib"][:-1]),
            ("peak_kib", sample["peak_kib"] - 1),
            ("ns", sample["ns"] + 1),
        ):
            with self.subTest(key=key), self.assertRaises(ValueError):
                bench.bulk_metrics([{**sample, key: value}])

    def test_sixteen(self):
        rows = json.loads((report.RESULTS / "workers-16.json").read_text())
        measured = [row for row in rows if "samples" in row]
        expected = {
            (trace, bench.LABELS.get(profile, profile))
            for trace in bench.MANY_TRACES
            for profile in report.PROFILES
        }
        self.assertCountEqual(((row["op"], row["impl"]) for row in measured), expected)
        for row in measured:
            self.assertEqual(len(set(row["cpus"])), 16)
            self.assertEqual(len(row["samples"]), report.ROUNDS)
            self.assertTrue(all(s["workers"] == 16 for s in row["samples"]))

    def test_tables(self):
        rows = json.loads((report.RESULTS / "serial-bulk.json").read_text())
        stream = io.StringIO()
        bench_table.human(rows, stream, True)
        self.assertIn("free 4 ms", stream.getvalue())
        self.assertIn("RSS #4 MiB", stream.getvalue())
        for part in stream.getvalue().split("\n\n")[1:-1]:
            self.assertEqual(len({len(line) for line in part.splitlines()[1:]}), 1)
        for name in (
            "workers-16",
            "workers-16-cycles",
            "serial-bulk",
            "serial-bulk-memory",
        ):
            svg = ElementTree.parse(report.CHARTS / (name + ".svg"))
            self.assertFalse(svg.findall(".//{*}rect[@rx]"))
            for profile in report.PROFILES:
                self.assertIn(report.label(profile), list(svg.getroot().itertext()))


if __name__ == "__main__":
    unittest.main()
