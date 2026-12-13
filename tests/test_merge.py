"""Combining edits made in different paragraphs: the rule, the store's use of it, and the editor's copy."""

import json
import random
import shutil
import subprocess
from pathlib import Path

import pytest

from harness.merge import merge_text, split_paragraphs
from harness.store import KEEP_TEXT, Store, StoreError

BASE = "# Title\n\nFirst paragraph, about the harbour.\n\nSecond paragraph, about the lamp.\n\nThird paragraph, about the storm.\n"
ROOT = Path(__file__).resolve().parents[1]


def test_splitting_loses_nothing():
    for text in (BASE, "", "one line", "a\n\n\n\nb", "a\r\n\r\nb\r\n", "a\n  \n\t\nb\n", "\n\nstarts with a break"):
        assert "".join(split_paragraphs(text)) == text


def test_edits_in_different_paragraphs_are_both_kept():
    mine = BASE.replace("about the harbour", "about the old harbour")
    theirs = BASE.replace("about the storm", "about the coming storm")
    merged = merge_text(BASE, mine, theirs)
    assert merged == BASE.replace("about the harbour", "about the old harbour").replace("about the storm", "about the coming storm")
    assert merge_text(BASE, theirs, mine) == merged


def test_edits_in_the_same_paragraph_are_not_combined():
    mine = BASE.replace("about the lamp", "about the brass lamp")
    theirs = BASE.replace("Second paragraph", "The second paragraph")
    assert merge_text(BASE, mine, theirs) is None


def test_a_new_paragraph_beside_an_edited_one_is_combined_whole_or_not_at_all():
    theirs = BASE.replace("about the lamp", "about the brass lamp")
    after = BASE.replace("about the lamp.\n", "about the lamp.\n\nA new paragraph.\n")
    assert merge_text(BASE, after, theirs) == after.replace("about the lamp", "about the brass lamp")
    # Put in just before the edited paragraph, the two changes touch. Refusing is allowed; a wrong mix is not.
    before = BASE.replace("Second paragraph", "A new paragraph.\n\nSecond paragraph")
    assert merge_text(BASE, before, theirs) in (None, before.replace("about the lamp", "about the brass lamp"))


def test_a_new_paragraph_and_an_edit_further_away_are_combined():
    mine = BASE + "\nA new last paragraph.\n"
    theirs = BASE.replace("about the harbour", "about the old harbour")
    merged = merge_text(BASE, mine, theirs)
    assert merged == theirs + "\nA new last paragraph.\n"


def test_two_new_last_paragraphs_are_not_combined():
    assert merge_text(BASE, BASE + "\nMine.\n", BASE + "\nTheirs.\n") is None


def test_a_deleted_paragraph_and_an_edit_elsewhere_are_combined():
    mine = BASE.replace("Second paragraph, about the lamp.\n\n", "")
    theirs = BASE.replace("# Title", "# A better title")
    assert merge_text(BASE, mine, theirs) == mine.replace("# Title", "# A better title")


def test_the_same_change_on_both_sides_is_made_once():
    both = BASE.replace("about the lamp", "about the brass lamp")
    other = both.replace("# Title", "# A better title")
    assert merge_text(BASE, both, both) == both
    assert merge_text(BASE, both, other) == other


def test_one_side_unchanged_gives_the_other():
    changed = BASE.replace("storm", "gale")
    assert merge_text(BASE, changed, BASE) == changed
    assert merge_text(BASE, BASE, changed) == changed


def test_windows_line_ends_are_kept_as_they_are():
    base = "One.\r\n\r\nTwo.\r\n\r\nThree.\r\n"
    merged = merge_text(base, base.replace("One", "1"), base.replace("Three", "3"))
    assert merged == "1.\r\n\r\nTwo.\r\n\r\n3.\r\n"


def _random_document(rng, paragraphs):
    words = "the lamp storm harbour keeper light door stairs sea night gull rope".split()
    return "\n\n".join(" ".join(rng.choice(words) for _ in range(rng.randint(3, 12))) + "." for _ in range(paragraphs)) + "\n"


def test_nothing_outside_the_changed_paragraphs_is_ever_altered():
    rng = random.Random(7)
    combined = refused = 0
    for _ in range(400):
        count = rng.randint(3, 14)
        base_paragraphs = _random_document(rng, count).rstrip("\n").split("\n\n")
        mine, theirs = list(base_paragraphs), list(base_paragraphs)
        i, j = rng.randrange(count), rng.randrange(count)
        mine[i] = mine[i] + " MINE"
        theirs[j] = "THEIRS " + theirs[j]
        base = "\n\n".join(base_paragraphs) + "\n"
        merged = merge_text(base, "\n\n".join(mine) + "\n", "\n\n".join(theirs) + "\n")
        if i == j:
            assert merged is None
            refused += 1
            continue
        combined += 1
        result = merged.rstrip("\n").split("\n\n")
        assert len(result) == count
        for k, paragraph in enumerate(result):
            expected = mine[k] if k == i else theirs[k] if k == j else base_paragraphs[k]
            assert paragraph == expected
    assert combined > 300 and refused > 10


# ---- the store ---------------------------------------------------------


@pytest.fixture
def store(tmp_path):
    return Store(str(tmp_path))


def _paragraphs(store):
    return store.get_document("lighthouse")["content"]


def test_a_save_against_an_older_version_is_combined(store):
    base = _paragraphs(store)
    parts = split_paragraphs(base)
    first, last = parts[0], parts[-1]
    theirs = base.replace(first, first + " (edited on the laptop)", 1)
    store.save_document("lighthouse", 1, theirs, actor="laptop")
    mine = base[: len(base) - len(last)] + last.rstrip("\n") + " (typed on the phone)\n"
    result = store.save_document("lighthouse", 1, mine, actor="phone")
    assert result["merged"] and result["saved"] and result["revision"] == 3
    assert "(edited on the laptop)" in result["content"] and "(typed on the phone)" in result["content"]
    assert result["other_content"] == theirs and result["other_by"] == "laptop"
    assert store.get_document("lighthouse")["content"] == result["content"]
    notes = [entry["note"] for entry in store.history("lighthouse")]
    assert notes[-1].startswith("typed, combined")
    assert all("content" not in entry for entry in store.history("lighthouse"))


def test_a_save_that_meets_the_other_change_is_refused_and_saves_nothing(store):
    base = _paragraphs(store)
    first = split_paragraphs(base)[0]
    store.save_document("lighthouse", 1, base.replace(first, first + " (laptop)", 1), actor="laptop")
    with pytest.raises(StoreError) as refused:
        store.save_document("lighthouse", 1, base.replace(first, "(phone) " + first, 1), actor="phone")
    assert refused.value.code == "revision_conflict"
    assert "(phone)" not in store.get_document("lighthouse")["content"]
    assert store.get_document("lighthouse")["revision"] == 2


def test_a_version_too_old_to_have_its_text_is_refused_as_before(store):
    base = _paragraphs(store)
    parts = split_paragraphs(base)
    text = base
    for n in range(KEEP_TEXT + 2):
        text = text.replace(parts[0], parts[0] + f" {n}", 1) if n == 0 else text + f"\nLine {n}.\n"
        store.save_document("lighthouse", n + 1, text, actor="laptop")
    with pytest.raises(StoreError) as refused:
        store.save_document("lighthouse", 1, base.replace(parts[2], parts[2] + " (phone)", 1), actor="phone")
    assert refused.value.code == "revision_conflict"


def test_state_saved_before_versions_kept_their_text_still_loads(tmp_path):
    Store(str(tmp_path)).save_document("lighthouse", 1, "# Older harness\n\nOne.\n\nTwo.\n\nThree.\n", actor="laptop")
    state = json.loads((tmp_path / "state.json").read_text())
    for doc in state["documents"].values():
        for entry in doc["history"]:
            entry.pop("content", None)
    (tmp_path / "state.json").write_text(json.dumps(state))
    again = Store(str(tmp_path))
    base = again.get_document("lighthouse")["content"]
    # The newest version's text is known, so edits made against it can still be combined.
    again.save_document("lighthouse", 2, base.replace("One.", "One, on the laptop."), actor="laptop")
    combined = again.save_document("lighthouse", 2, base.replace("Three.", "Three, on the phone."), actor="phone")
    assert combined["merged"] and "on the laptop" in combined["content"] and "on the phone" in combined["content"]
    # A version older than that has no text kept, so it is refused as before.
    with pytest.raises(StoreError):
        again.save_document("lighthouse", 1, "# changed\n" + base, actor="phone")


# ---- the editor's copy -------------------------------------------------


def _in_the_editor(cases):
    script = (
        "import { mergeText } from './web/src/merge.js';"
        "let data='';process.stdin.on('data',d=>data+=d).on('end',()=>"
        "process.stdout.write(JSON.stringify(JSON.parse(data).map(c=>mergeText(c[0],c[1],c[2])))));"
    )
    done = subprocess.run(
        ["node", "--input-type=module", "-e", script], input=json.dumps(cases), capture_output=True, text=True, cwd=ROOT, check=True
    )
    return json.loads(done.stdout)


@pytest.mark.skipif(shutil.which("node") is None, reason="needs Node")
def test_the_editors_copy_keeps_both_edits_and_alters_nothing_else():
    """web/src/merge.js on one edit a side: refused in the same paragraph, exact in different ones."""
    rng = random.Random(11)
    cases, expected = [], []
    for _ in range(300):
        count = rng.randint(3, 12)
        base = _random_document(rng, count).rstrip("\n").split("\n\n")
        mine, theirs, both = list(base), list(base), list(base)
        i, j = rng.randrange(count), rng.randrange(count)
        mine[i] = both[i] = mine[i] + " MINE"
        theirs[j] = both[j] = "THEIRS " + theirs[j]
        cases.append(["\n\n".join(x) + "\n" for x in (base, mine, theirs)])
        expected.append(None if i == j else "\n\n".join(both) + "\n")
    assert _in_the_editor(cases) == expected
    assert sum(e is None for e in expected) > 10


@pytest.mark.skipif(shutil.which("node") is None, reason="needs Node")
def test_the_editors_copy_and_the_server_agree_whenever_both_combine():
    rng = random.Random(12)
    cases = []
    for _ in range(300):
        count = rng.randint(3, 10)
        base = _random_document(rng, count).rstrip("\n").split("\n\n")
        mine, theirs = list(base), list(base)
        for side, tag in ((mine, "MINE"), (theirs, "THEIRS")):
            for _ in range(rng.randint(1, 2)):
                k = rng.randrange(len(side))
                action = rng.choice(["edit", "edit", "add", "drop"])
                if action == "edit":
                    side[k] = side[k] + " " + tag
                elif action == "add":
                    side.insert(k, tag + f" paragraph {rng.random()}.")
                elif len(side) > 2:
                    del side[k]
        cases.append(["\n\n".join(x) + "\n" for x in (base, mine, theirs)])
    in_editor = _in_the_editor(cases)
    swapped = _in_the_editor([[b, t, m] for b, m, t in cases])
    agreed = 0
    for (base, mine, theirs), one, other in zip(cases, in_editor, swapped):
        assert one == other  # which side is "mine" makes no difference
        on_server = merge_text(base, mine, theirs)
        if one is not None and on_server is not None:
            assert one == on_server
            agreed += 1
    assert agreed > 30
