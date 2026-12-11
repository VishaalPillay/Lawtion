"""The contract for the one mic: the models the web and the engine build against."""

import json
import re
from datetime import date
from typing import Any

import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError

from lawtion.domain.schemas import (
    FieldStatus,
    HearingDraft,
    Intent,
    NewCaseDraft,
    PaymentDraft,
    UnderstandChoice,
    UnderstandResult,
)


def test_understand_works_without_a_session(client: TestClient) -> None:
    res = client.post("/api/understand", json={"transcript": "Murugan paid 2,000"})
    assert res.status_code == 200
    out = UnderstandResult.model_validate(res.json())
    assert out.intent is Intent.payment
    # Read by the rules, with no key: the amount said, and the name for the lawyer to check.
    assert out.payment is not None
    assert out.payment.amount_paise.value == 200_000
    assert out.payment.client_name.status is FieldStatus.inferred
    assert out.payment.method.status is FieldStatus.missing  # not said
    assert (out.new_case, out.hearing, out.answer) == (None, None, None)


@pytest.mark.parametrize("language", ["en", "hi", "ta", "ta_en", "hi_en"])
def test_understand_takes_the_five_input_languages(client: TestClient, language: str) -> None:
    body = {"transcript": "adjourned", "input_language": language}
    assert client.post("/api/understand", json=body).status_code == 200


@pytest.mark.parametrize(
    "body",
    [
        {"transcript": ""},
        {"transcript": "x", "input_language": "en-IN"},
        {"transcript": "x", "context": {"case_id": "not-a-uuid"}},
    ],
)
def test_understand_rejects_bad_requests(client: TestClient, body: dict[str, Any]) -> None:
    assert client.post("/api/understand", json=body).status_code == 422


def test_unclear_choices_keep_their_draft_types_over_the_wire() -> None:
    result = UnderstandResult(
        intent=Intent.unclear,
        confidence=0.4,
        choices=[
            UnderstandChoice(
                intent=Intent.payment, label="Payment", draft=PaymentDraft(transcript="t")
            ),
            UnderstandChoice(
                intent=Intent.hearing_update,
                label="Hearing update",
                draft=HearingDraft(transcript="t", hearing_date=date(2026, 12, 10)),
            ),
        ],
    )
    back = UnderstandResult.model_validate_json(result.model_dump_json())
    assert [type(c.draft) for c in back.choices] == [PaymentDraft, HearingDraft]


@pytest.mark.parametrize("intent", [Intent.hearing_update, Intent.question, Intent.unclear])
def test_a_choice_cannot_carry_another_intents_draft(intent: Intent) -> None:
    with pytest.raises(ValidationError):
        UnderstandChoice(intent=intent, label="x", draft=PaymentDraft(transcript="t"))


def test_a_new_draft_starts_with_everything_missing() -> None:
    dumped = NewCaseDraft(transcript="t").model_dump(mode="json")
    statuses = set(re.findall(r'"status": "(\w+)"', json.dumps(dumped)))
    assert statuses == {"missing"}


def test_openapi_has_the_socket_events_and_no_dangling_refs(client: TestClient) -> None:
    schema = client.get("/api/openapi.json").json()
    components = schema["components"]["schemas"]
    assert {"PreviewEvent", "UnderstoodEvent", "PatchEvent", "UnderstandResult"} <= set(components)
    assert "/api/understand" in schema["paths"]
    refs = set(re.findall(r'"#/components/schemas/([^"]+)"', json.dumps(schema)))
    assert refs <= set(components), refs - set(components)
