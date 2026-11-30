"""Which draft field each review warning is about.

Warnings are written as sentences in extraction (rules.py, combine.py, merge.py,
grounding.py, pipeline.py). This maps them to a field once, here, so clients get
`{field, text}` instead of matching the wording themselves. A new warning that is about a
field must match a pattern below (tests/test_flags.py runs every eval fixture through it).
"""

import re
from enum import StrEnum


class DraftField(StrEnum):
    outcome = "outcome"
    next_date = "next_date"
    next_purpose = "next_purpose"


_FIELDS: list[tuple[re.Pattern[str], DraftField]] = [
    # "Next date ... guessed", "Two possible next dates", "AI suggested <date> but ...",
    # "Disposed, so no next hearing: the AI's date ... was left out"
    (
        re.compile(r"\bnext\s+dates?\b|\bnext\s+hearing\b|^AI suggested\b", re.I),
        DraftField.next_date,
    ),
    (re.compile(r"\bnext\s+purpose\b", re.I), DraftField.next_purpose),
    (re.compile(r"\boutcome\b", re.I), DraftField.outcome),
]


def flag_field(text: str) -> DraftField | None:
    """The field a warning is about, or None when it is about the whole entry."""
    for pattern, field in _FIELDS:
        if pattern.search(text):
            return field
    return None
