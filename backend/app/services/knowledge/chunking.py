"""Split extracted text into overlapping, heading- and table-aware chunks."""
from __future__ import annotations

import re
from dataclasses import dataclass

from app.services.knowledge.extract import PageText


@dataclass
class Chunk:
    index: int
    page: int | None
    text: str
    section: str | None = None


_WS = re.compile(r"[ \t\u00a0]+")
_MD_HEADING = re.compile(r"^(#{1,4})\s+(.+?)\s*#*$")
_TABLE_LINE = re.compile(r"^\|.*\|$")


def _clean(text: str) -> str:
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    text = re.sub(r"-\n(?=[a-z])", "", text)          # re-join words hyphenated across lines
    lines = [_WS.sub(" ", ln).strip() for ln in text.split("\n")]
    return "\n".join(lines)


def _is_heading_line(line: str) -> tuple[int, str] | None:
    m = _MD_HEADING.match(line)
    if m:
        return len(m.group(1)), m.group(2).strip()
    return None


def _split_table_block(block: str, size: int) -> list[str]:
    """Keep Markdown tables together; if oversized, repeat header rows on splits."""
    if len(block) <= size:
        return [block]
    lines = [ln for ln in block.split("\n") if ln.strip()]
    if len(lines) < 3 or not (_TABLE_LINE.match(lines[0]) and "---" in lines[1]):
        return _split_long(block, size)
    header = lines[:2]
    hdr_text = "\n".join(header)
    parts: list[str] = []
    cur_rows = list(header)
    cur_len = len(hdr_text)
    for row in lines[2:]:
        if len(cur_rows) > 2 and cur_len + 1 + len(row) > size:
            parts.append("\n".join(cur_rows))
            cur_rows = list(header) + [row]
            cur_len = len(hdr_text) + 1 + len(row)
        else:
            cur_rows.append(row)
            cur_len += 1 + len(row)
    if len(cur_rows) > 2:
        parts.append("\n".join(cur_rows))
    return parts or [block]


def _units_with_sections(page: PageText, initial_stack: list[tuple[int, str]]) -> tuple[list[tuple[str | None, str]], list[tuple[int, str]]]:
    """Break a page into (section_path, unit_text) pairs while preserving heading context."""
    text = _clean(page.text)
    stack = list(initial_stack)
    default_sec = page.section

    def cur_section() -> str | None:
        if stack:
            return " > ".join(title for _, title in stack)[:250]
        return default_sec

    if page.unit == "rows":
        return [(cur_section(), ln) for ln in text.split("\n") if ln.strip()], stack

    raw_paras = [p.strip() for p in re.split(r"\n\s*\n", text) if p.strip()]
    out: list[tuple[str | None, str]] = []
    for p in raw_paras:
        lines = p.split("\n")
        # Check if paragraph begins with or contains Markdown headings or table blocks.
        buf: list[str] = []

        def flush_buf() -> None:
            if not buf:
                return
            joined = "\n".join(buf).strip()
            buf.clear()
            if not joined:
                return
            if all(_TABLE_LINE.match(ln) for ln in joined.split("\n") if ln.strip()):
                for part in _split_table_block(joined, 10_000):  # split only in outer pack if needed
                    out.append((cur_section(), part))
            else:
                normalized = re.sub(r"(?<![.:;!?])\n(?=[a-z0-9(])", " ", joined)
                out.append((cur_section(), normalized))

        for ln in lines:
            hd = _is_heading_line(ln)
            if hd:
                flush_buf()
                lvl, title = hd
                while stack and stack[-1][0] >= lvl:
                    stack.pop()
                stack.append((lvl, title))
                out.append((cur_section(), ln))
            else:
                buf.append(ln)
        flush_buf()

    return out, stack


def _split_long(unit: str, size: int) -> list[str]:
    if len(unit) <= size:
        return [unit]
    if all(_TABLE_LINE.match(ln) for ln in unit.split("\n") if ln.strip()):
        return _split_table_block(unit, size)
    sentences = re.split(r"(?<=[.!?।])\s+", unit)
    parts, cur = [], ""
    for s in sentences:
        while len(s) > size:  # no sentence boundary at all: hard split
            parts.append(s[:size])
            s = s[size:]
        if cur and len(cur) + 1 + len(s) > size:
            parts.append(cur)
            cur = s
        else:
            cur = f"{cur} {s}".strip()
    if cur:
        parts.append(cur)
    return parts


def chunk_pages(pages: list[PageText], size: int = 900, overlap: int = 150) -> list[Chunk]:
    """Pack paragraphs (or CSV/XLSX rows) into heading-aware chunks of about `size` chars.

    Chunks never cross a page boundary, so every chunk keeps an accurate page reference.
    Heading context carries across pages of the same document.
    """
    size = max(200, size)
    overlap = max(0, min(overlap, size // 3))
    chunks: list[Chunk] = []
    heading_stack: list[tuple[int, str]] = []

    for page in pages:
        raw_units, heading_stack = _units_with_sections(page, heading_stack)
        units: list[tuple[str | None, str]] = []
        for sec, u in raw_units:
            for part in _split_long(u, size):
                units.append((sec, part))

        cur = ""
        cur_sec: str | None = page.section
        for sec, u in units:
            # Start a fresh chunk on top-level heading transitions when current buffer already has substantial body text.
            heading_jump = _is_heading_line(u) is not None and len(cur) >= size // 2
            if cur and (heading_jump or len(cur) + 2 + len(u) > size):
                chunks.append(Chunk(len(chunks), page.page, cur, cur_sec))
                tail = cur[-overlap:] if overlap and page.unit != "rows" and not heading_jump else ""
                if tail:
                    tail = tail[tail.find(" ") + 1:] if " " in tail else tail
                cur = f"{tail}\n{u}".strip() if tail else u
                cur_sec = sec
            else:
                if not cur:
                    cur_sec = sec
                elif sec and cur_sec != sec and not _is_heading_line(cur.split("\n", 1)[0]):
                    cur_sec = sec
                cur = f"{cur}\n\n{u}" if cur else u
        if cur.strip():
            chunks.append(Chunk(len(chunks), page.page, cur, cur_sec))
    return chunks
