"""Line diff between two versions of a page, plus flags for changes that matter to students."""
import difflib
import re

FLAG_RULES = [
    ("fees", re.compile(r"(rs\.?|inr|₹|\bfee|\bfees\b|tuition|caution money|\b\d{1,3}(,\d{2,3})+\b)", re.I)),
    ("deadline", re.compile(r"(deadline|last date|due date|on or before|till|until|extended|closing date|"
                            r"\b\d{1,2}[./-]\d{1,2}[./-](20)?\d\d\b|\b(jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|"
                            r"dec)[a-z]*\.?\s+\d{1,2}|\b\d{1,2}\s+(jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec))",
                            re.I)),
    ("eligibility", re.compile(r"(eligib|percentile|cgpa|criteria|minimum marks|qualif|merit)", re.I)),
    ("contact", re.compile(r"([\w.+-]+@[\w-]+\.[\w.]+|\+?\d[\d\s-]{8,}\d|\bext(ension|n)?\.?\s*\d+|phone|email)",
                           re.I)),
    ("timings", re.compile(r"(\b\d{1,2}([:.]\d{2})?\s*(am|pm|a\.m\.|p\.m\.)|\bnoon\b|timings?\b|opening hours|"
                           r"office hours|working hours|open from|closed on)", re.I)),
    ("rules", re.compile(r"(rule|regulation|attendance|penalt|fine\b|must|mandatory|prohibit|not allowed|"
                         r"curfew)", re.I)),
]


def diff_blocks(old: str, new: str, context: int = 1, limit: int = 200) -> list[dict]:
    """[{op: changed|added|removed, old: [lines], new: [lines], before: [...], after: [...]}]"""
    a, b = (old or "").splitlines(), (new or "").splitlines()
    blocks = []
    for tag, i1, i2, j1, j2 in difflib.SequenceMatcher(None, a, b, autojunk=False).get_opcodes():
        if tag == "equal":
            continue
        op = {"replace": "changed", "insert": "added", "delete": "removed"}[tag]
        blocks.append({"op": op, "old": a[i1:i2][:60], "new": b[j1:j2][:60],
                       "before": a[max(0, i1 - context):i1], "after": a[i2:i2 + context]})
        if len(blocks) >= limit:
            break
    return blocks


def change_flags(blocks: list[dict]) -> list[dict]:
    """Which kinds of important information changed, with the new (or removed) line as evidence."""
    flags, seen = [], set()
    for b in blocks:
        for line in (b["new"] or b["old"]):
            for name, rx in FLAG_RULES:
                if rx.search(line) and (name, line) not in seen:
                    seen.add((name, line))
                    flags.append({"type": name, "op": b["op"], "line": line[:300]})
    return flags[:60]


def summary(blocks: list[dict]) -> str:
    added = sum(len(b["new"]) for b in blocks if b["op"] in ("added", "changed"))
    removed = sum(len(b["old"]) for b in blocks if b["op"] in ("removed", "changed"))
    return f"{len(blocks)} change block(s): {added} line(s) new or changed, {removed} line(s) removed or replaced"
