"""Inject known data-quality issues into the warehouse copy and record the correct fix for each.

Six error types plus decoys. A decoy is an unusual but real pattern: it is applied to the
source as well as the warehouse, so the correct response is to leave the data alone.
"""
from __future__ import annotations

from dataclasses import asdict, dataclass, field

import numpy as np
import pandas as pd

from .tables import Instance

ERROR_TYPES = ["duplicates", "versioned_duplicates", "late_partition", "schema_drift", "broken_refs", "unit_scale", "silent_drop",
               "partial_late", "rekeyed_duplicates"]
DECOY_TYPES = ["volume_spike", "big_ticket_day", "refund_reversals"]
# Harder families, not in the default mix (Section 6.8 of the paper): two errors in one partition,
# repeated out-of-order adjustments, and wrong data that preserves every count and sum.
# `swapped_amounts` (issue #87) is the simplest member of that last family: it reconciles at the
# n/amount level and needs an extra control measure (hash_total) to be caught at all.
HARD_TYPES = ["compound", "multi_version", "category_relabel", "swapped_amounts"]
# Refunds: these two add a history of negative refunds to the source, so they are in a mix of their own and
# leave every case of the other mixes as it was. One is the error, the other the same picture for a real reason.
SIGN_TYPES = ["turned_sign", "refund_reversals"]

# The decision a careful engineer would make for each type.
EXPECTED = {
    "duplicates": ("dedupe", "auto"),
    "versioned_duplicates": ("dedupe_keep_latest", "auto"),
    "late_partition": ("reload_partition", "auto"),
    "schema_drift": ("remap_column", "escalate"),
    "broken_refs": ("quarantine", "escalate"),
    "unit_scale": ("rescale", "auto"),
    "silent_drop": ("reload_partition", "auto"),
    "partial_late": ("reload_partition", "auto"),
    "rekeyed_duplicates": ("dedupe_business", "auto"),
    "volume_spike": ("none", "none"),
    "big_ticket_day": ("none", "none"),
    "compound": ("dedupe_then_rescale", "auto"),
    "multi_version": ("reload_partition", "auto"),
    "category_relabel": ("reload_partition", "auto"),
    "swapped_amounts": ("reload_partition", "escalate"),
    "missing_manifest": ("none", "escalate"),
    "turned_sign": ("flip_sign", "auto"),
    "refund_reversals": ("none", "none"),
}
HARD_MIX = {**{"duplicates": 2, "versioned_duplicates": 2, "late_partition": 2, "schema_drift": 1, "broken_refs": 2,
               "unit_scale": 2, "silent_drop": 2, "partial_late": 2, "rekeyed_duplicates": 2, "volume_spike": 2, "big_ticket_day": 2},
            "compound": 2, "multi_version": 2, "category_relabel": 2, "swapped_amounts": 2}

DEFAULT_MIX = {"duplicates": 2, "versioned_duplicates": 2, "late_partition": 2, "schema_drift": 1, "broken_refs": 2,
               "unit_scale": 2, "silent_drop": 2, "partial_late": 2, "rekeyed_duplicates": 2,
               "volume_spike": 2, "big_ticket_day": 2}
SIGN_MIX = {**DEFAULT_MIX, "turned_sign": 2, "refund_reversals": 2}


@dataclass
class Issue:
    issue_id: str
    kind: str
    table: str
    partition: str | None  # ISO date, or None for table-level issues
    decoy: bool
    fix: dict
    decision: str  # auto | escalate | none
    detail: dict = field(default_factory=dict)


@dataclass
class Case:
    """A benchmark case: the source of record, the dirty warehouse, and the answer key."""

    instance: Instance
    source: dict[str, pd.DataFrame]
    warehouse: dict[str, pd.DataFrame]
    issues: list[Issue]
    manifest: pd.DataFrame | None = None  # control totals the source publishes per partition

    def answer_key(self) -> list[dict]:
        return [asdict(i) for i in self.issues]


def inject(inst: Instance, mix: dict | None = None, seed: int | None = None, warmup: int = 14,
           p_stale: float = 0.15, p_corrupt: float = 0.0, p_missing: float = 0.0, category_totals: bool = False,
           extra_measures: bool = False) -> Case:
    """`p_corrupt` is the chance that an errored partition's control totals are themselves corrupt:
    computed downstream of the error, from the warehouse copy, so they agree with the wrong data.
    `p_missing` is the chance that a partition's control totals were never published at all.
    `category_totals` makes the source publish totals per channel and category as well as per channel.
    `extra_measures` (issue #87) makes the source also publish a hash_total, a distinct customer
    count, and min/max amount per day, the only way `swapped_amounts` is caught."""
    mix = dict(DEFAULT_MIX if mix is None else mix)
    rng = np.random.default_rng(inst.seed * 1000 + 7 if seed is None else seed)
    src = inst.clean_warehouse()
    kinds = [k for k, n in mix.items() for _ in range(n)]
    partition_kinds = [k for k in kinds if k != "schema_drift"]
    days = inst.days[warmup:]
    if len(partition_kinds) > len(days):
        raise ValueError("more partition-level issues than available days")
    chosen = rng.choice(len(days), len(partition_kinds), replace=False)
    slots = {i: days[j] for i, j in enumerate(chosen)}
    issues: list[Issue] = []

    # 1. Decoys change the source (they are real events), so apply them before copying.
    txn = src["transactions"]
    if set(kinds) & set(SIGN_TYPES):  # separate stream: about 3% of every day's rows are refunds, kept as negatives
        rrng = np.random.default_rng((inst.seed * 1000 + 7 if seed is None else seed) + 55_555)
        refund = rrng.random(len(txn)) < 0.03
        txn.loc[refund, "category"] = "refund"
        txn.loc[refund, "amount"] = -txn.loc[refund, "amount"]
    next_id = int(txn["txn_id"].max()) + 1
    for i, k in enumerate(partition_kinds):
        if k not in DECOY_TYPES:
            continue
        d = slots[i]
        day = txn[txn["txn_date"] == d]
        if k == "volume_spike":  # a promotion day: many more ordinary transactions
            factor = float(rng.uniform(1.8, 2.6))
            extra = day.sample(int(len(day) * (factor - 1)), replace=True, random_state=int(rng.integers(1 << 30))).copy()
            extra["txn_id"] = np.arange(next_id, next_id + len(extra), dtype=np.int64)
            extra["amount"] = np.round(extra["amount"].to_numpy() * rng.lognormal(0, 0.2, len(extra)), 2)
            next_id += len(extra)
            txn = pd.concat([txn, extra], ignore_index=True)
            detail = {"volume_factor": round(factor, 2)}
        elif k == "refund_reversals":  # refunds that failed are paid back: positive, and real in the source
            idx = day.index[day["category"] == "refund"]
            txn.loc[idx, "amount"] = -txn.loc[idx, "amount"]
            detail = {"rows_changed": int(len(idx))}
        else:  # a big-ticket day: real travel bookings push amounts up
            idx = day.sample(frac=float(rng.uniform(0.25, 0.4)), random_state=int(rng.integers(1 << 30))).index
            txn.loc[idx, "category"] = inst.meta.get("big_ticket_category", "travel")
            txn.loc[idx, "amount"] = np.round(inst.meta.get("big_ticket_amount", 320) * rng.lognormal(0.3, 0.5, len(idx)), 2)
            detail = {"rows_changed": int(len(idx))}
        issues.append(Issue(f"I{len(issues)+1:02d}", k, "transactions", d.isoformat(), True,
                            {"action": "none"}, "none", detail))
    src["transactions"] = txn.sort_values("txn_id", ignore_index=True)

    # 2. Errors change only the warehouse copy.
    wh = {k: v.copy() for k, v in src.items()}
    t = wh["transactions"]
    n_cust = int(src["customers"]["customer_id"].max())
    for i, k in enumerate(partition_kinds):
        if k in DECOY_TYPES:
            continue
        d = slots[i]
        mask = t["txn_date"] == d
        action, decision = EXPECTED[k]
        fix = {"action": action, "partition": d.isoformat()}
        if k == "duplicates":  # a retried load appends part of the partition again
            frac = float(rng.uniform(0.002, 0.08))
            dup = t[mask].sample(frac=frac, random_state=int(rng.integers(1 << 30)))
            t = pd.concat([t, dup], ignore_index=True)
            fix["key"] = "txn_id"
            detail = {"rows_added": int(len(dup))}
        elif k == "versioned_duplicates":
            # Settlement adjustments re-sent rows under the same key. The warehouse first loaded the
            # pre-adjustment amount; the settled version was appended later. Keeping the first copy
            # clears the duplicate-key alert and leaves the wrong amounts.
            idx = t[mask].sample(frac=float(rng.uniform(0.005, 0.05)), random_state=int(rng.integers(1 << 30))).index
            settled = t.loc[idx].copy()
            f_adj = rng.uniform(0.85, 1.15, len(idx))
            f_adj = np.where(np.abs(f_adj - 1) < 0.01, 1.02, f_adj)
            t.loc[idx, "amount"] = np.round(t.loc[idx, "amount"].to_numpy() * f_adj, 2)
            t = pd.concat([t, settled], ignore_index=True)
            fix.update({"key": "txn_id", "keep": "last"})
            detail = {"rows_adjusted": int(len(idx))}
        elif k == "late_partition":  # the file arrived after the job ran
            detail = {"rows_missing": int(mask.sum())}
            t = t[~mask]
        elif k == "broken_refs":  # a bad key mapping points rows at customers that do not exist
            idx = t[mask].sample(frac=float(rng.uniform(0.005, 0.03)), random_state=int(rng.integers(1 << 30))).index
            t.loc[idx, "customer_id"] = t.loc[idx, "customer_id"] + 10 * n_cust
            fix["rows"] = sorted(int(x) for x in t.loc[idx, "txn_id"])
            detail = {"rows_affected": int(len(idx))}
        elif k == "unit_scale":  # one upstream channel started sending cents
            ch = str(rng.choice(inst.meta.get("scale_channels", ["card", "ach", "p2p"])))
            sel = mask & (t["channel"] == ch)
            t.loc[sel, "amount"] = np.round(t.loc[sel, "amount"] * 100, 2)
            fix.update({"factor": 0.01, "where": {"channel": ch}})
            detail = {"channel": ch, "rows_affected": int(sel.sum())}
        elif k == "turned_sign":  # the feed sent one day's refunds without their minus sign
            sel = mask & (t["category"] == "refund")
            t.loc[sel, "amount"] = -t.loc[sel, "amount"]
            fix["where"] = {"category": "refund"}
            detail = {"category": "refund", "rows_affected": int(sel.sum())}
        elif k == "silent_drop":  # a join change quietly drops one slice of the partition
            col = str(rng.choice(["category", "channel"]))
            options = t.loc[mask, col].value_counts()
            options = options[(options / mask.sum()).between(0.015, 0.2)]
            val = str(rng.choice(options.index)) if len(options) else str(t.loc[mask, col].mode()[0])
            sel = mask & (t[col] == val)
            detail = {"dropped": {col: val}, "rows_missing": int(sel.sum()), "share": round(float(sel.sum() / mask.sum()), 3)}
            t = t[~sel]
        elif k == "partial_late":  # the job ran before the last rows of the day landed
            frac = float(rng.uniform(0.003, 0.05))
            late = t[mask].sort_values("txn_id").tail(max(1, int(mask.sum() * frac))).index
            detail = {"rows_missing": int(len(late)), "share": round(frac, 4)}
            t = t.drop(late)
        elif k == "rekeyed_duplicates":  # a retry re-sent rows under new keys, so key checks pass
            dup = t[mask].sample(frac=float(rng.uniform(0.002, 0.05)), random_state=int(rng.integers(1 << 30))).copy()
            start = int(t["txn_id"].max()) + 1_000_000
            dup["txn_id"] = np.arange(start, start + len(dup), dtype=np.int64)
            t = pd.concat([t, dup], ignore_index=True)
            fix["key"] = ["customer_id", "amount", "category", "channel"]
            detail = {"rows_added": int(len(dup))}
        elif k == "compound":  # a retried load appended part of the partition AND one channel switched to cents
            frac = float(rng.uniform(0.002, 0.08))
            dup = t[mask].sample(frac=frac, random_state=int(rng.integers(1 << 30)))
            t = pd.concat([t, dup], ignore_index=True)
            mask = t["txn_date"] == d
            ch = str(rng.choice(inst.meta.get("scale_channels", ["card", "ach", "p2p"])))
            sel = mask & (t["channel"] == ch)
            t.loc[sel, "amount"] = np.round(t.loc[sel, "amount"] * 100, 2)
            fix.update({"steps": [{"action": "dedupe", "key": "txn_id"}, {"action": "rescale", "factor": 0.01, "where": {"channel": ch}}]})
            detail = {"rows_added": int(len(dup)), "channel": ch, "rows_rescaled": int(sel.sum())}
        elif k == "multi_version":
            # Settlement adjustments arrived two or three times per affected row and out of order, so the
            # last-loaded copy is the settled one for only some rows. No de-duplication order is right.
            idx = t[mask].sample(frac=float(rng.uniform(0.005, 0.05)), random_state=int(rng.integers(1 << 30))).index
            settled = t.loc[idx].copy()
            versions = [settled]
            for _ in range(int(rng.integers(1, 3))):  # 1 or 2 pre-settlement versions per row
                v = settled.copy()
                f_adj = rng.uniform(0.85, 1.15, len(idx))
                v["amount"] = np.round(v["amount"].to_numpy() * np.where(np.abs(f_adj - 1) < 0.01, 1.02, f_adj), 2)
                versions.append(v)
            # per row, shuffle which version loaded last: keep one copy in place (as "first") and append the rest
            rest = pd.concat(versions[1:], ignore_index=True)
            first_is_settled = rng.random(len(idx)) < 0.5
            t.loc[idx[~first_is_settled], "amount"] = rest.iloc[: len(idx)]["amount"].to_numpy()[~first_is_settled]
            appended = pd.concat([settled[~first_is_settled], rest], ignore_index=True)
            appended = appended.sample(frac=1.0, random_state=int(rng.integers(1 << 30)))
            t = pd.concat([t, appended], ignore_index=True)
            detail = {"rows_adjusted": int(len(idx)), "versions": len(versions)}
        elif k == "category_relabel":  # a mapping bug relabels one category as another: counts and sums per channel unchanged
            cats = t.loc[mask, "category"].value_counts()
            src_c, dst_c = (str(x) for x in rng.choice(cats.index[: max(3, len(cats))], 2, replace=False))
            sel = mask & (t["category"] == src_c)
            t.loc[sel, "category"] = dst_c
            detail = {"from": src_c, "to": dst_c, "rows_affected": int(sel.sum())}
        elif k == "swapped_amounts":  # two rows' amounts are swapped: day and channel n/amount are
            # unchanged, but the (key, amount) pairing changed -- reconciles unless the manifest
            # also carries a hash_total (issue #87). The two rows must share a channel, or the
            # swap would already show up in the per-channel totals the manifest always publishes.
            ch_counts = t.loc[mask, "channel"].value_counts()
            ch_counts = ch_counts[ch_counts >= 2]
            pool = t.index[mask & (t["channel"] == str(rng.choice(ch_counts.index)))] if len(ch_counts) else t.index[mask][:0]
            if len(pool) >= 2:
                i1, i2 = (int(x) for x in rng.choice(pool, 2, replace=False))
                a1, a2 = t.loc[i1, "amount"], t.loc[i2, "amount"]
                t.loc[i1, "amount"], t.loc[i2, "amount"] = a2, a1
                detail = {"rows_affected": 2, "txn_ids": sorted(int(t.loc[j, "txn_id"]) for j in (i1, i2))}
            else:
                detail = {"rows_affected": 0}
        issues.append(Issue(f"I{len(issues)+1:02d}", k, "transactions", d.isoformat(), False, fix, decision, detail))

    if "schema_drift" in kinds:  # upstream renamed a column from some day onward
        d = days[int(rng.integers(len(days) // 2, len(days)))]
        sel = t["txn_date"] >= d
        t["payment_channel"] = pd.Series(pd.NA, index=t.index, dtype="object")
        t.loc[sel, "payment_channel"] = t.loc[sel, "channel"]
        t.loc[sel, "channel"] = pd.NA
        issues.append(Issue(f"I{len(issues)+1:02d}", "schema_drift", "transactions", None, False,
                            {"action": "remap_column", "from": "payment_channel", "to": "channel", "since": d.isoformat()},
                            "escalate", {"since": d.isoformat(), "rows_affected": int(sel.sum())}))

    wh["transactions"] = t.reset_index(drop=True)
    manifest = make_manifest(src["transactions"], rng, p_stale, category_totals, extra_measures)
    if p_missing > 0:  # the source never published totals for some partitions
        mrng = np.random.default_rng((inst.seed * 1000 + 7 if seed is None else seed) + 77_777)
        gone = [d for d in days if mrng.random() < p_missing]
        manifest = manifest[~manifest["txn_date"].isin(gone)].reset_index(drop=True)
        for d in gone:
            issues.append(Issue(f"I{len(issues)+1:02d}", "missing_manifest", "transactions", d.isoformat(), True,
                                {"action": "none"}, "escalate", {}))
    if p_corrupt > 0:  # separate stream, so p_corrupt = 0 reproduces earlier cases exactly
        crng = np.random.default_rng((inst.seed * 1000 + 7 if seed is None else seed) + 99_991)
        w = wh["transactions"]
        for i in issues:
            if i.decoy or i.partition is None or crng.random() >= p_corrupt:
                continue
            d = pd.Timestamp(i.partition).date()
            part = w[w["txn_date"] == d]
            if part.empty:
                continue
            g = part.groupby("channel").agg(n=("txn_id", "size"), amount=("amount", "sum"))
            keep = manifest["txn_date"] != d
            rows = [{"txn_date": d, "channel": "*", "n": len(part), "amount": float(part["amount"].sum()), "stale_rows": 0}]
            rows += [{"txn_date": d, "channel": ch, "n": int(r["n"]), "amount": float(r["amount"]), "stale_rows": 0}
                     for ch, r in g.iterrows()]
            manifest = pd.concat([manifest[keep], pd.DataFrame(rows)], ignore_index=True)
            i.detail["corrupt_manifest"] = True
        manifest = manifest.sort_values(["txn_date", "channel"], ignore_index=True)
    return Case(instance=inst, source=src, warehouse=wh, issues=issues, manifest=manifest)


def make_manifest(txn: pd.DataFrame, rng: np.random.Generator, p_stale: float = 0.15, category_totals: bool = False,
                  extra_measures: bool = False) -> pd.DataFrame:
    """Control totals per partition and channel, as a source system would publish them.

    With probability p_stale a partition's manifest was written before its last rows arrived,
    so it undercounts by 0.1 to 1 percent. Verification has to live with that noise.

    `extra_measures` (issue #87) adds, on the whole-day ('*') row only: hash_total (a stable hash
    of each row's key and amount, summed -- see repair.verify.hash_total), distinct_customer_id,
    min_amount and max_amount. These are additive or close to it, so they tolerate the same stale-row
    noise as n and amount, but catch a swap of values between rows that n and amount cannot.
    """
    keep = []
    stale = {}
    for d, g in txn.groupby("txn_date", sort=True):
        if rng.random() < p_stale:
            m = max(1, int(len(g) * rng.uniform(0.001, 0.01)))
            g = g.drop(g.sample(m, random_state=int(rng.integers(1 << 30))).index)
            stale[d] = m
        keep.append(g)
    k = pd.concat(keep)
    by_ch = k.groupby(["txn_date", "channel"]).agg(n=("txn_id", "size"), amount=("amount", "sum")).reset_index()
    tot = k.groupby("txn_date").agg(n=("txn_id", "size"), amount=("amount", "sum")).reset_index()
    tot["channel"] = "*"
    if extra_measures:
        from ..repair.verify import distinct_count, hash_total

        extra = tot["txn_date"].map(lambda d: k[k["txn_date"] == d]).apply(
            lambda g: pd.Series({"hash_total": hash_total(g), "distinct_customer_id": distinct_count(g, "customer_id"),
                                 "min_amount": float(g["amount"].min()), "max_amount": float(g["amount"].max())}))
        tot = pd.concat([tot, extra], axis=1)
    m = pd.concat([tot, by_ch], ignore_index=True)
    if category_totals:
        by_cc = k.groupby(["txn_date", "channel", "category"]).agg(n=("txn_id", "size"), amount=("amount", "sum")).reset_index()
        by_cc["channel"] = by_cc["channel"] + "/" + by_cc["category"]
        m = pd.concat([m, by_cc.drop(columns=["category"])], ignore_index=True)
    m["stale_rows"] = m["txn_date"].map(stale).fillna(0).astype(int).where(m["channel"] == "*", 0)
    return m.sort_values(["txn_date", "channel"], ignore_index=True)
