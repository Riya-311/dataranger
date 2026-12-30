"""The patrol loop on one benchmark case: detect, propose candidate fixes, verify each one.

This module produces one record per incident with every candidate's evidence (residual
against the source manifest) and, for scoring only, whether the candidate is truly correct.
The gate (gate.py) then decides which incidents are fixed automatically.

The proposer here enumerates fix templates from the detector findings, with no language
model. An LLM proposer plugs in at `propose` and is compared against this one.
"""
from __future__ import annotations

from dataclasses import replace
from datetime import date, timedelta
from itertools import combinations

import numpy as np
import pandas as pd

from ..bench.detect import Finding, detect
from ..bench.inject import Case
from . import fixes as F
from .gate import select
from .verify import _rows_of, matches_to_the_cent, matches_truth, residual, table_fingerprint

# What a rules-based auto-fixer does for each alert, with no checks.
DEFAULT_FIX = {"duplicate_keys": "dedupe", "duplicate_rows": "dedupe_business", "missing_partition": "reload", "orphan_keys": "quarantine",
               "volume_drop": "reload", "mix_drop": "reload", "reconcile_gap": "reload", "volume_rise": "trim", "mix_rise": "trim_value",
               "scale_shift": "rescale", "sign_shift": "flip_sign"}

MAX_TURNED = 3  # up to this many turned groups, every combination of them is tried


CHANNELS = ("card", "ach", "p2p", "wire")  # the benchmark's segments, in the order v0.1 enumerated them


def _sign_fixes(findings: list[Finding]) -> list[F.Fix]:
    """Turn back the sign of the groups that look turned, alone and together.

    Several groups can be named on one day while only some are wrong, so every combination within a column is
    offered: if two of them match the control totals, the gate sees the tie and a person decides. With more than
    MAX_TURNED groups only "all of them" is offered, and only when they all turned the same way. No smaller set can
    then match the totals too, so there is no tie to miss.
    """
    out: list[F.Fix] = []
    for col in ("channel", "category"):
        named = [f.evidence for f in findings if f.detector == "sign_shift" and f.evidence["column"] == col]
        flips = [F.make("flip_sign", **{col: e["value"]}) for e in named]
        if len(flips) <= MAX_TURNED:
            sets = [c for n in range(1, len(flips) + 1) for c in combinations(flips, n)]
        else:
            sets = [tuple(flips)] if len({e["now"] for e in named}) == 1 else []
        out += [s[0] if len(s) == 1 else F.seq(*s) for s in sets]
    return out


def _flips(fix: F.Fix) -> bool:
    return fix.action == "flip_sign" or any(_flips(st) for st in fix.p("steps", ()))


def propose(findings: list[Finding], reload_ok: bool, channels: tuple = CHANNELS) -> tuple[list[F.Fix], F.Fix | None]:
    """All template candidates for one partition, and the naive default a rules engine would pick."""
    c: list[F.Fix] = [F.make("none")]
    default = None
    for f in findings:
        e = f.evidence
        if f.detector == "duplicate_keys":
            c += [F.make("dedupe", key="txn_id"), F.make("dedupe", key="txn_id", keep="last")]
        elif f.detector == "duplicate_rows":
            c.append(F.make("dedupe_business"))
        elif f.detector in ("missing_partition", "volume_drop", "mix_drop", "reconcile_gap") and reload_ok:
            c.append(F.make("reload"))
        elif f.detector == "orphan_keys":
            c.append(F.make("quarantine"))
        elif f.detector == "volume_rise":
            c += [F.make("dedupe", key="txn_id"), F.make("trim", to=int(e["typical"]))]
        elif f.detector == "mix_rise":
            c.append(F.make("trim_value", column=e["column"], value=e["value"], share=float(e["usual"])))
        elif f.detector == "scale_shift":
            c.append(F.make("rescale", factor=0.01))
            if "channel" in e:
                c.append(F.make("rescale", factor=0.01, channel=e["channel"]))
            for ch in channels:
                c.append(F.make("rescale", factor=0.01, channel=ch))
        elif f.detector == "sign_shift":
            c += _sign_fixes(findings)
        if default is None and f.detector in DEFAULT_FIX:
            a = DEFAULT_FIX[f.detector]
            match = [x for x in c if x.action == a]
            if a == "rescale" and "channel" in e:
                match = [x for x in c if x.action == "rescale" and x.p("channel") == e["channel"]] or match
            default = match[0] if match else None
    c = list(dict.fromkeys(c))
    # Partitions with more than one kind of alert may carry more than one error: offer compositions of
    # two auto-tier repairs with different actions (dedupe before rescale, rescale before reload is moot).
    singles = [x for x in c if x.action not in ("none", "reload") and x.tier == "auto" and not _flips(x)]
    if len({f.detector for f in findings}) >= 2:
        order = {"dedupe": 0, "dedupe_business": 1, "rescale": 2}
        for i, a in enumerate(singles):
            for b in singles[i + 1:]:
                if a.action != b.action:
                    c.append(F.seq(*sorted((a, b), key=lambda x: order.get(x.action, 9))))
        scaled = {None} | {f.evidence.get("channel") for f in findings if f.detector == "scale_shift"}
        for s in singles:
            if s.action != "rescale" or s.p("channel") in scaled:
                c += [F.seq(s, *(fx.p("steps") or (fx,))) for fx in _sign_fixes(findings)]
    return c, default


def invariants_hold(part: pd.DataFrame, customers: pd.DataFrame) -> bool:
    """Declared invariants a fix must leave true: a non-empty partition, unique keys, valid references.

    Control totals cannot see a corrupted key (counts and sums do not change), so verification
    checks the declared invariants as well as reconciling to the source.
    """
    return bool(len(part)) and not part["txn_id"].duplicated().any() and \
        bool(part["customer_id"].isin(customers["customer_id"]).all())


class Monitors:
    """The team's existing monitors, re-run on a single fixed partition (what a monitor-checked agent sees)."""

    def __init__(self, t: pd.DataFrame, customers: pd.DataFrame, z_volume=4.0, z_mix=5.0, scale_ratio=20.0):
        self.cust = set(customers["customer_id"])
        n = t.groupby("txn_date").size()
        w = pd.Series([pd.Timestamp(d).isoweekday() for d in n.index], index=n.index)
        self.vol = {k: (np.median(np.log(g)), max(1.4826 * np.median(np.abs(np.log(g) - np.median(np.log(g)))), 0.02))
                    for k, g in n.groupby(w)}
        self.med = t.dropna(subset=["channel"]).groupby(["txn_date", "channel"])["amount"].median().groupby("channel").median()
        self.mix = {}
        for col in ("category", "channel"):
            s = t.dropna(subset=[col]).groupby(["txn_date", col]).size().unstack(fill_value=0)
            self.mix[col] = s.div(s.sum(axis=1), axis=0).median()
        self.z_volume, self.z_mix, self.scale_ratio = z_volume, z_mix, scale_ratio

    def quiet(self, part: pd.DataFrame, d) -> bool:
        if part.empty or part["txn_id"].duplicated().any() or not part["customer_id"].isin(self.cust).all():
            return False
        usual = self.vol.get(pd.Timestamp(d).isoweekday())
        if usual is None:  # no history for this weekday, so the volume cannot be confirmed
            return False
        med, mad = usual
        if abs(np.log(len(part)) - med) / mad >= self.z_volume:
            return False
        for ch, g in part.dropna(subset=["channel"]).groupby("channel"):
            r = g["amount"].median() / self.med.get(ch, g["amount"].median())
            if r >= self.scale_ratio or r <= 1 / self.scale_ratio:
                return False
        for col, base in self.mix.items():
            share = part[col].value_counts(normalize=True)
            for v, p0 in base.items():
                if 0 < p0 < 1 and abs((share.get(v, 0.0) - p0) / np.sqrt(p0 * (1 - p0) / len(part))) >= self.z_mix:
                    return False
        return True


def _count(n) -> int | None:
    """A row count from the control totals, or None when it is blank or infinite."""
    return int(n) if np.isfinite(n) else None


def _reconcile_gap(part: pd.DataFrame, partition: str, gap: float) -> Finding:
    """A day that does not match its control totals, with the number of its rows that have no amount, if any."""
    empty = int(part["amount"].isna().sum())
    return Finding("reconcile_gap", "transactions", partition, gap, {"rows_without_amount": empty} if empty else {})


def _look_alikes(part: pd.DataFrame, manifest: pd.DataFrame, d) -> int:
    """How many of a day's `duplicate_rows` only look like copies because they have no amount.

    Rows of one customer, category and channel cannot be told apart without their amounts. They may still be rows
    that were sent again: then the day has more rows than the source, in total or in a channel. So this is 0 unless
    the control totals show that, true copies aside, there is no row too many. Totals by channel that do not name
    the channel of a look-alike show nothing about it."""
    copies = part.duplicated(subset=["customer_id", "amount", "category", "channel"])
    empty = part["amount"].isna()
    totals = manifest[manifest["txn_date"] == d]
    if not (copies & empty).any() or totals.empty:
        return 0
    alike = part[copies & empty].reset_index(drop=True)
    segments = [s for s in totals["channel"].astype(str) if s != "*"]
    if segments and len(set().union(*(_rows_of(alike, s).index for s in segments))) < len(alike):
        return 0
    rest = part[empty | ~copies]
    if all(len(_rows_of(rest, str(tot["channel"]))) <= tot["n"] for _, tot in totals.iterrows()):  # a blank n is no proof
        return len(alike)
    return 0


def _without_look_alikes(fs: list[Finding], n: int) -> list[Finding]:
    """The findings with `n` rows fewer counted as `duplicate_rows`, and without that finding when none is left."""
    out = []
    for f in fs:
        if f.detector == "duplicate_rows":
            left = f.evidence["extra_rows"] - n
            if left <= 0:
                continue
            f = replace(f, score=float(left), evidence={"extra_rows": left})
        out.append(f)
    return out


def context(part: pd.DataFrame, d, fs: list[Finding], manifest: pd.DataFrame, mon: "Monitors", reload_ok: bool,
            look_alikes: int = 0) -> dict:
    """What an operator (or an LLM) sees about one incident: the alerts and the numbers behind them.

    `look_alikes` rows are not counted as duplicates; see `_look_alikes`."""
    m = manifest[manifest["txn_date"] == d].set_index("channel")
    usual = mon.vol.get(pd.Timestamp(d).isoweekday())  # None when the file has no history for this weekday
    ch = {}
    for c in sorted(set(m.index) - {"*"} | set(part["channel"].dropna())):
        g = part[part["channel"] == c]
        ch[c] = {"rows": int(len(g)), "source_rows": _count(m.at[c, "n"]) if c in m.index else 0,
                 "amount": round(float(g["amount"].sum()), 2),
                 "source_amount": round(float(m.at[c, "amount"]), 2) if c in m.index else 0.0,
                 "median_amount": round(float(g["amount"].median()), 2) if len(g) else None,
                 "usual_median_amount": round(float(mon.med.get(c, float("nan"))), 2)}
    return {"date": pd.Timestamp(d).date().isoformat(), "weekday": pd.Timestamp(d).day_name(),
            "rows": int(len(part)), "typical_rows_for_weekday": int(round(float(np.exp(usual[0])))) if usual else None,
            "source_rows": _count(m.at["*", "n"]) if "*" in m.index else None,
            "duplicate_keys": int(part["txn_id"].duplicated().sum()),
            "duplicate_business_rows": int(part.duplicated(subset=["customer_id", "amount", "category", "channel"]).sum()) - look_alikes,
            "unknown_customers": int((~part["customer_id"].isin(mon.cust)).sum()),
            "alerts": [{"detector": f.detector, **{k: v for k, v in f.evidence.items()}} for f in fs],
            "channels": ch, "reload_from_source_available": reload_ok}


def _is_shortfall(part: pd.DataFrame, manifest: pd.DataFrame, d) -> bool:
    """True when the partition has fewer rows than the source's control totals say (not a surplus)."""
    tot = manifest[(manifest["txn_date"] == d) & (manifest["channel"] == "*")]
    return bool(len(tot)) and len(part) < tot.iloc[0]["n"] < float("inf")


def run(case: Case, granularity: str = "channel", retention_days: int = 14, reconcile: bool = True,
        extra: dict[str, F.Fix | None] | None = None, check_invariants: bool = True,
        lateness_days: int = 0, proposed: dict[tuple[str, str], F.Fix] | None = None,
        last_full_day: date | None = None) -> list[dict]:
    """`extra` maps a partition to a fix from another proposer (an LLM); it is verified like the rest
    and marked with source 'llm'. A None value records that the proposer chose to escalate.

    `lateness_days` (issue #85): a day stays "open" -- neither auto-fixed nor escalated for a
    shortfall -- for this many days after it occurs, measured from the most recent day in the
    patrol (DataRanger has no load-time to measure from). A surplus of rows is still reported as
    an ordinary incident even inside the window; duplicates, orphan references and schema drift
    are unaffected.

    `last_full_day`, given by a patrol, is the last day that is over. A day after the last one with rows
    has no later data to measure from, so its window is measured from `last_full_day` instead.

    The records name each fix by its text. `proposed`, if given, is filled with the fixes themselves, by
    (partition, text), so a caller can apply exactly the one that was verified."""
    inst = case.instance
    wh = {k: v.copy() for k, v in case.warehouse.items()}
    src_t = case.source["transactions"]
    records: list[dict] = []
    findings = detect(wh, inst.days)

    # Table-level incidents (schema changes) always go to a person; the person applies the true fix.
    if any(f.partition is None or f.detector == "null_spike" for f in findings):
        drift = [i for i in case.issues if i.kind == "schema_drift"]
        if drift and "payment_channel" in wh["transactions"].columns:
            t = wh["transactions"]
            t["channel"] = t["channel"].fillna(t["payment_channel"])
            wh["transactions"] = t.drop(columns=["payment_channel"])
        records.append({"partition": None, "kinds": ["schema_drift"] if drift else ["false_alarm"],
                        "table_level": True, "candidates": []})
        findings = detect(wh, inst.days)

    t = wh["transactions"]
    seen = set(t["channel"].dropna().astype(str))
    channels = CHANNELS if seen <= set(CHANNELS) else tuple(sorted(seen))
    mon = Monitors(t, wh["customers"])
    issue_kinds: dict[str, list[str]] = {}
    for i in case.issues:
        if i.partition:
            issue_kinds.setdefault(i.partition, []).append(i.kind)
    last = max(inst.days) if last_full_day is None else max(t["txn_date"])
    by_part: dict[str, list[Finding]] = {}
    late_open: dict[str, float] = {}
    for f in findings:
        if f.partition is not None and f.detector != "null_spike":
            d = pd.Timestamp(f.partition).date()
            if last_full_day is not None and d > last and (last_full_day - d).days < lateness_days:
                late_open[f.partition] = 1.0  # nothing of the day is there yet
                continue
            by_part.setdefault(f.partition, []).append(f)
    if reconcile:  # source-aware monitor: any partition that does not match its control totals
        for d, part in t.groupby("txn_date"):
            gap = residual(part, case.manifest, d, granularity)
            if gap <= 1e-9:
                continue
            p = pd.Timestamp(d).date().isoformat()
            still_open = lateness_days > 0 and (last - pd.Timestamp(d).date()).days < lateness_days
            if still_open and _is_shortfall(part, case.manifest, d):
                late_open[p] = gap
                continue
            by_part.setdefault(p, []).append(_reconcile_gap(part, p, gap))

    for p, fs in sorted(by_part.items()):
        d = pd.Timestamp(p).date()
        part = t[t["txn_date"] == d]
        truth = src_t[src_t["txn_date"] == d]
        reload_ok = d >= max(inst.days) - timedelta(days=retention_days)  # days never loaded age in the source too
        cands, default = propose(fs, reload_ok, channels)
        src_of = {fx: "template" for fx in cands}
        llm_fix = (extra or {}).get(p)
        if llm_fix is not None:
            if llm_fix in src_of:
                src_of[llm_fix] = "template+llm"
            else:
                cands.append(llm_fix)
                src_of[llm_fix] = "llm"
        if proposed is not None:
            proposed.update({(p, str(fx)): fx for fx in cands})
        rows = []
        for fx in cands:
            try:
                fixed = F.apply(fx, part, truth if reload_ok else None, wh["customers"])
            except ValueError:
                continue
            inv = invariants_hold(fixed, wh["customers"]) if check_invariants else bool(len(fixed))
            rows.append({"fix": str(fx), "action": fx.action, "tier": fx.tier, "invariants": inv, "source": src_of[fx],
                         "residual": residual(fixed, case.manifest, d, granularity) if inv else float("inf"),
                         "residual_partition": residual(fixed, case.manifest, d, "partition") if inv else float("inf"),
                         "changed": int(abs(len(fixed) - len(part)) + (fixed["amount"].sum() != part["amount"].sum())),
                         "correct": matches_truth(fixed, truth),
                         "monitors_quiet": mon.quiet(fixed, d) if len(fixed) else False,
                         "table_fingerprint": table_fingerprint(fixed) if inv else None})
            if inv and _flips(fx) and not matches_to_the_cent(fixed, case.manifest, d):
                rows[-1].update(tier="escalate", inexact=True)  # close is not proof of a turned sign
        # Rows that only look alike are taken out of the alerts, never out of the candidates above: those decide.
        # Where a repair that may run on its own fits best, the alert stays: a playbook rule may hold it by that name.
        best = select({"candidates": rows})
        repair = best and best["action"] != "none" and best["tier"] == "auto"
        look_alikes = _look_alikes(part, case.manifest, d) if reconcile and not repair else 0
        kept = _without_look_alikes(fs, look_alikes) if look_alikes else fs
        if not kept and p in late_open:  # the day is short of the source as well, so that is what to report
            kept = [_reconcile_gap(part, p, late_open[p])]
        only_look_alikes = not kept
        if only_look_alikes:  # the alert stays on the record; `patrol` leaves the day out when it matches the source
            look_alikes = 0
        else:
            fs = kept
        records.append({"partition": p, "kinds": issue_kinds.get(p, ["false_alarm"]), "table_level": False,
                        **({"only_look_alikes": True} if only_look_alikes else {}),
                        "detectors": sorted({f.detector for f in fs}), "reload_ok": reload_ok,
                        "default": str(default) if default else None, "candidates": rows,
                        "llm": str(llm_fix) if llm_fix is not None else None,
                        "context": context(part, d, fs, case.manifest, mon, reload_ok, look_alikes)})
    for p, gap in sorted(late_open.items()):
        if p in by_part:
            continue  # a real finding on this day already produced an ordinary incident
        d = pd.Timestamp(p).date()
        part = t[t["txn_date"] == d]
        m = case.manifest[(case.manifest["txn_date"] == d) & (case.manifest["channel"] == "*")]
        src_rows = _count(m.iloc[0]["n"]) if len(m) else None
        records.append({"partition": p, "kinds": issue_kinds.get(p, ["late_open"]), "table_level": False,
                        "detectors": ["late_open"], "late_open": True, "reload_ok": False,
                        "default": None, "candidates": [], "llm": None,
                        "context": {"date": d.isoformat(), "weekday": pd.Timestamp(d).day_name(),
                                   "rows": int(len(part)), "source_rows": src_rows, "gap": round(gap, 6),
                                   "lateness_days": lateness_days}})
    return records
