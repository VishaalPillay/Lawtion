"""The file format of the one mic's eval sets: one JSON object per line in
`fixtures/eval/<set>/*.jsonl`. Blank lines and lines starting with `#` are skipped. A typo in
a field name is an error, never a silently skipped check. `fixtures/eval/README.md` has the
keys.
"""

from datetime import date
from enum import StrEnum
from pathlib import Path

from pydantic import BaseModel, ConfigDict, Field, ValidationError

from lawtion.domain.schemas import (
    AdvanceStatus,
    CaseType,
    InputLanguage,
    Intent,
    Language,
    OurSide,
    PaymentMethod,
    QueryType,
)

DEFAULT_TODAY = date(2026, 12, 10)  # a Thursday


class SetName(StrEnum):
    intent = "intent"
    intake = "intake"
    payment = "payment"
    question = "question"


# A name as it should be read, or every spelling that counts (e.g. with a case ending).
Said = str | list[str]


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class Line(_Strict):
    id: str
    lang: InputLanguage
    text: str = Field(min_length=1)
    today: date = DEFAULT_TODAY


class IntentLine(Line):
    intent: Intent


class IntakeExpected(_Strict):
    client_name: Said | None = None
    petitioner: Said | None = None
    respondent: Said | None = None
    client_phone: str | None = None  # E.164
    case_type: CaseType | None = None
    our_side: OurSide | None = None
    client_language: Language | None = None
    court_name: Said | None = None
    court_hall: Said | None = None
    case_number: Said | None = None
    category: Said | None = None  # the matter
    next_date: date | None = None
    appearance_fee: int | None = None  # rupees, as are the next two
    total_fee: int | None = None
    advance: int | None = None
    advance_status: AdvanceStatus | None = None
    opposite_party_phone: str | None = None  # E.164, the other side's own
    opposite_advocate: Said | None = None
    opposite_advocate_phone: str | None = None  # E.164
    allegations: list[str] | None = None  # the usual names (`other_side.py`), any order


class IntakeLine(Line):
    expected: IntakeExpected


class PaymentExpected(_Strict):
    client_name: Said | None = None
    amount: int | None = None  # rupees
    method: PaymentMethod | None = None
    occurred_on: date | None = None


class PaymentLine(Line):
    expected: PaymentExpected


class QuestionExpected(_Strict):
    query_type: QueryType
    name: Said | None = None
    day: date | None = None


class QuestionLine(Line):
    expected: QuestionExpected


_MODELS: dict[SetName, type[Line]] = {
    SetName.intent: IntentLine,
    SetName.intake: IntakeLine,
    SetName.payment: PaymentLine,
    SetName.question: QuestionLine,
}


def load(folder: Path, name: SetName) -> list[Line]:
    found: dict[str, Line] = {}
    for path in sorted(folder.glob("*.jsonl")):
        for number, raw in enumerate(path.read_text(encoding="utf-8").splitlines(), start=1):
            if not raw.strip() or raw.lstrip().startswith("#"):
                continue
            where = f"{path.name}:{number}"
            try:
                line = _MODELS[name].model_validate_json(raw)
            except ValidationError as e:
                raise SystemExit(f"{where}: {e}") from e
            if line.id in found:
                raise SystemExit(f"{where}: id {line.id!r} is used twice")
            found[line.id] = line
    if not found:
        raise SystemExit(f"No lines for the {name} set in {folder}")
    return list(found.values())
