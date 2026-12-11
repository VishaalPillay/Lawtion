"""Hesitation sounds and stumbles taken out of a transcript.

Speech engines write down every "um" (Saaras does in all its modes). This only removes: sounds
that carry nothing, and a small word said twice ("my my"). It never adds or changes a word, so
every name, date and amount stays what the engine wrote.
"""

import re

# "uh", "uhm", "um", "umm", "erm", "hmm". Not "uh-huh", and not "HM" as in "HM OP".
_HESITATION = re.compile(r"(?<![\w'-])(?:u+h+m*|u+m+|e+r+m+|hm{2,})(?![\w'-])[,…]?", re.IGNORECASE)
_STUTTER = re.compile(r"\b(I|my|the|and|to|of|is|he|she|we)\b(?:,?\s+\1\b)+", re.IGNORECASE)
_GAP = "\x00"


def tidy(text: str) -> str:
    out = _HESITATION.sub(_GAP, text)
    if out != text:
        # "and, um, my client": the comma after "and" was only there for the "um".
        out = re.sub(rf"\b(and|but|the|a|an|my|of|to),\s*(?={_GAP})", r"\1 ", out)
        # A sentence that opened with "Um," now opens with its next word.
        out = re.sub(rf"(^|[.!?]\s+)(?:{_GAP}\s*)+(\w)", lambda m: m[1] + m[2].upper(), out)
        out = " ".join(out.replace(_GAP, "").split())
        out = re.sub(r"\s+([,.!?;:])", r"\1", out)
        out = re.sub(r",(?:\s*,)+", ",", out)
        out = re.sub(r"([.!?])[.,]+", r"\1", out).lstrip(",.;: ")
    return _STUTTER.sub(r"\1", out)
