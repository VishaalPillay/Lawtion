from fastapi.testclient import TestClient


def test_extract_returns_honest_draft(client: TestClient) -> None:
    res = client.post(
        "/api/drafts/extract",
        json={
            "transcript": "Ramesh versus Suresh, adjourned to 14th January.",
            "today": "2026-11-28",
        },
    )
    assert res.status_code == 200
    draft = res.json()
    assert draft["hearing_date"] == "2026-11-28"
    # Every field carries a status; nothing is silently invented.
    for name in ("outcome", "next_date", "next_purpose"):
        assert draft[name]["status"] in {"ok", "inferred", "ambiguous", "missing"}
        if draft[name]["status"] != "missing":
            assert draft[name]["evidence"], f"{name} has a value without transcript evidence"


def test_extract_rejects_empty_transcript(client: TestClient) -> None:
    assert client.post("/api/drafts/extract", json={"transcript": ""}).status_code == 422
