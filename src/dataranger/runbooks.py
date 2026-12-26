"""Bring a team's own fix procedures to the incident (read mode, issue #123).

`patrol --runbooks FOLDER` reads the Word, PDF, Markdown and text files in a folder, splits them into
sections, and for every incident that needs a person finds the sections most likely to say how to resolve
it. The sections are shown as written, with their file, heading and page.

Everything here runs on the machine: no network call and no model. It never changes a decision; it only
adds a `runbooks` list to incidents that were already escalated.
"""
from __future__ import annotations

import math
import re
import zipfile
from collections import Counter
from dataclasses import dataclass
from pathlib import Path
from xml.etree import ElementTree

SUFFIXES = (".md", ".markdown", ".txt", ".docx", ".pdf")
MAX_FILES = 500
MAX_BYTES = 20 * 1024 * 1024
SECTION_WORDS = 260   # a longer section is split into pieces of about this many words
SHOWN_CHARS = 1200    # how much of a section is carried into the report
TAIL = 0.4            # a match scoring under this share of the best match is left out
MIN_PROBLEM_TERMS = 2  # a section must share at least this many distinct problem words with the incident

# What each detector and fix means in the words a runbook is likely to use.
PROBLEM_WORDS = {
    "duplicate_keys": "duplicate duplicates duplicated dedupe deduplicate double twice repeated same key primary key",
    "duplicate_rows": "duplicate duplicates duplicated dedupe deduplicate double posting posted twice resent re-sent replay",
    "missing_partition": "missing partition day absent empty no rows not loaded load failed reload backfill rerun",
    "orphan_keys": "orphan unknown customer missing reference foreign key not found unmatched quarantine",
    "volume_drop": "volume drop fewer rows low count partial load short incomplete late arriving",
    "volume_rise": "volume spike surge more rows high count unusually large",
    "mix_drop": "mix share category channel fell dropped missing segment",
    "mix_rise": "mix share category channel rose increased unexpected segment",
    "scale_shift": "scale cents dollars units factor hundred multiplied divided rescale currency minor units",
    "sign_shift": "sign negative positive minus refund refunds reversed flipped inverted credit",
    "reconcile_gap": "reconcile reconciliation control totals mismatch difference source totals out of balance",
    "schema_contract": "schema change column renamed rename type changed contract new column dropped column",
    "null_spike": "null nulls empty blank missing values column not populated",
    "late_open": "late arriving records lateness window delayed",
}
FIX_WORDS = {
    "dedupe": "duplicate dedupe deduplicate keep latest copy",
    "dedupe_business": "duplicate dedupe resent re-sent new keys",
    "reload": "reload backfill rerun load from source",
    "rescale": "rescale cents dollars factor units",
    "flip_sign": "sign negative positive minus refund reverse flip",
    "trim": "trim excess rows",
    "trim_value": "trim excess rows",
    "quarantine": "quarantine unknown customer orphan",
    "remap": "remap renamed column schema",
}
# "Does not match the source totals" fires beside almost every other problem, so it only describes an
# incident when nothing more specific did.
GENERIC = frozenset({"reconcile_gap"})
# A section that says what to do is worth more than one that describes the symptom.
ACTION_HEADING = re.compile(r"\b(resolution|resolve|fix|what to do|steps|procedure|remediation|action|how to)\b", re.I)
ACTION_BOOST = 1.25
STOP = frozenset("a an and are as at be by for from has have if in into is it its of on or that the this to was "
                 "were will with we you your our not no do does when then than so can may must should".split())


@dataclass(frozen=True)
class Section:
    file: str            # path relative to the runbooks folder
    heading: str | None
    page: int | None     # PDFs only
    text: str


def _stem(word: str) -> str:
    """A light stem, so that change, changed and changes meet: strip one ending, then a final e."""
    for suffix, keep in (("ies", "y"), ("ing", ""), ("ed", ""), ("es", ""), ("s", "")):
        if word.endswith(suffix) and len(word) - len(suffix) >= 3:
            word = word[: len(word) - len(suffix)] + keep
            break
    return word[:-1] if word.endswith("e") and len(word) > 3 else word


def tokens(text: str) -> list[str]:
    return [_stem(w) for w in re.findall(r"[a-z0-9]+", text.lower()) if w not in STOP and len(w) > 1]


# --- reading ---------------------------------------------------------------------------------------

def _pieces(file: str, heading: str | None, page: int | None, text: str) -> list[Section]:
    """One section, split on paragraph boundaries when it runs long."""
    text = text.strip()
    if not text:
        return []
    paragraphs = [p.strip() for p in re.split(r"\n\s*\n", text) if p.strip()]
    out, current, words = [], [], 0
    for p in paragraphs:
        n = len(p.split())
        if current and words + n > SECTION_WORDS:
            out.append(Section(file, heading, page, "\n\n".join(current)))
            current, words = [], 0
        current.append(p)
        words += n
    if current:
        out.append(Section(file, heading, page, "\n\n".join(current)))
    return out


def _markdown(file: str, text: str) -> list[Section]:
    out, heading, lines = [], None, []
    for line in text.splitlines():
        m = re.match(r"^#{1,6}\s+(.*?)\s*#*\s*$", line)
        if m:
            out += _pieces(file, heading, None, "\n".join(lines))
            heading, lines = m.group(1), []
        else:
            lines.append(line)
    return out + _pieces(file, heading, None, "\n".join(lines))


def _looks_like_heading(line: str) -> bool:
    line = line.strip()
    if not line or len(line) > 80 or line.endswith((".", ",", ";")):
        return False
    words = line.split()
    return (line.endswith(":") or line.isupper() or bool(re.match(r"^\d+(\.\d+)*[.)]?\s+\S", line))
            or (len(words) <= 9 and all(w[:1].isupper() or w.lower() in STOP for w in words)))


def _plain(file: str, text: str, page: int | None = None) -> list[Section]:
    """Text with no markup: a short line standing on its own is taken as a heading."""
    out, heading, lines = [], None, []
    rows = text.splitlines()
    for i, line in enumerate(rows):
        alone = (i == 0 or not rows[i - 1].strip()) or (i + 1 < len(rows) and not rows[i + 1].strip())
        if alone and _looks_like_heading(line) and len(line.split()) >= 1 and any(c.isalpha() for c in line):
            out += _pieces(file, heading, page, "\n".join(lines))
            heading, lines = line.strip().rstrip(":"), []
        else:
            lines.append(line)
    return out + _pieces(file, heading, page, "\n".join(lines))


_W = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"


def _docx(file: str, path: Path) -> list[Section]:
    """A Word file is a zip of XML: read the paragraphs and their heading styles directly."""
    with zipfile.ZipFile(path) as z:
        root = ElementTree.fromstring(z.read("word/document.xml"))
    out, heading, lines = [], None, []
    for p in root.iter(f"{_W}p"):
        text = "".join(t.text or "" for t in p.iter(f"{_W}t")).strip()
        if not text:
            continue
        style = p.find(f"{_W}pPr/{_W}pStyle")
        name = (style.get(f"{_W}val") if style is not None else "") or ""
        if name.lower().startswith(("heading", "title")):
            out += _pieces(file, heading, None, "\n\n".join(lines))
            heading, lines = text, []
        else:
            lines.append(text)
    return out + _pieces(file, heading, None, "\n\n".join(lines))


def _pdf(file: str, path: Path) -> list[Section]:
    try:
        from pypdf import PdfReader
    except ImportError:
        raise RuntimeError('reading PDFs needs the runbooks extra: pip install "dataranger[runbooks]"') from None
    out = []
    for number, page in enumerate(PdfReader(str(path)).pages, start=1):
        out += _plain(file, page.extract_text() or "", page=number)
    return out


def load(folder: str | Path) -> tuple[list[Section], list[str]]:
    """Every readable section under `folder`, and one note for each file that was skipped."""
    root = Path(folder)
    if not root.is_dir():
        raise ValueError(f"--runbooks: {str(folder)!r} is not a folder")
    sections, notes = [], []
    files = sorted(p for p in root.rglob("*") if p.is_file() and p.suffix.lower() in SUFFIXES
                   and not p.name.startswith(("~$", ".")))
    if len(files) > MAX_FILES:
        notes.append(f"read the first {MAX_FILES} of {len(files)} runbook files")
        files = files[:MAX_FILES]
    for path in files:
        name = path.relative_to(root).as_posix()
        try:
            if path.stat().st_size > MAX_BYTES:
                raise RuntimeError("larger than 20 MB")
            suffix = path.suffix.lower()
            if suffix == ".docx":
                found = _docx(name, path)
            elif suffix == ".pdf":
                found = _pdf(name, path)
            else:
                text = path.read_text(encoding="utf-8", errors="replace")
                found = _markdown(name, text) if suffix in (".md", ".markdown") else _plain(name, text)
            sections += found
        except Exception as e:  # a document must never fail a patrol
            reason = str(e).splitlines()[0] if str(e) else type(e).__name__
            notes.append(f"skipped runbook {name}: {reason}")
    return sections, notes


# --- ranking ---------------------------------------------------------------------------------------

class Index:
    """BM25 over the sections. A section's heading and file name count twice as much as its body."""

    def __init__(self, sections: list[Section], k1: float = 1.5, b: float = 0.75):
        self.sections, self.k1, self.b = sections, k1, b
        self.docs = []
        for s in sections:
            title = tokens(f"{s.heading or ''} {Path(s.file).stem}")
            self.docs.append(Counter(tokens(s.text) + title * 2))
        self.lengths = [sum(d.values()) for d in self.docs]
        self.mean = (sum(self.lengths) / len(self.lengths)) if self.docs else 0.0
        df = Counter(t for d in self.docs for t in d)
        n = len(self.docs)
        self.idf = {t: math.log(1 + (n - f + 0.5) / (f + 0.5)) for t, f in df.items()}

    def _score(self, i: int, terms: set[str]) -> float:
        doc, norm = self.docs[i], self.k1 * (1 - self.b + self.b * self.lengths[i] / (self.mean or 1.0))
        return sum(self.idf[t] * doc[t] * (self.k1 + 1) / (doc[t] + norm) for t in terms if t in doc)

    def search(self, problem: set[str], context: set[str], top: int = 3) -> list[dict]:
        """Sections that describe the problem; the table and column names only help order them."""
        hits = []
        for i, doc in enumerate(self.docs):
            if sum(t in doc for t in problem) < MIN_PROBLEM_TERMS:
                continue
            boost = ACTION_BOOST if ACTION_HEADING.search(self.sections[i].heading or "") else 1.0
            hits.append(((self._score(i, problem) + self._score(i, context)) * boost, i))
        out = []
        best = max((h[0] for h in hits), default=0.0)
        hits = [h for h in hits if h[0] >= TAIL * best]  # drop matches far weaker than the best one
        for score, i in sorted(hits, key=lambda h: (-h[0], h[1]))[:top]:
            s = self.sections[i]
            text = s.text if len(s.text) <= SHOWN_CHARS else s.text[:SHOWN_CHARS].rsplit(" ", 1)[0] + " ..."
            out.append({"file": s.file, "heading": s.heading, "page": s.page, "text": text, "score": round(score, 3)})
        return out


def query(incident: dict, table: str | None = None, columns: list[str] | None = None) -> tuple[set[str], set[str]]:
    """The incident in a runbook's words: (what went wrong, where)."""
    detectors = list(incident.get("detectors") or [])
    specific = [d for d in detectors if d not in GENERIC]
    words = [PROBLEM_WORDS.get(d, d.replace("_", " ")) for d in (specific or detectors)]
    if incident.get("table_level"):
        words.append(PROBLEM_WORDS["schema_contract"])
    action = (incident.get("chosen") or {}).get("action")
    if action and action != "none":
        words.append(FIX_WORDS.get(action, action.replace("_", " ")))
    where = [str(table or "").split(".")[-1].replace("_", " ")] + [c.replace("_", " ") for c in (columns or []) if c]
    problem = set(tokens(" ".join(words)))
    return problem, set(tokens(" ".join(where))) - problem


def attach(incidents: list[dict], folder: str | Path, table: str | None = None,
           columns: list[str] | None = None, top: int = 3) -> list[str]:
    """Add a `runbooks` list to every incident that needs a person. Returns notes about skipped files.

    Decisions, fixes and gaps are not touched: this runs after the patrol has finished.
    """
    sections, notes = load(folder)
    index = Index(sections)
    for r in incidents:
        if r.get("decision") == "escalate":
            problem, context = query(r, table, columns)
            r["runbooks"] = index.search(problem, context, top=top) if sections else []
    if not sections:
        notes.append(f"no readable runbooks in {str(folder)!r} (looked for {', '.join(SUFFIXES)})")
    return notes


def label(hit: dict) -> str:
    """`file.docx, "Heading", page 3` for one match."""
    parts = [hit["file"]]
    if hit.get("heading"):
        parts.append(f'"{hit["heading"]}"')
    if hit.get("page"):
        parts.append(f"page {hit['page']}")
    return ", ".join(parts)
