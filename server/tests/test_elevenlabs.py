"""ElevenLabs details the shared contract test doesn't cover: the URL and how a session ends."""

import asyncio
import json
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from urllib.parse import parse_qs, urlsplit

import pytest

from lawtion.domain.schemas import InputLanguage
from lawtion.providers import elevenlabs


def query(language: InputLanguage, **kw: object) -> dict[str, list[str]]:
    return parse_qs(urlsplit(elevenlabs.realtime_url(language, **kw)).query)  # type: ignore[arg-type]


def test_the_url_names_the_model_format_and_commit_strategy() -> None:
    q = query(InputLanguage.en)
    assert q["model_id"] == ["scribe_v3_live"]  # the vendor's default is the older v2
    assert q["audio_format"] == ["pcm_16000"]
    assert q["commit_strategy"] == ["vad"]
    assert "enable_logging" not in q  # turning it off is enterprise only


@pytest.mark.parametrize(
    ("language", "code", "others"),
    [
        (InputLanguage.en, "en", []),
        (InputLanguage.hi, "hi", []),
        (InputLanguage.ta, "ta", []),
        (InputLanguage.ta_en, "ta", ["en"]),
        (InputLanguage.hi_en, "hi", ["en"]),
    ],
)
def test_each_input_language_has_its_codes(
    language: InputLanguage, code: str, others: list[str]
) -> None:
    q = query(language)
    assert q["language_code"] == [code]
    assert q.get("secondary_languages", []) == others


def test_a_named_model_and_spaced_keyterms_go_in_the_url() -> None:
    q = query(InputLanguage.ta_en, model="scribe_v2_realtime", keyterms=["Selvi Murugan"])
    assert q["model_id"] == ["scribe_v2_realtime"]
    assert q["keyterms"] == ["Selvi Murugan"]


class QuietSocket:
    """Answers the audio with one committed line, then never says anything again."""

    def __init__(self) -> None:
        self.sent: list[dict[str, object]] = []

    async def send(self, message: str) -> None:
        self.sent.append(json.loads(message))

    def __aiter__(self) -> AsyncIterator[str]:
        return self._play()

    async def _play(self) -> AsyncIterator[str]:
        yield json.dumps({"message_type": "committed_transcript", "text": "Next date Monday."})
        await asyncio.Event().wait()


async def test_an_unanswered_commit_still_ends_the_session(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(elevenlabs, "TAIL_QUIET_S", 0.2)
    socket = QuietSocket()

    @asynccontextmanager
    async def connect(url: str, headers: dict[str, str]) -> AsyncIterator[QuietSocket]:
        assert headers == {"xi-api-key": "k"}
        yield socket

    provider = elevenlabs.ElevenLabsStreamingStt("k", connect=connect)
    texts: list[str] = []
    async with asyncio.timeout(2), provider.open(InputLanguage.en) as session:
        await session.send(b"\x00\x01")
        async for event in session.events():
            texts.append(event.text)
            await session.finish()  # the line came before the commit; no answer follows
    assert texts == ["Next date Monday."]
    assert socket.sent[-1] == {
        "message_type": "input_audio_chunk",
        "audio_base_64": "",
        "commit": True,
        "sample_rate": 16000,
    }
