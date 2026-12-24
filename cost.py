#!/usr/bin/env python3
"""Compare the cost of a task across Claude models.

Prices are in US cents per million tokens, so tokens * price is a whole number
of 1e-8 dollars. All arithmetic is integer arithmetic, with no rounding.
"""
import argparse
import json
import re
import sys

# Sourced Dec 2026: https://www.anthropic.com/claude-opus-5-6-and-sonnet-5-6
# None means no price was available. Keep in step with MODELS in index.html.
MODELS = (
    {"name": "Opus 5.6", "input": 400, "output": 2000, "cache_read": 20},
    {"name": "Sonnet 5.6", "input": 200, "output": 1000, "cache_read": 10},
    {"name": "Opus 5.6 Fast mode", "input": 800, "output": 4000, "cache_read": None},
)

UNITS_PER_DOLLAR = 100_000_000
MAX_DIGITS = 15

# Plain digits, thousands grouping (1,000,000) or Indian grouping (10,00,000),
# with "," or "_" used consistently. "1,5" is rejected, not read as 15.
COUNT_RE = re.compile(
    r"[0-9]+"
    r"|[0-9]{1,3}(?:([,_])[0-9]{3})(?:\1[0-9]{3})*"
    r"|[0-9]{1,2}(?:([,_])[0-9]{2})(?:\2[0-9]{2})*\2[0-9]{3}"
)


def parse_count(text):
    """Turn user text into a non-negative whole number, or raise ValueError."""
    text = text.strip()
    if COUNT_RE.fullmatch(text):
        digits = text.replace(",", "").replace("_", "")
        if len(digits) <= MAX_DIGITS:
            return int(digits)
    raise ValueError(f"not a whole number of 0 or more: {text!r}")


def calculate(input_tokens=0, output_tokens=0, cache_read_tokens=0, tasks=1):
    """Return one dict per model. Costs are integers in 1e-8 dollars.

    Token counts are per task. A model has cost None if the task uses a token
    type it has no price for. "cheapest" is never set when every cost is zero.
    """
    used = {"input": input_tokens, "output": output_tokens,
            "cache_read": cache_read_tokens}
    if min(*used.values(), tasks) < 0:
        raise ValueError("counts cannot be negative")

    rows = []
    for model in MODELS:
        if any(n and model[kind] is None for kind, n in used.items()):
            per_task = None
        else:
            per_task = sum(n * model[kind] for kind, n in used.items() if n)
        total = None if per_task is None else per_task * tasks
        rows.append({"name": model["name"], "per_task": per_task, "total": total})

    # Ranked by per-task cost, so the answer still shows when tasks is 0.
    lowest = min((r["per_task"] for r in rows if r["per_task"] is not None),
                 default=None)
    for row in rows:
        row["cheapest"] = bool(lowest) and row["per_task"] == lowest
    return rows


def format_usd(units):
    """Exact dollar string with 2 to 8 decimals, e.g. $1,234.50."""
    if units is None:
        return "n/a"
    dollars, fraction = divmod(units, UNITS_PER_DOLLAR)
    decimals = f"{fraction:08d}".rstrip("0").ljust(2, "0")
    return f"${dollars:,}.{decimals}"


def _count_arg(text):
    try:
        return parse_count(text)
    except ValueError as error:
        raise argparse.ArgumentTypeError(str(error))


def main(argv=None):
    parser = argparse.ArgumentParser(
        description="Compare cost per task and total cost across Claude models.",
        epilog="Token counts are per task. Input tokens means uncached input; "
               "count cache reads separately. Cache writes are not included. "
               "Prices sourced Dec 2026 and can change.",
    )
    parser.add_argument("-i", "--input", type=_count_arg, default=0, metavar="N",
                        help="uncached input tokens per task (default: 0)")
    parser.add_argument("-o", "--output", type=_count_arg, default=0, metavar="N",
                        help="output tokens per task (default: 0)")
    parser.add_argument("-c", "--cache-read", type=_count_arg, default=0,
                        metavar="N", help="cache-read tokens per task (default: 0)")
    parser.add_argument("-t", "--tasks", type=_count_arg, default=1, metavar="N",
                        help="number of tasks (default: 1)")
    parser.add_argument("--json", action="store_true",
                        help="print JSON, with costs as exact dollar strings")
    args = parser.parse_args(argv)

    rows = calculate(args.input, args.output, args.cache_read, args.tasks)

    if args.json:
        def plain(units):
            return None if units is None else format_usd(units)[1:].replace(",", "")
        print(json.dumps([
            {"model": r["name"], "per_task_usd": plain(r["per_task"]),
             "total_usd": plain(r["total"]), "cheapest": r["cheapest"]}
            for r in rows], indent=2))
        return 0

    table = [("Model", "Per task", "Total", "")] + [
        (r["name"], format_usd(r["per_task"]), format_usd(r["total"]),
         "cheapest" if r["cheapest"] else "")
        for r in rows]
    widths = [max(len(line[i]) for line in table) for i in range(3)]
    for name, per_task, total, mark in table:
        print(f"{name:<{widths[0]}}  {per_task:>{widths[1]}}  "
              f"{total:>{widths[2]}}  {mark}".rstrip())
    if any(r["per_task"] is None for r in rows):
        print("\nn/a: no cache-read price is available for this model.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
