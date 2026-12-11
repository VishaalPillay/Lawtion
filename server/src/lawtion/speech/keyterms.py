"""Words that help the recogniser spell what this lawyer is likely to say (§7.4).

Diary names are sent only for the case the mic was opened from. A hint pulls what was heard
towards itself: with every diary name sent, "Suraj Bapu" came back as "Saravanan", and a
lawyer got "Suresh Babu" written over a name they did say (2026-12-11). A name nobody said is
worse than one spelled oddly: case matching is fuzzy and shows the diary's own spelling.

Names are client data: build and send them only with the workspace's AI consent.
"""

from collections.abc import Sequence
from uuid import UUID

from lawtion.domain.schemas import CaseSummary

COURT_WORDS = ("vakalat", "adjourned", "HMOP", "OS", "CC", "Crl MP", "498A")


def session_keyterms(cases: Sequence[CaseSummary], *, case_id: UUID | None = None) -> list[str]:
    """The names and number of the case the mic was opened from, then court words."""
    terms = [
        term
        for c in cases
        if c.id == case_id
        for term in (c.client_name, c.petitioner, c.respondent, c.case_number)
        if term
    ]
    return list(dict.fromkeys([*terms, *COURT_WORDS]))
