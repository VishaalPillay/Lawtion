"""The spoken answer names the hall as the diary holds it, never "Hall Hall 1"."""

from uuid import uuid4

import pytest

from lawtion.domain.schemas import CaseSummary
from lawtion.understand.answer import _listed


def _case(court_hall: str | None) -> CaseSummary:
    return CaseSummary(
        id=uuid4(),
        case_number="H.M.O.P. No. 156 of 2025",
        title="Lakshmi vs Karthik",
        petitioner="Lakshmi",
        respondent="Karthik",
        court_hall=court_hall,
        next_item_no=7,
        next_purpose="Counter",
    )


@pytest.mark.parametrize(
    ("court_hall", "expected"),
    [
        ("Hall 1", "Hall 1, item 7, Counter"),
        ("Court 7", "Court 7, item 7, Counter"),
        ("4", "Hall 4, item 7, Counter"),
        (None, "item 7, Counter"),
        ("  ", "item 7, Counter"),
    ],
)
def test_hall_is_said_once(court_hall: str | None, expected: str) -> None:
    assert _listed(_case(court_hall)) == expected
