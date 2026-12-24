import contextlib
import io
import json
import re
import shutil
import subprocess
import sys
import unittest
from pathlib import Path

import cost

HERE = Path(__file__).resolve().parent
M = 1_000_000
D = cost.UNITS_PER_DOLLAR


def run_main(*argv):
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        code = cost.main(list(argv))
    return code, out.getvalue()


class CalculateTests(unittest.TestCase):
    def test_list_prices(self):
        for kwargs, expected in (
            ({"input_tokens": M}, [4 * D, 2 * D, 8 * D]),
            ({"output_tokens": M}, [20 * D, 10 * D, 40 * D]),
            ({"cache_read_tokens": M}, [D // 5, D // 10, None]),
        ):
            with self.subTest(**kwargs):
                self.assertEqual(
                    [r["per_task"] for r in cost.calculate(**kwargs)], expected)

    def test_combined_and_total(self):
        opus, sonnet, fast = cost.calculate(10_000, 2_000, 50_000, 100)
        self.assertEqual(cost.format_usd(opus["per_task"]), "$0.09")
        self.assertEqual(cost.format_usd(opus["total"]), "$9.00")
        self.assertEqual(cost.format_usd(sonnet["per_task"]), "$0.045")
        self.assertEqual(cost.format_usd(sonnet["total"]), "$4.50")
        self.assertIsNone(fast["total"])
        self.assertEqual([r["cheapest"] for r in (opus, sonnet, fast)],
                         [False, True, False])

    def test_zero_usage_has_no_cheapest(self):
        rows = cost.calculate()
        self.assertEqual([r["per_task"] for r in rows], [0, 0, 0])
        self.assertFalse(any(r["cheapest"] for r in rows))

    def test_zero_tasks_still_ranks(self):
        rows = cost.calculate(input_tokens=1, tasks=0)
        self.assertEqual([r["total"] for r in rows], [0, 0, 0])
        self.assertEqual([r["cheapest"] for r in rows], [False, True, False])

    def test_negative_rejected(self):
        with self.assertRaises(ValueError):
            cost.calculate(tasks=-1)


class ParseAndFormatTests(unittest.TestCase):
    def test_accepted(self):
        for text, value in (("0", 0), (" 42 ", 42), ("1,000,000", M),
                            ("10,00,000", M), ("1_000", 1000)):
            with self.subTest(text=text):
                self.assertEqual(cost.parse_count(text), value)

    def test_rejected(self):
        for text in ("", "-1", "1.5", "1e6", "1,5", "1,00", "1,000_000",
                     "abc", "1" * 16):
            with self.subTest(text=text):
                with self.assertRaises(ValueError):
                    cost.parse_count(text)

    def test_format(self):
        self.assertEqual(cost.format_usd(0), "$0.00")
        self.assertEqual(cost.format_usd(10), "$0.0000001")
        self.assertEqual(cost.format_usd(1234 * D + D // 2), "$1,234.50")
        self.assertEqual(cost.format_usd(None), "n/a")


class CliTests(unittest.TestCase):
    def test_table(self):
        code, out = run_main("-i", "1,000,000", "-t", "3")
        self.assertEqual(code, 0)
        self.assertRegex(out, r"Sonnet 5\.6 +\$2\.00 +\$6\.00 +cheapest")

    def test_json(self):
        _, out = run_main("-c", "1000000", "--json")
        opus, sonnet, fast = json.loads(out)
        self.assertEqual(opus["total_usd"], "0.20")
        self.assertTrue(sonnet["cheapest"])
        self.assertIsNone(fast["total_usd"])

    def test_help_and_bad_input(self):
        def run(*args):
            return subprocess.run(
                [sys.executable, str(HERE / "cost.py"), *args],
                capture_output=True, text=True)

        shown = run("--help")
        self.assertEqual(shown.returncode, 0)
        for flag in ("--input", "--output", "--cache-read", "--tasks", "--json"):
            self.assertIn(flag, shown.stdout)
        bad = run("--input", "-5")
        self.assertEqual(bad.returncode, 2)
        self.assertIn("error", bad.stderr)


@unittest.skipUnless(shutil.which("node"), "node is needed to run the web script")
class WebParityTests(unittest.TestCase):
    """Runs the script from index.html in Node and compares it with cost.py."""

    CASES = [
        (0, 0, 0, 1), (10_000, 2_000, 0, 100), (10_000, 2_000, 50_000, 100),
        (0, 0, 1, 1), (1, 0, 0, 0), (123_457, 7_891, 999_999, 12_345),
        (10**15 - 1, 10**15 - 1, 0, 10**15 - 1),
    ]
    TEXTS = ["0", " 42 ", "1,000,000", "10,00,000", "1_000", "-1", "1.5",
             "1e6", "1,5", "1,000_000", "abc", "1" * 16]

    def test_web_matches_cli(self):
        html = (HERE / "index.html").read_text(encoding="utf-8")
        script = re.search(r"<script>(.*)</script>", html, re.S).group(1)
        # A minimal stand-in for the page so the script can load.
        stub = """
const fields = {};
const document = { getElementById: id => fields[id] ??= {
  value: "", labels: [{ textContent: id }],
  setAttribute() {}, addEventListener() {} } };
"""
        probe = f"""
const cases = {json.dumps([[str(n) for n in c] for c in self.CASES])};
console.log(JSON.stringify({{
  rows: cases.map(c => calculate(...c.map(BigInt)).map(
    r => [r.model.name, formatUsd(r.perTask), formatUsd(r.total), r.cheapest])),
  parsed: {json.dumps(self.TEXTS)}.map(t => String(parseCount(t))),
}}));
"""
        done = subprocess.run(["node"], input=stub + script + probe,
                              capture_output=True, text=True)
        self.assertEqual(done.returncode, 0, done.stderr)
        web = json.loads(done.stdout)

        expected = [
            [[r["name"], cost.format_usd(r["per_task"]),
              cost.format_usd(r["total"]), r["cheapest"]]
             for r in cost.calculate(*case)]
            for case in self.CASES]
        self.assertEqual(web["rows"], expected)

        def parsed(text):
            try:
                return str(cost.parse_count(text))
            except ValueError:
                return "null"
        self.assertEqual(web["parsed"], [parsed(t) for t in self.TEXTS])

    def test_no_external_resources(self):
        html = (HERE / "index.html").read_text(encoding="utf-8")
        self.assertIsNone(re.search(r"<(script|link|img)[^>]+(src|href)=", html))
        self.assertNotIn("@import", html)


if __name__ == "__main__":
    unittest.main()
