"""Exact-text edits.

The AI names the text it wants to change and the replacement. The server finds
the position and refuses anything ambiguous.

Two matching modes:

* strict: the quoted text must match the document character for character.
* tolerant: if there is no exact match, the server looks for the passage while
  treating a short, fixed list of things as equivalent: quote styles, dash
  types, kinds of space (including line wraps), an ellipsis character versus
  three dots, and accents written as one character or two. It must match in
  exactly one place. The server then applies only what the AI changed: the
  unchanged start and end of the passage are kept exactly as the document has
  them, and only the changed middle is taken from the AI's text.

In both modes a passage that cannot be matched is refused, and the refusal
carries the exact text as it stands in the document so the AI can retry.
"""

from __future__ import annotations

import difflib
import unicodedata
from dataclasses import asdict, dataclass
from typing import Any

CONTEXT_CHARS = 40
MAX_EXCERPTS = 5

_PUNCT_MAP = {
    "\u2018": "'", "\u2019": "'", "\u201a": "'", "\u201b": "'", "\u2032": "'",
    "\u201c": '"', "\u201d": '"', "\u201e": '"', "\u201f": '"', "\u2033": '"',
    "\u2010": "-", "\u2011": "-", "\u2012": "-", "\u2013": "-", "\u2014": "-",
    "\u2015": "-", "\u2212": "-",
    "\u2026": "...",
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
    match: str = "exact"  # "exact", or "tolerant" when found through the equivalences above
    quoted_text: str = ""  # for a tolerant match, the text the AI actually sent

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


def _common_prefix(a: str, b: str) -> int:
    n = 0
    limit = min(len(a), len(b))
    while n < limit and a[n] == b[n]:
        n += 1
    return n


def _tolerant_match(content: str, old_text: str, new_text: str) -> dict[str, Any] | None:
    """Find old_text under the listed equivalences and work out the edit to make
    on the document's own text. Returns None when there is no such match."""
    folded_content, origin_c = _fold(content)
    folded_old, origin_a = _fold(old_text)
    if not folded_old.strip():
        return None
    hits = _find_all(folded_content, folded_old)
    if not hits:
        return None
    n = len(folded_old)

    def span(hit: int) -> tuple[int, int]:
        start = origin_c[hit]
        end = origin_c[hit + n - 1] + 1
        while end < len(content) and unicodedata.category(content[end]) == "Mn":
            end += 1  # keep an accent with its letter
        return start, end

    if len(hits) > 1:
        return {"ambiguous": [span(h) for h in hits]}
    hit = hits[0]
    span_start, span_end = span(hit)

    # Points where the AI's text and the document's text line up cleanly, as
    # (index in old_text, index in the document). A new point starts wherever
    # both sides move on to a new character, so a point never falls inside an
    # ellipsis, a run of spaces or a letter with its accent.
    points: list[tuple[int, int]] = [(0, span_start)]
    for k in range(1, n):
        if origin_a[k] != origin_a[k - 1] and origin_c[hit + k] != origin_c[hit + k - 1]:
            points.append((origin_a[k], origin_c[hit + k]))
    points.append((len(old_text), span_end))

    # What the AI changed is the middle left after removing the start and end
    # that old_text and new_text share. Keep the document's own characters for
    # that start and end; take only the middle from the AI.
    prefix = _common_prefix(old_text, new_text)
    suffix = _common_prefix(old_text[prefix:][::-1], new_text[prefix:][::-1])
    keep_until = max(i for i, (a, _) in enumerate(points) if a <= prefix)
    keep_from = min(i for i, (a, _) in enumerate(points) if a >= len(old_text) - suffix)
    keep_from = max(keep_from, keep_until)
    a_until, c_until = points[keep_until]
    a_from, c_from = points[keep_from]
    middle = new_text[a_until : len(new_text) - (len(old_text) - a_from)]
    exact_old = content[span_start:span_end]
    exact_new = content[span_start:c_until] + middle + content[c_from:span_end]
    return {"start": span_start, "end": span_end, "old_text": exact_old, "new_text": exact_new}


def describe_style(content: str) -> dict[str, str]:
    """Which quote and dash style a document uses, so the AI can write new text to match."""
    curly = sum(content.count(ch) for ch in "\u2018\u2019\u201c\u201d")
    straight = content.count('"') + content.count("'")
    if curly and not straight:
        quotes = "curly"
    elif straight and not curly:
        quotes = "straight"
    elif curly and straight:
        quotes = "mixed"
    else:
        quotes = "none yet"
    if "\u2014" in content:
        dashes = "a long dash (\u2014)"
    elif "\u2013" in content:
        dashes = "a short dash (\u2013)"
    elif " -- " in content or " - " in content:
        dashes = "hyphens"
    else:
        dashes = "none yet"
    return {"quotes": quotes, "dashes": dashes}


def style_note(content: str) -> str:
    style = describe_style(content)
    parts = []
    if style["quotes"] in {"curly", "straight"}:
        parts.append(f"{style['quotes']} quotation marks and apostrophes")
    if style["dashes"] != "none yet":
        parts.append(f"{style['dashes']} for dashes")
    if not parts:
        return ""
    return "Style: this document uses " + ", and ".join(parts) + ". Write new text the same way."


def resolve_edits(content: str, edits: list[dict[str, Any]], mode: str = "strict") -> list[ResolvedEdit]:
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
        if mode == "tolerant":
            found = _tolerant_match(content, old_text, new_text)
            if found and "ambiguous" in found:
                spans = found["ambiguous"]
                raise PatchError(
                    "ambiguous_old_text",
                    f"old_text matches {len(spans)} places. Quote more of the surrounding text so it is unique.",
                    {
                        "edit": index,
                        "occurrences": len(spans),
                        "matches": [_excerpt(content, a, b) for a, b in spans[:MAX_EXCERPTS]],
                    },
                )
            if found:
                if found["old_text"] == found["new_text"]:
                    raise PatchError(
                        "no_change",
                        "The document already reads that way once differences in quotes, dashes and spacing are set aside.",
                        {"edit": index, "exact_text": found["old_text"]},
                    )
                resolved.append(
                    ResolvedEdit(
                        index=index,
                        start=found["start"],
                        end=found["end"],
                        old_text=found["old_text"],
                        new_text=found["new_text"],
                        reason=reason,
                        start_utf16=utf16_offset(content, found["start"]),
                        end_utf16=utf16_offset(content, found["end"]),
                        match="tolerant",
                        quoted_text=old_text,
                    )
                )
                continue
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
