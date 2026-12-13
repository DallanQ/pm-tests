"""Combining two sets of edits to one document, when they are in different paragraphs.

The author types on one device while the document is changed on another (a second device, or an
accepted proposal). If no paragraph was changed by both, the two can be combined and nobody has to
choose. If any paragraph was changed by both, or the two changes touch, nothing is combined and the
editor shows both versions, as before.

    merge_text(base, mine, theirs) -> the combined text, or None when the changes meet

`base` is the text both sides started from. The result is exact: every paragraph comes whole from
one of the three texts, and a paragraph neither side changed is the base's own.
"""

from __future__ import annotations

import difflib
import re

# A paragraph break: a line end, then one or more lines that are empty or hold only spaces.
_BREAK = re.compile(r"(\r?\n(?:[ \t]*\r?\n)+)")


def split_paragraphs(text: str) -> list[str]:
    """Paragraphs and the breaks between them, in order. Joined, they are the text again."""
    return _BREAK.split(text)


def _changes(base: list[str], other: list[str]) -> list[tuple[int, int, list[str]]]:
    matcher = difflib.SequenceMatcher(None, base, other, autojunk=False)
    return [(i1, i2, other[j1:j2]) for tag, i1, i2, j1, j2 in matcher.get_opcodes() if tag != "equal"]


def merge_text(base: str, mine: str, theirs: str) -> str | None:
    if mine == theirs or theirs == base:
        return mine
    if mine == base:
        return theirs
    parts = split_paragraphs(base)
    my_changes = _changes(parts, split_paragraphs(mine))
    their_changes = _changes(parts, split_paragraphs(theirs))
    combined = list(my_changes)
    for theirs_one in their_changes:
        if theirs_one in my_changes:
            continue  # both sides made the same change
        for mine_one in my_changes:
            # Apart means at least one unchanged piece lies between them. Touching counts as meeting.
            apart = mine_one[1] < theirs_one[0] or theirs_one[1] < mine_one[0]
            if not apart:
                return None
        combined.append(theirs_one)
    out = list(parts)
    for start, end, new in sorted(combined, key=lambda change: change[0], reverse=True):
        out[start:end] = new
    return "".join(out)
