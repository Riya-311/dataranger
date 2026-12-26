"""Restrictions from a team's own rules: when a proven fix must still go to a person (issue #125).

A playbook file lists restrictions such as "never auto-fix month-end days" or "anything that changes more
than a million goes to finance". A restriction can only turn an automatic fix into an escalation, never the
other way round, so it is safe by construction: the worst a wrong restriction can do is ask a person.

    restrictions:
      - never_autofix: month_end        # or quarter_end, always, or a list of dates
        last_days: 2                    # month_end and quarter_end only: the last N days (default 1)
        table: gold.payments            # optional: only this table
        when: duplicate_rows            # optional: only when this problem fired (one name or a list)
        reason: Finance close           # optional: shown with the incident
      - escalate_if_rows_changed_over: 100
      - escalate_if_amount_changed_over: 1000000
"""
from __future__ import annotations

import calendar
import json
from dataclasses import dataclass
from datetime import date, datetime
from pathlib import Path

PROBLEMS = ("duplicate_keys", "duplicate_rows", "missing_partition", "orphan_keys", "volume_drop", "volume_rise",
            "mix_drop", "mix_rise", "scale_shift", "sign_shift", "reconcile_gap", "null_spike")
KINDS = ("never_autofix", "escalate_if_rows_changed_over", "escalate_if_amount_changed_over")
OPTIONS = ("table", "when", "reason", "last_days")
CALENDAR = ("month_end", "quarter_end", "always")


@dataclass(frozen=True)
class Restriction:
    kind: str
    value: object                 # "month_end" | "quarter_end" | "always" | tuple of dates | a number
    table: str | None = None
    when: tuple[str, ...] = ()
    reason: str | None = None
    last_days: int = 1
    number: int = 0               # position in the file, starting at 1

    def describe(self) -> str:
        if self.kind == "never_autofix":
            if self.value == "always":
                what = "never fix automatically"
            elif self.value in ("month_end", "quarter_end"):
                span = "the last day" if self.last_days == 1 else f"the last {self.last_days} days"
                what = f"never fix automatically on {span} of the {self.value.split('_')[0]}"
            else:
                what = "never fix automatically on " + ", ".join(d.isoformat() for d in self.value)
        elif self.kind == "escalate_if_rows_changed_over":
            what = f"ask a person when a fix changes more than {self.value:,} rows"
        else:
            what = f"ask a person when a fix changes the amount by more than {self.value:,}"
        if self.when:
            what += " when " + " or ".join(self.when) + " fired"
        if self.table:
            what += f" (table {self.table})"
        return what + (f": {self.reason}" if self.reason else "")

    def applies(self, *, table: str | None, day: date, detectors: list[str], rows_changed: int,
                amount_changed: float) -> bool:
        if self.table and not _same_table(self.table, table):
            return False
        if self.when and not set(self.when) & set(detectors or []):
            return False
        if self.kind == "escalate_if_rows_changed_over":
            return rows_changed > self.value
        if self.kind == "escalate_if_amount_changed_over":
            return abs(amount_changed) > self.value
        if self.value == "always":
            return True
        if self.value == "month_end":
            return day.day > calendar.monthrange(day.year, day.month)[1] - self.last_days
        if self.value == "quarter_end":
            return day.month % 3 == 0 and day.day > calendar.monthrange(day.year, day.month)[1] - self.last_days
        return day in self.value


def _same_table(wanted: str, actual: str | None) -> bool:
    """`payments` matches `gold.payments`; `gold.payments` does not match `silver.payments`."""
    if not actual:
        return False
    w, a = wanted.lower().split("."), actual.lower().split(".")
    return a[-len(w):] == w


def _date(value, where: str) -> date:
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    try:
        return date.fromisoformat(str(value))
    except ValueError:
        raise ValueError(f"{where}: {value!r} is not a date (use YYYY-MM-DD)") from None


def _number(value, where: str) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)) or value < 0:
        raise ValueError(f"{where}: expected a number of 0 or more, got {value!r}")
    return value


def parse(data, source: str = "playbook") -> list[Restriction]:
    """Validate a playbook that has already been read. Every error names the entry and what is allowed."""
    if not isinstance(data, dict):
        raise ValueError(f"{source}: expected a mapping with a 'restrictions' list")
    extra = sorted(set(data) - {"restrictions"})
    if extra:
        raise ValueError(f"{source}: unknown key {extra[0]!r}; a playbook holds only 'restrictions' so far")
    entries = data.get("restrictions")
    entries = [] if entries is None else entries
    if not isinstance(entries, list):
        raise ValueError(f"{source}: 'restrictions' must be a list")
    out = []
    for n, entry in enumerate(entries, start=1):
        where = f"{source}: restriction {n}"
        if not isinstance(entry, dict):
            raise ValueError(f"{where}: expected a mapping such as 'never_autofix: month_end'")
        kinds = [k for k in entry if k in KINDS]
        unknown = sorted(set(entry) - set(KINDS) - set(OPTIONS))
        if unknown:
            raise ValueError(f"{where}: unknown key {unknown[0]!r}; use one of {', '.join(KINDS)} "
                             f"with optional {', '.join(OPTIONS)}")
        if len(kinds) != 1:
            raise ValueError(f"{where}: give exactly one of {', '.join(KINDS)}")
        kind, value = kinds[0], entry[kinds[0]]
        if kind == "never_autofix":
            if isinstance(value, str) and value in CALENDAR:
                pass
            elif isinstance(value, (list, tuple)) and value:
                value = tuple(_date(v, where) for v in value)
            elif isinstance(value, (date, datetime)) or (isinstance(value, str) and value[:1].isdigit()):
                value = (_date(value, where),)
            else:
                raise ValueError(f"{where}: never_autofix takes {', '.join(CALENDAR)} or a list of dates, got {value!r}")
        else:
            value = _number(value, where)
        when = entry.get("when") or ()
        when = (when,) if isinstance(when, str) else tuple(when)
        bad = [w for w in when if w not in PROBLEMS]
        if bad:
            raise ValueError(f"{where}: unknown problem {bad[0]!r} in 'when'; use one of {', '.join(PROBLEMS)}")
        last_days = entry.get("last_days", 1)
        if "last_days" in entry and (value not in ("month_end", "quarter_end") or isinstance(last_days, bool)
                                     or not isinstance(last_days, int) or not 1 <= last_days <= 28):
            raise ValueError(f"{where}: last_days is a whole number from 1 to 28, for month_end or quarter_end only")
        table = entry.get("table")
        if table is not None and not isinstance(table, str):
            raise ValueError(f"{where}: table must be a name, got {table!r}")
        reason = entry.get("reason")
        out.append(Restriction(kind, value, table, when, None if reason is None else str(reason), last_days, n))
    return out


def load(path: str | Path) -> list[Restriction]:
    """Read a playbook: `.json` always, `.yml`/`.yaml` when PyYAML is installed (the runbooks extra)."""
    p = Path(path)
    if not p.is_file():
        raise ValueError(f"--playbook: {str(path)!r} is not a file")
    text = p.read_text(encoding="utf-8")
    try:
        if p.suffix.lower() == ".json":
            data = json.loads(text)
        elif p.suffix.lower() in (".yml", ".yaml"):
            try:
                import yaml
            except ImportError:
                raise ValueError('a YAML playbook needs the runbooks extra: pip install "dataranger[runbooks]" '
                                 "(or write the playbook as .json)") from None
            data = yaml.safe_load(text)
        else:
            raise ValueError(f"--playbook: {p.name} must be .yml, .yaml or .json")
    except json.JSONDecodeError as e:
        raise ValueError(f"--playbook: could not read {p.name}: {e}") from None
    except ValueError:
        raise
    except Exception as e:  # a malformed file
        raise ValueError(f"--playbook: could not read {p.name}: {str(e).splitlines()[0]}") from None
    return parse(data, source=p.name)


def first_that_applies(restrictions: list[Restriction], **facts) -> Restriction | None:
    return next((r for r in restrictions if r.applies(**facts)), None)
