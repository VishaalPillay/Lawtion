"""Where a case is: its number, its court and its hall, as the lawyer says them. Shared by the
new-case card and the change card (D62), so both read "case number is 456 of 2026", "court
hall is 4" and "the court is Saidapet Magistrate Court" the same way. Zero-key.

Each reader returns the value as said (a hall as "Hall 4", as the diary keeps it) with the
words it came from, or None. Nothing is guessed: no digit, no case number.
"""

import re
from dataclasses import dataclass

from lawtion.matching.cases import find_case_reference

_I = re.IGNORECASE


@dataclass(frozen=True)
class Said:
    value: str
    start: int
    end: int


# What ends a value said after its cue: the end of the sentence, "for/in the X case", "and".
_STOP = re.compile(
    r"(?<=[^\s.])[.!?।](?:\s|$)|,\s+(?!\d)|\s+(?:and|for|in|on|to)\s+(?:the\s+|my\s+|this\s+)?"
    r"(?:[\w'\u2019]+\s+){0,4}(?:case|matter)\b|\s+(?:and|also|then)\s+",
    _I,
)
_TRAIL = " .,!?;:\"'\u201c\u201d"


def _upto_stop(text: str, start: int) -> tuple[str, int]:
    m = _STOP.search(text, start)
    end = m.start() if m else len(text)
    return text[start:end].strip(_TRAIL), end


# --- Case number ----------------------------------------------------------------------------

# "for the Murugan case" between a cue and its value: "case number for the Murugan case is…"
FOR_CASE = r"\s+(?:for|of|in)\s+(?:the\s+|my\s+)?(?:[\w'\u2019]+\s+){0,4}?(?:case|matter)"
_CASE_NO_CUE = re.compile(
    rf"\bcase\s+(?:number|no\.?|num(?:ber)?)(?:{FOR_CASE})?\s*(?:is|was|will\s+be|:|-|=)?\s*",
    _I,
)


def case_number(text: str) -> Said | None:
    """ "Case number is O.S. 456 of 2026", "case no 789/2026", or a number in a known form
    anywhere ("O.S. No. 412 of 2025")."""
    for m in _CASE_NO_CUE.finditer(text):
        value, end = _upto_stop(text, m.end())
        value = re.sub(r"^(?:is|was)\s+", "", value, flags=_I)
        if re.search(r"\d", value) and len(value) <= 60:
            return Said(value, m.end(), end)
    ref = find_case_reference(text)
    if ref.case_number:
        at = text.find(ref.case_number)
        return Said(ref.case_number, max(at, 0), max(at, 0) + len(ref.case_number))
    return None


# --- Hall ----------------------------------------------------------------------------------

_NUMBER_WORDS = {
    "one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7, "eight": 8,
    "nine": 9, "ten": 10, "eleven": 11, "twelve": 12, "thirteen": 13, "fourteen": 14,
    "fifteen": 15, "sixteen": 16, "seventeen": 17, "eighteen": 18, "nineteen": 19, "twenty": 20,
}  # fmt: skip
_HALL_VALUE = rf"(?P<v>\d{{1,3}}[a-z]?|[ivx]{{1,5}}|{'|'.join(_NUMBER_WORDS)})\b"
_HALL = re.compile(
    rf"\b(?:court\s+)?hall\s*(?:number|no\.?|num)?(?:{FOR_CASE})?"
    rf"\s*(?:is|was|will\s+be|:|-|=)?\s*{_HALL_VALUE}",
    _I,
)
_COURT_ROOM = re.compile(
    rf"\bcourt\s*(?:room\s*)?(?:number|no\.?)\s*(?:is|was|:|-|=)?\s*{_HALL_VALUE}", _I
)


def hall_value(said: str) -> str | None:
    """ "4", "four", "IV", "hall 4" -> "Hall 4", as the diary keeps it."""
    m = re.fullmatch(
        rf"(?:(?:court\s+)?hall\s*(?:number|no\.?)?\s*)?{_HALL_VALUE}", said.strip(), _I
    )
    if not m:
        return None
    v = m.group("v")
    n = _NUMBER_WORDS.get(v.lower())
    shown = str(n) if n else v.upper()
    return f"Hall {shown}"


def court_hall(text: str) -> Said | None:
    """ "Court hall is 4", "hall number twelve", "court no. 3"."""
    for rx in (_HALL, _COURT_ROOM):
        if m := rx.search(text):
            value = hall_value(m.group("v"))
            if value:
                return Said(value, m.start(), m.end())
    return None


# --- Court ---------------------------------------------------------------------------------

_KIND = (
    r"(?:(?:principal|additional|addl\.?|fast[- ]track|family|sessions?|district|munsif|sub"
    r"|labour|consumer|mahila|jmfc|jm|cjm|chief\s+judicial\s+magistrate|judicial\s+magistrate"
    r"|metropolitan\s+magistrate|magistrate|civil\s+judge|tehsil|small\s+causes|city\s+civil"
    r"|high|motor\s+accidents?\s+claims?|mact|rent\s+control|commercial|special)\s+)+court"
)
# A place or a number before the court ("Saidapet", "II Additional") and a place after it
# (", Chennai", " Egmore"): capitalised words only, so the sentence around is not taken.
_PLACE = r"(?-i:(?:[A-Z][a-z]+|[IVX]{1,4}|\d+(?:st|nd|rd|th)))"
_COURT = re.compile(
    rf"(?:{_PLACE}\s+){{0,2}}{_KIND}\b(?:,?\s+(?:at\s+)?{_PLACE}(?!\s+(?:case|hall)))?", _I
)
_COURT_IS = re.compile(rf"\bcourt(?:\s+name)?(?:{FOR_CASE})?\s+(?:is|was|will\s+be|:)\s+", _I)
_NOT_PLACE = {"the", "in", "at", "a", "my", "our", "his", "her", "its", "case", "filed", "this"}


def court_name(text: str) -> Said | None:
    """ "Saidapet Magistrate Court", "II Additional District Court, Chennai", or whatever is
    said after "the court is" ("the court is Egmore")."""
    if m := _COURT.search(text):
        words = m.group(0).split()
        while words and words[0].lower().strip(",") in _NOT_PLACE:
            words.pop(0)
        value = " ".join(words).strip(_TRAIL)
        if value:
            return Said(value, m.end() - len(m.group(0).lstrip()), m.end())
    if m := _COURT_IS.search(text):
        value, end = _upto_stop(text, m.end())
        value = re.sub(r"^(?:the|a)\s+", "", value, flags=_I)
        if value and not re.match(r"(?:hall|number|no\b|room)", value, _I) and len(value) <= 80:
            value = value.title() if value.islower() else value
            return Said(value, m.end(), end)
    return None
