"""ElevenLabs details the shared contract test doesn't cover: the URL and how a session ends."""

import asyncio
import base64
import json
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from urllib.parse import parse_qs, urlsplit

import pytest

from lawtion.domain.schemas import InputLanguage
from lawtion.providers import elevenlabs
from lawtion.providers.base import ProviderError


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


def test_multilang_mode_is_sent_for_code_mix_only_when_switched_on() -> None:
    assert "multilang_mode" not in query(InputLanguage.ta_en)
    assert query(InputLanguage.ta_en, multilang=True)["multilang_mode"] == ["true"]
    assert query(InputLanguage.hi_en, multilang=True)["multilang_mode"] == ["true"]
    assert "multilang_mode" not in query(InputLanguage.ta, multilang=True)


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
    last = socket.sent[-1]
    assert (last["commit"], last["sample_rate"]) == (True, 16000)
    assert base64.b64decode(str(last["audio_base_64"])) == bytes(9600)  # 0.3 s of silence


class EndingSocket:
    """One committed line, then the server's ending: a throttled commit or a broken close."""

    def __init__(self, ending: str) -> None:
        self.ending = ending
        self.finished = asyncio.Event()

    async def send(self, message: str) -> None:
        if json.loads(message).get("commit"):
            self.finished.set()

    def __aiter__(self) -> AsyncIterator[str]:
        return self._play()

    async def _play(self) -> AsyncIterator[str]:
        yield json.dumps({"message_type": "committed_transcript", "text": "Posted to Friday."})
        await self.finished.wait()
        if self.ending in ("throttled", "silent"):
            kind = (
                "commit_throttled" if self.ending == "throttled" else "insufficient_audio_activity"
            )
            yield json.dumps({"message_type": kind, "error": "x"})
            await asyncio.Event().wait()
        raise ConnectionError("closed")


@pytest.mark.parametrize("ending", ["throttled", "silent", "closed"])
async def test_after_the_last_commit_a_throttle_or_close_just_ends(ending: str) -> None:
    socket = EndingSocket(ending)

    @asynccontextmanager
    async def connect(url: str, headers: dict[str, str]) -> AsyncIterator[EndingSocket]:
        yield socket

    provider = elevenlabs.ElevenLabsStreamingStt("k", connect=connect)
    texts: list[str] = []
    async with asyncio.timeout(2), provider.open(InputLanguage.en) as session:
        await session.send(b"\x00\x01")
        await session.finish()
        async for event in session.events():
            texts.append(event.text)
    assert texts == ["Posted to Friday."]


async def test_a_throttle_before_the_end_is_an_error() -> None:
    socket = EndingSocket("throttled")
    socket.finished.set()  # the server plays its ending without our commit

    @asynccontextmanager
    async def connect(url: str, headers: dict[str, str]) -> AsyncIterator[EndingSocket]:
        yield socket

    async def listen() -> None:
        provider = elevenlabs.ElevenLabsStreamingStt("k", connect=connect)
        async with asyncio.timeout(2), provider.open(InputLanguage.en) as session:
            async for _ in session.events():
                pass

    with pytest.raises(ProviderError):
        await listen()
