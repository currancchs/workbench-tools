"""Summarize pairs of HTTP timings without collecting or sharing request metadata."""
import argparse
import csv
import math
from pathlib import Path
from statistics import median


def read_pairs(lines):
    reader = csv.DictReader(lines)
    if reader.fieldnames != ["pair", "side", "wait_ms", "body_ms"]:
        raise ValueError("expected pair,side,wait_ms,body_ms")
    pairs = {}
    for row in reader:
        if None in row or None in row.values():
            raise ValueError("malformed row")
        pair, side = int(row["pair"]), row["side"]
        times = float(row["wait_ms"]), float(row["body_ms"])
        if pair < 1 or side not in ("A", "B") or side in pairs.setdefault(pair, {}):
            raise ValueError("expected one A and one B per positive pair number")
        if not all(math.isfinite(x) and x >= 0 for x in (*times, sum(times))):
            raise ValueError("expected finite, nonnegative durations")
        pairs[pair][side] = times
    if not pairs or any(len(row) != 2 for row in pairs.values()):
        raise ValueError("expected complete pairs")
    return pairs


def summarize(pairs):
    times = {key: [sum(row[key]) for row in pairs.values()] for key in "AB"}
    worst = max(pairs, key=lambda n: abs(sum(pairs[n]["A"]) - sum(pairs[n]["B"])))
    print(f"{len(pairs)} comparable pairs (milliseconds)")
    for key in times:
        wait, body = pairs[worst][key]
        print(f"{key}  median {median(times[key]):.1f}   "
              f"pair {worst}  wait {wait:.1f} + body {body:.1f} = {wait + body:.1f}")
    print(f"Largest gap {abs(sum(pairs[worst]['A']) - sum(pairs[worst]['B'])):.1f} ms")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("csv", type=Path)
    args = parser.parse_args()
    try:
        with args.csv.open(encoding="utf-8-sig", newline="") as file:
            summarize(read_pairs(file))
    except (ValueError, OSError, csv.Error) as error:
        parser.error(str(error))
