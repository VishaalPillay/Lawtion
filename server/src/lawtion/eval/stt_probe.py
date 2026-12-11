"""Stream a recording through a live speech engine, exactly as the mic does, and show what
the lawyer would see: the words as they arrive, the final transcript, how long the last
words took after the end of speech, and the card the one mic would open.

    cd server && uv run lawtion-stt-probe clip.wav --engine elevenlabs --lang ta_en
    uv run lawtion-stt-probe a.m4a b.m4a --engine sarvam --lang ta --expect "..." --out runs.jsonl

Keys come from the environment as usual (`.env`). Anything that is not a 16 kHz mono 16-bit
WAV is converted with ffmpeg first. Recordings are read locally and never stored or sent
anywhere but the engine. **Never commit real voice recordings** (CLAUDE.md): keep them
outside the repo, and record only fictional cases.
"""

import argparse
import asyncio
import json
import re
import shutil
import subprocess
import sys
import tempfile
import time
import wave
from dataclasses import asdict, dataclass, field
from pathlib import Path

from lawtion.config import get_settings
from lawtion.domain.schemas import InputLanguage
from lawtion.providers.base import ProviderError, SttEvent, Transcript
from lawtion.providers.factory import stt_engine
from lawtion.speech.tidy import tidy
from lawtion.understand.extract.question import query_type
from lawtion.understand.normalise import analysis_view
from lawtion.understand.route import Intent, load_intent_model, route

RATE = 16000
FRAME = RATE * 2 // 10  # 100 ms of 16-bit mono, what the browser's AudioWorklet sends


@dataclass
class ProbeResult:
    file: str
    engine: str
    lang: str
    audio_s: float
    first_words_s: float | None = None  # from the first frame sent
    final_after_end_s: float | None = None  # from the last frame sent to the session's end
    transcript: str = ""
    latin: str = ""
    intent: str = ""
    sure: bool = False
    query_type: str | None = None
    word_error_rate: float | None = None
    error: str | None = None
    partials: list[tuple[float, str]] = field(default_factory=list)


def read_pcm(path: Path) -> bytes:
    """16 kHz mono 16-bit PCM from a WAV, or from anything ffmpeg can read."""
    try:
        with wave.open(str(path), "rb") as w:
            if (w.getframerate(), w.getnchannels(), w.getsampwidth()) == (RATE, 1, 2):
                return w.readframes(w.getnframes())
    except (wave.Error, EOFError):
        pass
    ffmpeg = shutil.which("ffmpeg")
    if ffmpeg is None:
        sys.exit(
            f"{path}: not a 16 kHz mono WAV and ffmpeg is not installed. Convert it with: "
            f"ffmpeg -i {path} -ar 16000 -ac 1 -sample_fmt s16 out.wav"
        )
    with tempfile.TemporaryDirectory() as tmp:
        out = Path(tmp) / "a.wav"
        cmd = [ffmpeg, "-loglevel", "error", "-i", str(path), "-ar", str(RATE), "-ac", "1"]
        subprocess.run([*cmd, "-sample_fmt", "s16", str(out)], check=True)  # noqa: S603
        with wave.open(str(out), "rb") as w:
            return w.readframes(w.getnframes())


def words(text: str) -> list[str]:
    return re.sub(r"[^\w\s]", " ", analysis_view(text).latin.lower()).split()


def word_error_rate(expected: str, heard: str) -> float:
    """Word edit distance over the expected length, both on the Latin view, so the same
    words in another script still count as right."""
    a, b = words(expected), words(heard)
    row = list(range(len(b) + 1))
    for i, x in enumerate(a, 1):
        prev, row[0] = row[0], i
        for j, y in enumerate(b, 1):
            prev, row[j] = row[j], min(row[j] + 1, row[j - 1] + 1, prev + (x != y))
    return row[-1] / max(len(a), 1)


async def stream(
    pcm: bytes, engine_name: str, lang: InputLanguage, keyterms: list[str], realtime: bool
) -> ProbeResult:
    result = ProbeResult(file="", engine=engine_name, lang=lang.value, audio_s=len(pcm) / 2 / RATE)
    engine, why = stt_engine(get_settings(), engine_name)
    if engine is None:
        result.error = why
        return result
    transcript = Transcript()
    start = time.monotonic()
    ended: list[float] = []
    try:
        async with engine.open(lang, keyterms=keyterms) as session:

            async def send() -> None:
                for i in range(0, len(pcm), FRAME):
                    await session.send(pcm[i : i + FRAME])
                    if realtime:
                        await asyncio.sleep(0.1)
                ended.append(time.monotonic())
                await session.finish()

            sender = asyncio.create_task(send())
            event: SttEvent
            async for event in session.events():
                now = time.monotonic() - start
                if result.first_words_s is None and event.text.strip():
                    result.first_words_s = round(now, 2)
                result.partials.append((round(now, 2), transcript.add(event)))
            await sender
    except ProviderError as e:
        result.error = f"{type(e).__name__}: {e}"
    if ended:
        result.final_after_end_s = round(time.monotonic() - ended[0], 2)
    result.transcript = tidy(transcript.text)  # as the relay sends it
    return result


def understand(result: ProbeResult) -> None:
    view = analysis_view(result.transcript)
    result.latin = view.latin
    routed = route(view, model=load_intent_model())
    result.intent, result.sure = routed.intent.value, routed.sure
    if routed.intent is Intent.question:
        result.query_type = query_type(view).value


def show(r: ProbeResult, verbose: bool) -> None:
    print(f"\n== {r.file}  [{r.engine}, {r.lang}, {r.audio_s:.1f} s of audio]")
    if verbose:
        for t, text in r.partials:
            print(f"   {t:6.2f}s  {text}")
    if r.error:
        print(f"   ERROR: {r.error}")
    print(f"   heard:   {r.transcript or '(nothing)'}")
    print(f"   latin:   {r.latin}")
    card = (
        r.intent + (f" ({r.query_type})" if r.query_type else "") + ("" if r.sure else ", not sure")
    )
    print(f"   card:    {card}")
    first = f"{r.first_words_s:.2f} s" if r.first_words_s is not None else "-"
    last = f"{r.final_after_end_s:.2f} s" if r.final_after_end_s is not None else "-"
    print(f"   timing:  first words {first}; last words {last} after the end of speech")
    if r.word_error_rate is not None:
        print(f"   errors:  {r.word_error_rate:.0%} of the expected words wrong (Latin view)")


def main() -> None:
    p = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    p.add_argument("files", nargs="+", type=Path)
    p.add_argument("--engine", default="elevenlabs", help="elevenlabs, sarvam or groq")
    p.add_argument("--lang", default="en", choices=[x.value for x in InputLanguage])
    p.add_argument("--keyterms", default="", help="comma-separated names and court words")
    p.add_argument("--expect", help="what was said, for the word error rate (one file)")
    p.add_argument("--fast", action="store_true", help="send audio as fast as possible")
    p.add_argument("--quiet", action="store_true", help="hide the words as they arrive")
    p.add_argument("--out", type=Path, help="append one JSON line per file")
    a = p.parse_args()
    terms = [t.strip() for t in a.keyterms.split(",") if t.strip()]
    for f in a.files:
        r = asyncio.run(stream(read_pcm(f), a.engine, InputLanguage(a.lang), terms, not a.fast))
        r.file = f.name
        understand(r)
        if a.expect and len(a.files) == 1:
            r.word_error_rate = round(word_error_rate(a.expect, r.transcript), 3)
        show(r, verbose=not a.quiet)
        if a.out:
            with a.out.open("a", encoding="utf-8") as out:
                out.write(
                    json.dumps({**asdict(r), "partials": len(r.partials)}, ensure_ascii=False)
                    + "\n"
                )


if __name__ == "__main__":
    main()
