"""Case matching against the fictional demo seed (fixtures/seed/demo.yaml)."""

import uuid
from pathlib import Path

import pytest
import yaml

from lawtion.domain.schemas import CaseMatchStatus
from lawtion.matching import CaseRecord, find_case_reference, match_case, normalise_case_number

SEED = Path(__file__).resolve().parents[2] / "fixtures" / "seed" / "demo.yaml"


@pytest.fixture(scope="module")
def cases() -> list[CaseRecord]:
    seed = yaml.safe_load(SEED.read_text(encoding="utf-8"))
    return [
        CaseRecord(
            id=uuid.uuid5(uuid.NAMESPACE_URL, c["case_number"]),
            title=c["title"],
            petitioner=c["petitioner"],
            respondent=c["respondent"],
            case_number=c["case_number"],
        )
        for c in seed["cases"]
    ]


def by_title(cases: list[CaseRecord], title: str) -> uuid.UUID:
    return next(c.id for c in cases if c.title == title)


@pytest.mark.parametrize(
    ("raw", "norm"),
    [
        ("O.S. No. 412 of 2025", "OS/412/2025"),
        ("OS 412/2025", "OS/412/2025"),
        ("C.C. 112 of 2025", "CC/112/2025"),
        ("Crl.M.P. 3301 of 2026", "CRLMP/3301/2026"),
        ("H.M.O.P. No. 156 of 2025", "HMOP/156/2025"),
        ("no case number here", None),
    ],
)
def test_normalise_case_number(raw: str, norm: str | None) -> None:
    assert normalise_case_number(raw) == norm


def test_reference_from_versus() -> None:
    ref = find_case_reference("Ramesh versus Suresh, rental dispute. Adjourned to 14th January.")
    assert (ref.petitioner, ref.respondent) == ("Ramesh", "Suresh")


def test_reference_from_tamil() -> None:
    ref = find_case_reference("ராமு எதிர் சீனு வழக்கு ஜனவரி 8 க்கு ஒத்திவைக்கப்பட்டது.")
    assert (ref.petitioner, ref.respondent) == ("ராமு", "சீனு")


def test_first_names_match_the_right_case(cases: list[CaseRecord]) -> None:
    m = match_case("Ramesh versus Suresh, adjourned to 14th January.", cases)
    assert m.status is CaseMatchStatus.matched
    assert m.case_id == by_title(cases, "Ramesh vs Suresh")


def test_stt_misspelling_still_matches(cases: list[CaseRecord]) -> None:
    m = match_case("Ramesh vs Sharavanan matter posted to 5th Jan.", cases)
    assert m.case_id == by_title(cases, "Ramesh vs Saravanan")


def test_case_number_wins(cases: list[CaseRecord]) -> None:
    m = match_case("In O.S. 88 of 2024 the matter was adjourned.", cases)
    assert m.status is CaseMatchStatus.matched
    assert m.case_id == by_title(cases, "Ramesh vs Saravanan")


def test_same_client_two_cases_is_ambiguous(cases: list[CaseRecord]) -> None:
    """Ramesh has two cases in the seed: never pick one silently."""
    m = match_case("Ramesh Kumar case adjourned to 10th January.", cases)
    assert m.status is CaseMatchStatus.ambiguous
    titles = {c.title for c in m.candidates}
    assert {"Ramesh vs Suresh", "Ramesh vs Saravanan"} <= titles


def test_company_respondent(cases: list[CaseRecord]) -> None:
    m = match_case("Anita Sharma versus Bright Builders, cheque bounce, heard today.", cases)
    assert m.case_id == by_title(cases, "Anita Sharma vs Bright Builders")


def test_unknown_case_is_none(cases: list[CaseRecord]) -> None:
    m = match_case("Pandian versus Rajam, adjourned to 30th December.", cases)
    assert m.status is CaseMatchStatus.none
    assert m.case_id is None


def test_preselected_case_is_respected(cases: list[CaseRecord]) -> None:
    chosen = cases[2].id
    assert match_case("anything at all", cases, preselected=chosen).case_id == chosen


def test_one_spoken_party_name_is_offered_not_attached(cases: list[CaseRecord]) -> None:
    m = match_case(
        "In the Lakshmi partition suit, arguments are complete and orders reserved.", cases
    )
    assert m.status is CaseMatchStatus.ambiguous  # the lawyer picks; never auto-attached
    assert m.case_id is None
    assert m.candidates[0].case_id == by_title(cases, "Lakshmi vs Karthik")


def test_a_name_from_each_side_attaches_the_case(cases: list[CaseRecord]) -> None:
    m = match_case("Lakshmi Karthik matter heard in part today.", cases)
    assert m.status is CaseMatchStatus.matched
    assert m.case_id == by_title(cases, "Lakshmi vs Karthik")


def test_one_name_still_asks(cases: list[CaseRecord]) -> None:
    m = match_case("The Lakshmi matter heard in part today.", cases)
    assert m.status is CaseMatchStatus.ambiguous
