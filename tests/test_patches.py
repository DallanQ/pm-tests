import pytest

from harness.patches import PatchError, apply_edits, resolve_edits, utf16_offset
from harness.samples import LIGHTHOUSE, SAMPLER


def edit(old, new, reason=""):
    return {"old_text": old, "new_text": new, "reason": reason}


def test_simple_fix_leaves_everything_else_untouched():
    resolved = resolve_edits(LIGHTHOUSE, [edit("She open the door.", "She opened the door.")])
    out = apply_edits(LIGHTHOUSE, resolved)
    assert "She opened the door." in out
    assert out.replace("She opened the door.", "She open the door.") == LIGHTHOUSE


def test_straight_quote_is_a_near_miss_not_a_match():
    with pytest.raises(PatchError) as err:
        resolve_edits(LIGHTHOUSE, [edit('"You\'re late," said a voice', '"You are late," said a voice')])
    assert err.value.code == "old_text_not_found_near_miss"
    candidate = err.value.details["candidates"][0]
    assert candidate["exact_text"] == "\u201cYou\u2019re late,\u201d said a voice"
    assert any("quotation mark" in d for d in candidate["differences"])
    # The exact text the server returned now resolves.
    assert resolve_edits(LIGHTHOUSE, [edit(candidate["exact_text"], "x")])


def test_ordinary_space_for_non_breaking_space_is_a_near_miss():
    with pytest.raises(PatchError) as err:
        resolve_edits(LIGHTHOUSE, [edit("at 9 p.m., an hour", "at nine, an hour")])
    assert err.value.code == "old_text_not_found_near_miss"
    assert "\u00a0" in err.value.details["candidates"][0]["exact_text"]


def test_hyphen_for_em_dash_is_a_near_miss():
    with pytest.raises(PatchError) as err:
        resolve_edits(LIGHTHOUSE, [edit("paraffin and salt-and something", "paraffin and something")])
    assert err.value.code == "old_text_not_found_near_miss"


def test_ambiguous_text_is_refused_with_excerpts():
    with pytest.raises(PatchError) as err:
        resolve_edits(LIGHTHOUSE, [edit("the lamp", "the light")])
    assert err.value.code == "ambiguous_old_text"
    assert err.value.details["occurrences"] >= 2
    assert all("line" in m for m in err.value.details["matches"])


def test_missing_text_is_refused():
    with pytest.raises(PatchError) as err:
        resolve_edits(LIGHTHOUSE, [edit("There was a dragon on the stair.", "x")])
    assert err.value.code == "old_text_not_found"


def test_empty_old_text_and_no_change_are_refused():
    with pytest.raises(PatchError) as err:
        resolve_edits(LIGHTHOUSE, [edit("", "x")])
    assert err.value.code == "empty_old_text"
    with pytest.raises(PatchError) as err:
        resolve_edits(LIGHTHOUSE, [edit("Nancy read it twice.", "Nancy read it twice.")])
    assert err.value.code == "no_change"


def test_overlapping_edits_are_refused():
    with pytest.raises(PatchError) as err:
        resolve_edits(LIGHTHOUSE, [edit("She open the door.", "a"), edit("open the door. Inside", "b")])
    assert err.value.code == "overlapping_edits"


def test_several_edits_apply_together_in_any_order():
    edits = [edit("Nancy read it twice.", "Nancy read it three times."), edit("She open the door.", "She opened the door.")]
    out = apply_edits(LIGHTHOUSE, resolve_edits(LIGHTHOUSE, edits))
    assert "three times" in out and "She opened" in out


def test_deletion_and_insertion():
    out = apply_edits(LIGHTHOUSE, resolve_edits(LIGHTHOUSE, [edit(" Then she looked at the lamp, and at the dust on the glass.", "")]))
    assert out.endswith("Nancy read it twice.\n")
    out = apply_edits(LIGHTHOUSE, resolve_edits(LIGHTHOUSE, [edit("## The logbook\n", "## The logbook\n\nIt was raining.\n")]))
    assert "## The logbook\n\nIt was raining.\n\nThe logbook lay open" in out


def test_positions_after_emoji_are_reported_in_browser_units():
    resolved = resolve_edits(SAMPLER, [edit("locked.", "open.")])[0]
    assert SAMPLER[resolved.start : resolved.end] == "locked."
    assert resolved.start_utf16 > resolved.start  # emoji before it count double in a browser
    assert utf16_offset("a\U0001F512b", 2) == 3
    out = apply_edits(SAMPLER, [resolved])
    assert "\U0001F512 open." in out and "\U0001F468\u200d\U0001F469\u200d\U0001F467" in out


def test_one_character_and_two_character_accents_are_distinct():
    # Both spellings of "Cafe" with an accent are in the sampler; each must be found exactly.
    assert len(resolve_edits(SAMPLER, [edit("Caf\u00e9 written", "X written")])) == 1
    assert len(resolve_edits(SAMPLER, [edit("cafe\u0301 written", "x written")])) == 1


# ---- tolerant mode: find the passage loosely, change the document's own text ----

from harness.patches import style_note  # noqa: E402


def tolerant(doc, old, new):
    resolved = resolve_edits(doc, [edit(old, new)], mode="tolerant")
    return resolved[0], apply_edits(doc, resolved)


def test_tolerant_keeps_curly_quotes_the_ai_typed_as_straight():
    found, out = tolerant(LIGHTHOUSE, '"You\'re late," said a voice', '"You are late," said a voice')
    assert found.match == "tolerant" and found.quoted_text.startswith('"You')
    assert "\u201cYou are late,\u201d said a voice" in out
    assert out == LIGHTHOUSE.replace("You\u2019re late", "You are late")  # nothing else moved


def test_tolerant_keeps_a_non_breaking_space_outside_the_change():
    _, out = tolerant(LIGHTHOUSE, "the lighthouse at 9 p.m., an hour", "the old lighthouse at 9 p.m., an hour")
    assert out == LIGHTHOUSE.replace("the lighthouse at 9\u00a0p.m.", "the old lighthouse at 9\u00a0p.m.")


def test_tolerant_lets_the_ai_replace_a_dash_it_typed_as_a_hyphen():
    _, out = tolerant(LIGHTHOUSE, "paraffin and salt-and something", "paraffin and salt, and something")
    assert out == LIGHTHOUSE.replace("salt\u2014and", "salt, and")


def test_tolerant_keeps_line_wraps_outside_the_change():
    doc = "The lamp was dark and\nthe stair was cold,\nand nobody came.\n"
    _, out = tolerant(doc, "The lamp was dark and the stair was cold, and nobody came.", "The lamp was dark and the stair was cold, and somebody came.")
    assert out == "The lamp was dark and\nthe stair was cold,\nand somebody came.\n"


def test_tolerant_treats_three_dots_and_an_ellipsis_alike():
    doc = "She waited\u2026 and then she knocked.\n"
    _, out = tolerant(doc, "She waited... and then she knocked.", "She waited... and then she left.")
    assert out == "She waited\u2026 and then she left.\n"
    # Changing the dots themselves replaces the whole ellipsis, never part of it.
    _, out = tolerant(doc, "She waited... and then", "She waited, and then")
    assert out == "She waited, and then she knocked.\n"


def test_tolerant_matches_an_accent_written_either_way():
    _, out = tolerant(SAMPLER, "Cafe\u0301 written with one character", "Tea written with one character")
    assert "- Tea written with one character, and cafe\u0301 written with two." in out


def test_an_exact_match_wins_over_a_tolerant_one():
    doc = "\u201cNo,\u201d he said. \"No,\" she said.\n"
    found, out = tolerant(doc, '"No,"', '"Yes,"')
    assert found.match == "exact" and out == "\u201cNo,\u201d he said. \"Yes,\" she said.\n"


def test_tolerant_still_refuses_what_is_outside_the_list():
    with pytest.raises(PatchError) as err:  # a different word is not an equivalence
        resolve_edits(LIGHTHOUSE, [edit("She opens the door.", "She opened the door.")], mode="tolerant")
    assert err.value.code == "old_text_not_found"
    with pytest.raises(PatchError) as err:  # two places match once quotes are set aside
        resolve_edits("\u201cNo,\u201d he said. \u201cNo,\u201d she said.\n", [edit('"No,"', '"Yes,"')], mode="tolerant")
    assert err.value.code == "ambiguous_old_text" and err.value.details["occurrences"] == 2


def test_tolerant_reports_when_nothing_would_change():
    with pytest.raises(PatchError) as err:
        resolve_edits(LIGHTHOUSE, [edit('"You\'re late,"', "\u201cYou\u2019re late,\u201d")], mode="tolerant")
    assert err.value.code == "no_change"


def test_an_exact_match_is_never_downgraded_to_tolerant():
    found, _ = tolerant(LIGHTHOUSE, "She open the door.", "She opened the door.")
    assert found.match == "exact"


def test_tolerant_never_touches_text_outside_the_matched_passage():
    """Plain-typed quotations of many passages, each with one word changed:
    the result must equal the original with only that word changed."""
    import random

    plain = str.maketrans({"\u2018": "'", "\u2019": "'", "\u201c": '"', "\u201d": '"', "\u2014": "-", "\u00a0": " ", "\n": " "})
    rng = random.Random(7)
    words = [(m.start(), m.end()) for m in __import__("re").finditer(r"[A-Za-z]{4,}", LIGHTHOUSE)]
    checked = 0
    for _ in range(2000):
        w_start, w_end = rng.choice(words)
        start = max(0, w_start - rng.randint(5, 60))
        end = min(len(LIGHTHOUSE), w_end + rng.randint(5, 60))
        passage = LIGHTHOUSE[start:end]
        if passage != passage.strip() or "  " in passage.translate(plain):
            continue  # skip passages that start or end in a space, or span a blank line
        old = passage.translate(plain)
        cut_a, cut_b = w_start - start, w_end - start
        new = old[:cut_a] + "CHANGED" + old[cut_b:]
        try:
            resolved = resolve_edits(LIGHTHOUSE, [edit(old, new)], mode="tolerant")
        except PatchError as err:
            assert err.code == "ambiguous_old_text", err.code
            continue
        out = apply_edits(LIGHTHOUSE, resolved)
        assert out == LIGHTHOUSE[:w_start] + "CHANGED" + LIGHTHOUSE[w_end:]
        checked += 1
    assert checked > 150


def test_style_note_tells_the_ai_how_the_document_is_written():
    assert "curly quotation marks" in style_note(LIGHTHOUSE) and "long dash" in style_note(LIGHTHOUSE)
    assert style_note("plain words only\n") == ""
