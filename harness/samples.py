"""Sample documents. They hold no private text, so the harness can run without a login."""

from __future__ import annotations

import random

LIGHTHOUSE = (
    "# Chapter 1: The Keeper\u2019s Stair\n"
    "\n"
    "Nancy reached the lighthouse at 9\u00a0p.m., an hour after the tide had turned. "
    "The lamp was dark. It had not been dark in forty years.\n"
    "\n"
    "\u201cYou\u2019re late,\u201d said a voice from the stair.\n"
    "\n"
    "She open the door. Inside, the air smelled of paraffin and salt\u2014and something "
    "sweeter underneath, like pipe smoke. The lamp room was three flights up.\n"
    "\n"
    "\u201cI came as soon as I heard,\u201d Nancy said. \u201cWho put out the lamp?\u201d\n"
    "\n"
    "\u201cNobody put it out.\u201d The old keeper stepped into the light of her torch. "
    "\u201cIt was never lit.\u201d\n"
    "\n"
    "## The logbook\n"
    "\n"
    "The logbook lay open on the desk. The last entry was dated Tuesday, in a hand "
    "that was not the keeper\u2019s:\n"
    "\n"
    "> Wick trimmed. Glass cleaned. All well.\n"
    "\n"
    "Nancy read it twice. Then she looked at the lamp, and at the dust on the glass.\n"
)

SAMPLER = (
    "---\n"
    "profile: markdown\n"
    "---\n"
    "\n"
    "# Formatting sampler\n"
    "\n"
    "A page of things that are easy to damage when text is edited by position.\n"
    "\n"
    "## Emoji and accents\n"
    "\n"
    "- A family: \U0001F468\u200D\U0001F469\u200D\U0001F467 and a flag: \U0001F1EB\U0001F1F7\n"
    "- Caf\u00e9 written with one character, and cafe\u0301 written with two.\n"
    "- A long dash \u2014 a short dash \u2013 and a hyphen -.\n"
    "\n"
    "## Quotation\n"
    "\n"
    "> A general blockquote stays a blockquote.\n"
    "\n"
    "## Code\n"
    "\n"
    "```\n"
    "# not a heading\n"
    "> not a quotation\n"
    "```\n"
    "\n"
    "The word after the emoji should still be found: \U0001F512 locked.\n"
)

_SUBJECTS = [
    "The harbour master", "Nancy", "The old keeper", "A gull", "The ferry pilot",
    "The tide", "Someone on the quay", "The postmistress", "The wind", "A fishing boat",
]
_VERBS = [
    "watched", "counted", "remembered", "ignored", "followed", "waited for",
    "listened to", "walked past", "wrote down", "forgot about",
]
_OBJECTS = [
    "the lights along the breakwater", "a name scratched into the rail",
    "the bell that no longer rang", "three crates left on the slip",
    "the last ferry of the evening", "a letter nobody had opened",
    "the smell of rain on the stones", "a lamp in an upstairs window",
    "the chart pinned above the stove", "the sound of the winch",
]
_TAILS = [
    "and said nothing about it.", "as the fog came in.", "for the second time that week.",
    "without knowing why.", "until the kettle boiled.", "and then went home.",
    "while the others slept.", "before anyone else had noticed.",
    "long after it stopped mattering.", "because it was Tuesday.",
]


def long_chapter(paragraphs: int = 140) -> str:
    """About 6,000 words of plain prose for scrolling and typing tests."""
    rng = random.Random(1912)
    parts = ["# Chapter 2: A Long Night on the Quay\n"]
    for n in range(paragraphs):
        if n and n % 20 == 0:
            parts.append(f"## Part {n // 20 + 1}\n")
        sentences = []
        for _ in range(rng.randint(3, 6)):
            sentences.append(
                f"{rng.choice(_SUBJECTS)} {rng.choice(_VERBS)} {rng.choice(_OBJECTS)} {rng.choice(_TAILS)}"
            )
        parts.append(" ".join(sentences) + "\n")
    return "\n".join(parts)


def seed_documents() -> list[dict[str, str]]:
    return [
        {"id": "lighthouse", "name": "Chapter 1 - The Keeper's Stair.md", "content": LIGHTHOUSE},
        {"id": "long-night", "name": "Chapter 2 - A Long Night on the Quay.md", "content": long_chapter()},
        {"id": "sampler", "name": "Formatting sampler.md", "content": SAMPLER},
    ]
