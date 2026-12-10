"""Names and court words that help the recogniser spell what this lawyer is likely to say
(§7.4). They are client names: build and send them only with the workspace's AI consent.

Most useful first; each adapter keeps as many as its vendor allows.
"""

from collections.abc import Sequence
from datetime import date
from uuid import UUID

from lawtion.db.seed import court_day
from lawtion.domain.schemas import CaseSummary

COURT_WORDS = ("vakalat", "adjourned", "HMOP", "OS", "CC", "Crl MP", "498A")


def _names(case: CaseSummary) -> list[str]:
    return [n for n in (case.client_name, case.petitioner, case.respondent) if n]


def session_keyterms(
    cases: Sequence[CaseSummary], *, today: date, case_id: UUID | None = None
) -> list[str]:
    """The case the mic was opened from, then today's and the next court day's cases, then
    court words, then everyone else (the context lists soonest first)."""
    soon = {court_day(today, 0), court_day(today, 1)}
    opened = [c for c in cases if c.id == case_id]
    listed = [c for c in cases if c.next_date in soon]
    terms = [n for c in opened for n in [*_names(c), c.case_number or ""]]
    terms += [n for c in listed for n in _names(c)]
    terms += COURT_WORDS
    terms += [n for c in cases for n in _names(c)]
    return list(dict.fromkeys(t for t in terms if t))
