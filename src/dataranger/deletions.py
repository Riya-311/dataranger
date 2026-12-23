"""An opt-in rule for deleted rows (issue #260): a proven fix that would remove an input row which is not on
a team's allowed list goes to a person instead of running on its own.

If the list cannot be used, every fix that would remove rows goes to a person.

The list is a CSV with two columns, named like the facts table's row ID column and key column. Each line
allows removing exactly that row of that transaction. A file with only a header allows no deletions. The
rule can only turn an automatic fix into an escalation, and it needs `--row-id` so each input row can be told apart.
"""
from __future__ import annotations

from pathlib import Path

import pandas as pd

IN_SCOPE, OUT_OF_SCOPE, UNVERIFIABLE = "IN_SCOPE", "OUT_OF_SCOPE", "UNVERIFIABLE"

# Stands in for an allowed list that was asked for but cannot be used (missing, empty file, malformed, or
# naming rows that are not in the facts). Every fix that would remove rows is then UNVERIFIABLE and goes to a person.
UNUSABLE = frozenset({("<unusable>", "<unusable>")})


def _text(series: pd.Series) -> pd.Series:
    return series.astype(str).str.strip()


def load(path, key_col: str, row_col: str) -> set[tuple[str, str]]:
    """The allowed (transaction, row ID) pairs. Raises ValueError for a file that cannot be used."""
    try:
        df = pd.read_csv(path, dtype=str, keep_default_na=False, encoding="utf-8-sig")
    except (OSError, UnicodeDecodeError, pd.errors.ParserError, pd.errors.EmptyDataError) as e:
        raise ValueError(f"allowed-deletions file {path} cannot be read ({type(e).__name__})") from None
    missing = [c for c in (key_col, row_col) if c not in df.columns]
    if missing:
        raise ValueError(f"allowed-deletions file {Path(path).name} needs the columns {row_col!r} and {key_col!r}, "
                         f"the same names as --row-id and --key; missing {', '.join(map(repr, missing))}")
    pairs = set(zip(_text(df[key_col]), _text(df[row_col])))
    if any(not k or not r for k, r in pairs):
        raise ValueError(f"allowed-deletions file {Path(path).name} has a line with an empty {key_col!r} or {row_col!r}")
    return pairs


def validate(pairs: set[tuple[str, str]], facts: pd.DataFrame, key_col: str, row_col: str) -> None:
    """Every allowed pair must name a real input row, so a stale or mistyped list is noticed, not trusted."""
    known = set(zip(_text(facts[key_col]), _text(facts[row_col])))
    unknown = sorted(pairs - known)
    if unknown:
        shown = ", ".join(f"{r} ({k})" for k, r in unknown[:5])
        more = f" and {len(unknown) - 5} more" if len(unknown) > 5 else ""
        raise ValueError(f"the allowed-deletions file names rows that are not in the facts table: {shown}{more}")


def check(before: pd.DataFrame, after: pd.DataFrame, allowed: set[tuple[str, str]], row_id: str) -> tuple[str, list[str]]:
    """Compare the rows a fix removes with the allowed list: (scope, row IDs removed without permission).

    UNVERIFIABLE when the row IDs cannot show which rows went: a missing, blank or repeated ID, or a fix
    that reloads rows from the source and so has no input IDs for them.
    """
    ids = before[row_id]
    if after[row_id].isna().any():
        return UNVERIFIABLE, []
    if allowed is UNUSABLE:
        return (UNVERIFIABLE, []) if len(after) != len(before) else (IN_SCOPE, [])
    untrusted = ids.isna().any() or _text(ids).eq("").any() or _text(ids).duplicated().any()
    if untrusted:
        return (UNVERIFIABLE, []) if len(after) != len(before) else (IN_SCOPE, [])
    kept = set(_text(after[row_id]))
    gone = before[~_text(ids).isin(kept)]
    bad = sorted(str(r) for k, r in zip(_text(gone["txn_id"]), _text(gone[row_id])) if (k, r) not in allowed)
    return (OUT_OF_SCOPE, bad) if bad else (IN_SCOPE, [])
