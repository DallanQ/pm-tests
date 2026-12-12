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
    assert candidate["exact_text"] == "“You’re late,” said a voice"
    assert any("quotation mark" in d for d in candidate["differences"])
    # The exact text the server returned now resolves.
    assert resolve_edits(LIGHTHOUSE, [edit(candidate["exact_text"], "x")])


def test_ordinary_space_for_non_breaking_space_is_a_near_miss():
    with pytest.raises(PatchError) as err:
        resolve_edits(LIGHTHOUSE, [edit("at 9 p.m., an hour", "at nine, an hour")])
    assert err.value.code == "old_text_not_found_near_miss"
    assert " " in err.value.details["candidates"][0]["exact_text"]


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
    assert "\U0001F512 open." in out and "\U0001F468‍\U0001F469‍\U0001F467" in out


def test_one_character_and_two_character_accents_are_distinct():
    # Both spellings of "Cafe" with an accent are in the sampler; each must be found exactly.
    assert len(resolve_edits(SAMPLER, [edit("Café written", "X written")])) == 1
    assert len(resolve_edits(SAMPLER, [edit("café written", "x written")])) == 1
