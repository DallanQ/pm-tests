"""Exact-text edits.

The AI names the exact text it wants to change and the replacement. The server
finds the position, refuses anything ambiguous, and never applies a fuzzy match.
When the quoted text is not found, the server looks for a near miss (curly
quotes, non-breaking spaces, dashes, accents) and reports the exact text as it
stands in the document, so the AI can retry. The near miss is a diagnostic only.
"""

from __future__ import annotations

import difflib
import unicodedata
from dataclasses import asdict, dataclass
from typing import Any

CONTEXT_CHARS = 40
MAX_EXCERPTS = 5

_PUNCT_MAP = {
    "‘": "'", "’": "'", "‚": "'", "‛": "'", "′": "'",
    "“": '"', "”": '"', "„": '"', "‟": '"', "″": '"',
    "‐": "-", "‑": "-", "‒": "-", "–": "-", "—": "-",
    "―": "-", "−": "-",
    "…": "...",
}


class PatchError(Exception):
    """A structured refusal. `code` is stable; `details` is safe to show the AI."""

    def __init__(self, code: str, message: str, details: dict[str, Any] | None = None):
        super().__init__(message)
        self.code = code
        self.message = message
        self.details = details or {}

    def to_dict(self) -> dict[str, Any]:
        return {"error": self.code, "message": self.message, **self.details}


@dataclass
class ResolvedEdit:
    index: int
    start: int  # code point offsets into the document
    end: int
    old_text: str
    new_text: str
    reason: str
    start_utf16: int  # the same positions counted the way a browser counts them
    end_utf16: int

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def utf16_offset(text: str, codepoint_offset: int) -> int:
    """Convert a Python (code point) offset into a JavaScript (UTF-16) offset."""
    extra = sum(1 for ch in text[:codepoint_offset] if ord(ch) > 0xFFFF)
    return codepoint_offset + extra


def _find_all(haystack: str, needle: str) -> list[int]:
    hits: list[int] = []
    start = 0
    while True:
        i = haystack.find(needle, start)
        if i < 0:
            return hits
        hits.append(i)
        start = i + 1


def _line_number(text: str, offset: int) -> int:
    return text.count("\n", 0, offset) + 1


def _excerpt(text: str, start: int, end: int) -> dict[str, Any]:
    a = max(0, start - CONTEXT_CHARS)
    b = min(len(text), end + CONTEXT_CHARS)
    return {
        "line": _line_number(text, start),
        "excerpt": text[a:b],
        "exact_text": text[start:end],
    }


def _fold(text: str) -> tuple[str, list[int]]:
    """Fold typographic variants. Returns the folded text and, for each folded
    character, the index of the original character it came from."""
    out: list[str] = []
    origin: list[int] = []
    last_space = False
    for i, ch in enumerate(text):
        rep = _PUNCT_MAP.get(ch)
        if rep is None:
            if ch.isspace() or unicodedata.category(ch) == "Zs":
                rep = " "
            else:
                rep = "".join(
                    c for c in unicodedata.normalize("NFKD", ch) if unicodedata.category(c) != "Mn"
                )
        for c in rep:
            if c == " ":
                if last_space:
                    continue
                last_space = True
            else:
                last_space = False
            out.append(c)
            origin.append(i)
    return "".join(out), origin


def _char_label(ch: str) -> str:
    try:
        name = unicodedata.name(ch).lower()
    except ValueError:
        name = "unnamed character"
    return f"{ch!r} ({name}, U+{ord(ch):04X})"


def _differences(wanted: str, actual: str) -> list[str]:
    notes: list[str] = []
    for tag, i1, i2, j1, j2 in difflib.SequenceMatcher(None, wanted, actual, autojunk=False).get_opcodes():
        if tag == "equal":
            continue
        yours = wanted[i1:i2]
        theirs = actual[j1:j2]
        if len(yours) == 1 and len(theirs) == 1:
            notes.append(f"you sent {_char_label(yours)} where the document has {_char_label(theirs)}")
        else:
            notes.append(f"you sent {yours!r} where the document has {theirs!r}")
        if len(notes) >= 6:
            break
    return notes


def _near_miss(content: str, old_text: str) -> dict[str, Any] | None:
    folded_content, origin = _fold(content)
    folded_old, _ = _fold(old_text)
    folded_old = folded_old.strip()
    if not folded_old:
        return None
    hits = _find_all(folded_content, folded_old)
    if not hits:
        return None
    candidates = []
    for hit in hits[:MAX_EXCERPTS]:
        start = origin[hit]
        end = origin[hit + len(folded_old) - 1] + 1
        exact = content[start:end]
        candidates.append(
            {
                "line": _line_number(content, start),
                "exact_text": exact,
                "differences": _differences(old_text, exact),
            }
        )
    return {"near_miss_count": len(hits), "candidates": candidates}


def _closest_line(content: str, old_text: str) -> dict[str, Any] | None:
    first = old_text.strip().splitlines()[0] if old_text.strip() else ""
    if len(first) < 8:
        return None
    best: tuple[float, int, str] | None = None
    for n, line in enumerate(content.splitlines(), start=1):
        if not line.strip():
            continue
        ratio = difflib.SequenceMatcher(None, first, line, autojunk=False).ratio()
        if best is None or ratio > best[0]:
            best = (ratio, n, line)
    if best and best[0] >= 0.6:
        return {"line": best[1], "text": best[2], "similarity": round(best[0], 2)}
    return None


def resolve_edits(content: str, edits: list[dict[str, Any]]) -> list[ResolvedEdit]:
    """Find every edit's position. All edits must resolve, or none do."""
    if not edits:
        raise PatchError("no_edits", "Send at least one edit.")
    resolved: list[ResolvedEdit] = []
    for index, edit in enumerate(edits):
        old_text = edit.get("old_text") or ""
        new_text = edit.get("new_text")
        reason = (edit.get("reason") or "").strip()
        if new_text is None:
            raise PatchError("missing_new_text", "Each edit needs new_text. Use an empty string to delete.", {"edit": index})
        if old_text == "":
            raise PatchError(
                "empty_old_text",
                "old_text cannot be empty. To insert, quote the text next to the insertion point "
                "and repeat it inside new_text.",
                {"edit": index},
            )
        if old_text == new_text:
            raise PatchError("no_change", "old_text and new_text are identical.", {"edit": index})
        hits = _find_all(content, old_text)
        if len(hits) == 1:
            start = hits[0]
            end = start + len(old_text)
            resolved.append(
                ResolvedEdit(
                    index=index,
                    start=start,
                    end=end,
                    old_text=old_text,
                    new_text=new_text,
                    reason=reason,
                    start_utf16=utf16_offset(content, start),
                    end_utf16=utf16_offset(content, end),
                )
            )
            continue
        if len(hits) > 1:
            raise PatchError(
                "ambiguous_old_text",
                f"old_text occurs {len(hits)} times. Quote more of the surrounding text so it is unique.",
                {
                    "edit": index,
                    "occurrences": len(hits),
                    "matches": [_excerpt(content, h, h + len(old_text)) for h in hits[:MAX_EXCERPTS]],
                },
            )
        details: dict[str, Any] = {"edit": index}
        near = _near_miss(content, old_text)
        if near:
            details.update(near)
            raise PatchError(
                "old_text_not_found_near_miss",
                "old_text does not match the document exactly, but a near match exists. "
                "Nothing was changed. Retry with exact_text copied character for character.",
                details,
            )
        closest = _closest_line(content, old_text)
        if closest:
            details["closest_line"] = closest
        raise PatchError(
            "old_text_not_found",
            "old_text does not occur in the document at this revision. Nothing was changed. "
            "Read the document again and quote the text exactly.",
            details,
        )

    ordered = sorted(resolved, key=lambda e: e.start)
    for a, b in zip(ordered, ordered[1:]):
        if b.start < a.end:
            raise PatchError(
                "overlapping_edits",
                "Two edits overlap. Merge them into one edit.",
                {"edits": [a.index, b.index]},
            )
    return resolved


def apply_edits(content: str, resolved: list[ResolvedEdit]) -> str:
    """Apply resolved edits from the end of the document backwards."""
    for edit in sorted(resolved, key=lambda e: e.start, reverse=True):
        if content[edit.start : edit.end] != edit.old_text:
            raise PatchError("preimage_changed", "The text at the recorded position has changed.", {"edit": edit.index})
        content = content[: edit.start] + edit.new_text + content[edit.end :]
    return content
