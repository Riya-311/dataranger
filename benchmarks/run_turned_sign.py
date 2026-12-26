"""Turned signs: one day's refunds arrive without their minus sign, next to days where refunds really came back.

The source gets a history of negative refunds (about 3% of the rows, spread over all channels), and every instance
holds the default mix plus two `turned_sign` errors and two `refund_reversals` decoys (inject.SIGN_MIX). The gate runs
at the default threshold; nothing is calibrated here. Usage: python benchmarks/run_turned_sign.py [n_small=150] [output]
"""
import json
import sys
from collections import Counter
from multiprocessing import Pool

from dataranger.bench import generate, inject
from dataranger.bench.inject import SIGN_MIX
from dataranger.patrol import DEFAULT_LAMBDA
from dataranger.repair.agent import run
from dataranger.repair.gate import decide


def outcome(rec) -> str:
    c = decide(rec, "verified", DEFAULT_LAMBDA)
    if c is None:
        return "to a person"
    what = "left alone" if c["action"] == "none" else "fixed"
    return what if c["correct"] else what + ", wrong"


def one(seed):
    counts = Counter()
    for r in run(inject(generate(seed, "small"), mix=SIGN_MIX)):
        if not r["table_level"]:
            for k in r["kinds"]:
                counts[k, outcome(r)] += 1
    return counts


if __name__ == "__main__":
    n = int(sys.argv[1]) if len(sys.argv) > 1 else 150
    with Pool() as pool:
        total = sum(pool.imap_unordered(one, range(1, n + 1)), Counter())
    out = {}
    for (kind, what), c in sorted(total.items()):
        out.setdefault(kind, {})[what] = c
    for kind, row in out.items():
        print(f"{kind:22s} " + ", ".join(f"{what} {c}" for what, c in row.items()))
    with open(sys.argv[2] if len(sys.argv) > 2 else "results/turned_sign_summary.json", "w") as f:
        json.dump({"instances": n, "threshold": DEFAULT_LAMBDA, "outcomes": out}, f, indent=1)
