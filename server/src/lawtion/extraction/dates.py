"""Date grammar for spoken hearing updates.

Why not `dateparser.search_dates`? On our eval set it read "of 2025" in a case number as a
date and resolved "Last hearing was on 2nd December" to December 2027. The confirm card
needs every candidate date with its exact span and surrounding words, so we find them with
our own patterns, resolve them against `today`, then score which one is the *next* date.

Resolution rules (docs/ARCHITECTURE.md "Dates are dangerous"):
- no year spoken -> the first such date after today, status `inferred`
- "next Monday"  -> the first Monday after today, status `inferred` (Indian usage varies)
- "by two weeks" -> today + 14 days, status `inferred` (the court picks the exact day)
- "tomorrow"     -> today + 1, status `ok`
- DD/MM order for numeric dates (6.1.2027 is 6 January)
"""

import calendar
import re
from dataclasses import dataclass, field
from datetime import date, timedelta

from lawtion.extraction.lexicon import (
    DAY_WORDS,
    MONTHS,
    NEGATIONS,
    NEXT_DATE_CUES,
    NUMBER_WORDS,
    ORDINALS,
    PAST_CUES,
    WEEKDAYS,
)


@dataclass
class DateCandidate:
    value: date
    start: int
    end: int
    text: str
    year_spoken: bool
    kind: str  # absolute | day_only | next_month | weekday | duration | tomorrow
    notes: list[str] = field(default_factory=list)
    score: int = 0
    clash: str | None = None  # two dates offered, a correction, or a weekday that doesn't fit
    alternatives: tuple[date, ...] = ()  # the other date the words can mean, when clashing

    def names(self, value: date) -> bool:
        """Is `value` a date these words say (the reading, or an alternative offered)?"""
        return value == self.value or value in self.alternatives

    @property
    def inferred(self) -> bool:
        return (
            self.kind in {"day_only", "next_month", "duration", "numeric_dm"}
            or (self.kind == "weekday" and _NEXT_WORD.search(self.text) is not None)
            or (self.kind == "absolute" and not self.year_spoken)
        )


_NEXT_WORD = re.compile(r"next|atutta|adutha|அடுத்த|agale|agle|अगले", re.IGNORECASE)


def _alt(words: list[str]) -> str:
    return "|".join(re.escape(w) for w in sorted(words, key=len, reverse=True))


_MONTH = rf"(?P<month>{_alt(list(MONTHS))})\.?"
_MONTH_ANY = rf"(?:{_alt(list(MONTHS))})"
_ORD = _alt(list(ORDINALS))
# Day suffixes: English st/nd/rd/th; Tamil -aam ("14ஆம்", "14aam") and "to" (-kku: "ஜனவரி
# 8க்கு"). Not "am": "10am" is a time. Hindi and Tamil day words ("चौदह", "பதினைந்தாம்")
# count only inside a pattern that also has a month or a date word.
_DAY_WORD = _alt(list(DAY_WORDS))
_DAY = (
    rf"(?:(?P<dnum>\d{{1,2}})(?!\d)(?:\s*(?:st|nd|rd|th)|aam|ஆம்|ம்)?(?:க்கு|kku|ku)?"
    rf"|(?P<dword>{_ORD})|(?P<dnw>{_DAY_WORD})(?:க்கு|kku|ku)?)"
)
_DATE_WORD = r"(?:taariikh|taareekh|tareekh|tarikh|tarik|तारीख़|तारीख|teti|tethi|thethi|தேதி)"
_YEAR = r"(?:,?\s*(?P<year>(?:19|20)\d{2})(?!\d))?"
_WD = _alt(list(WEEKDAYS))
_NUM = rf"(?:\d{{1,2}}|{_alt(list(NUMBER_WORDS))})"
_L = r"(?<![\w])"  # left word edge that also works next to Tamil/Devanagari
_RS = r"(?![\w\u0900-\u097F\u0B80-\u0BFF])"  # right edge: also not before a vowel sign
_R = r"(?![\w])"

_FLAGS = re.IGNORECASE
# What an ordinal counts when it isn't a day: "3rd week", "2nd accused".
_COUNTED = (
    r"(?:weeks?|accused|respondents?|petitioners?|defendants?|plaintiffs?|witness(?:es)?|time"
    r"|floor|items?|half|quarter|appeal|hall|court)(?![\w])"
)
# The word before "N ko" when N counts people or things: "accused 2 ko", "धारा 12 को".
_COUNTED_BEFORE = re.compile(
    r"(?<![\w])(?:accused|aaropii?|aropi|आरोपी|witness|gavaa?h|गवाह|pw|dw|cw|section|sec|dhaa?raa?"
    r"|धारा|item|number|no|nambar|nanbar|नंबर|petitioner|respondent|defendant|plaintiff|a"
    r"|exhibit|ex|hall|court|kort|कोर्ट|room|class|ward|plot|flat|house|row|rule|order|article"
    r"|para|point|page|serial|sr|baje|बजे|ghante|log|logon|लोगों)[\s.:#-]*$",
    re.IGNORECASE,
)
PATTERNS: list[tuple[str, re.Pattern[str]]] = [
    (
        "numeric_dmy",
        re.compile(
            r"(?<![\d])(?<![\d][./])(?P<d>\d{1,2})[./-](?P<m>\d{1,2})[./-](?P<y>\d{4}|\d{2})"
            r"(?![\d])(?![./]\d)"
        ),
    ),
    (
        # "adjourned to 4/1": day/month without a year. Only trusted right after a posting
        # cue (see score_candidates), so "5.5 lakhs" never becomes 5 May.
        "numeric_dm",
        re.compile(r"(?<![\d])(?<![\d][./])(?P<d>\d{1,2})[./](?P<m>\d{1,2})(?![\d])(?![./]\d)"),
    ),
    (
        "next_month",
        re.compile(rf"{_L}(?:the\s+)?{_DAY}\s+of\s+(?:the\s+)?next\s+month{_R}", _FLAGS),
    ),
    (
        "day_month",
        re.compile(
            rf"{_L}(?:the\s+)?{_DAY}\s*(?:day\s+|{_DATE_WORD}\s+)?(?:of\s+)?(?:the\s+month\s+of\s+)?"
            rf"{_MONTH}{_R}{_YEAR}",
            _FLAGS,
        ),
    ),
    ("month_day", re.compile(rf"{_L}{_MONTH}\s+(?:the\s+)?{_DAY}{_R}{_YEAR}", _FLAGS)),
    (
        # Tamil "the day after tomorrow". Hindi kal / parson are left alone on purpose: each
        # means a day before or after today, so they stay unread (flagged), never guessed.
        "tomorrow",
        re.compile(
            rf"{_L}(?P<dat>naalannikku|naalanniki|நாளன்னிக்கு|naalai\s+marunaal|நாளை\s+மறுநாள்){_R}",
            _FLAGS,
        ),
    ),
    (
        "tomorrow",
        re.compile(
            rf"{_L}(?:(?P<dat>day\s+after\s+)?tomorrow|naalaikku|naalaiku|nalaikku|naalai|nalai"
            rf"|நாளைக்கு|நாளை){_R}",
            _FLAGS,
        ),
    ),
    (
        # "Monday the 15th": the day said, checked against the weekday said with it.
        "weekday_day",
        re.compile(
            rf"{_L}(?P<wd>{_WD})[\s,]+the\s+(?P<dnum>\d{{1,2}})\s*(?:st|nd|rd|th)(?![\w])", _FLAGS
        ),
    ),
    (
        "weekday",
        re.compile(
            rf"{_L}(?:(?P<mod>next|this|coming|upcoming|following|on|atutta|adutha|அடுத்த|agale|agle"
            rf"|अगले)\s+)?(?P<nw>(?:next\s+week|atutta\s+vaaram|adutha\s+vaaram|அடுத்த\s+வாரம்"
            rf"|agale\s+haphte|agle\s+hafte|agle\s+hafta|अगले\s+हफ्ते|अगले\s+हफ़्ते)\s+)?"
            rf"(?P<wd>{_WD}){_R}(?P<nw2>\s+next\s+week)?"
            r"(?!\s+(?:week|after\s+next|fortnight)\b)",
            _FLAGS,
        ),
    ),
    (
        "duration",
        re.compile(
            rf"{_L}(?P<prep>by|after|in|within|for)\s+(?:(?:another|a\s+further|further)\s+)?"
            rf"(?:(?P<n>{_NUM})\s+(?P<unit>days?|weeks?|months?)|(?P<fort>a\s+fortnight))"
            rf"|{_L}(?P<nextweek>next\s+week|atutta\s+vaaram|adutha\s+vaaram|அடுத்த\s+வாரம்"
            rf"|agale\s+haphte|agle\s+hafte|agle\s+hafta|अगले\s+हफ्ते|अगले\s+हफ़्ते){_R}",
            _FLAGS,
        ),
    ),
    (
        # "14 तारीख", "14ஆம் தேதி", "14 tareekh", "चौदह तारीख", "பதினைந்தாம் தேதி": a day
        # with no month, said as a date.
        "day_only",
        re.compile(
            rf"(?<![\w])(?:(?P<dnum>\d{{1,2}})\s*(?:aam|m|ஆம்|ம்)?|(?P<dnw>{_DAY_WORD}))\s*"
            rf"{_DATE_WORD}(?:க்கு|kku|ku|ko|को)?{_RS}",
            _FLAGS,
        ),
    ),
    (
        # "det 25", "teti 12", "agli date 10 hai", "तारीख 19": a date word, then the day.
        # Not "date 10 days" or "date 11 baje".
        "day_only",
        re.compile(
            rf"(?<![\w])(?:{_DATE_WORD}|date|det|डेट|டேட்)\s*(?::|-)?\s*(?P<dnum>\d{{1,2}})"
            r"(?:\s*(?:st|nd|rd|th))?(?![\d\w./:])(?!\s+\d)"
            r"(?!\s*(?:days?|din|weeks?|hafte|haftaa?|months?|mahine|vaaram|maasam|baje|mani"
            r"|o'?clock|am|pm|minutes?|hours?|ghante|saal|years?|%|lakhs?|thousand|hazaa?r)(?![\w]))",
            _FLAGS,
        ),
    ),
    (
        # Hindi "23 को", "ab 31 ko": on the 23rd. Not "11 baje", nor "accused 2 ko" (see
        # `_COUNTED_BEFORE`).
        "day_ko",
        re.compile(rf"(?<![\w.,/])(?P<dnum>\d{{1,2}})\s*(?:ko|को){_RS}", _FLAGS),
    ),
    (
        # "to the 22nd", "on 5th", "next date 6th": a day with no month.
        # Must not be "the 2nd petitioner".
        "day_only",
        re.compile(
            r"(?<![\w])(?:to|on|till|for|next\s+date(?:\s+is)?)\s+(?:the\s+)?(?P<dnum>\d{1,2})\s*(?:st|nd|rd|th)(?![\w])"
            r"(?!\s+(?:petitioner|respondent|defendant|plaintiff|witness|accused|floor|hall|"
            r"court|time|item|row|appeal|application|week|weeks|half|quarter))"
            rf"(?!\s+(?:or|and|ya)\s+(?:the\s+)?\d{{1,2}}\s*(?:st|nd|rd|th)?\s+{_COUNTED})"
            rf"(?!\s*(?:of\s+)?{_MONTH_ANY}(?![\w]))",
            _FLAGS,
        ),
    ),
    (
        # A bare "adjourn 16th", "hearing 11 th", "judgment 31st" at the end of a clause, as
        # Tanglish and Hinglish updates say it. Only before the end, a comma or a joining
        # word, so "the 2nd petitioner" and "3rd week" stay unread.
        "day_only",
        re.compile(
            r"(?<![\w])(?<!the\s)(?P<dnum>\d{1,2})\s*(?:st|nd|rd|th)"
            r"(?=\s*(?:$|[,.;!?)]|(?:ku|kku|ikku|ukku|ko|ki|ke|tak|la|varai|then|so|ok|okay"
            r"|aa|nu|anu)(?![\w])|(?:or|ya)\s+(?:the\s+)?\d{1,2}\s*(?:st|nd|rd|th)?(?![\w])"
            rf"(?!\s+{_COUNTED})))",
            _FLAGS,
        ),
    ),
]

_CUE_BEFORE = re.compile(
    rf"(?:{'|'.join(NEXT_DATE_CUES)}|adjourn\w*)(?:\W+(?:the|to|on|is|was|of|for|till|until|"
    r"uh|um|so|date|day|be|it|matter|case|hearing|again|now)){0,4}[\W]*$",
    _FLAGS,
)
_CUE_AFTER = re.compile(r"^\s*(?:க்கு|அன்று|ku|kku|ko|tak|को)", _FLAGS)
_SENTENCE_CUE = re.compile(
    rf"(?:{'|'.join(NEXT_DATE_CUES)}|adjourn\w*|ஒத்திவைக்க|ஒத்தி|tare?e?kh)", _FLAGS
)
_PAST_BEFORE = re.compile(rf"(?:{'|'.join(PAST_CUES)})(?:\W+\w+){{0,3}}\W*$", _FLAGS)
_NEGATION = re.compile(NEGATIONS, _FLAGS)
_TASK_MODAL = re.compile(
    r"\b(?:i|we)\s+(?:have|need|must|will|should|'ll)\b|\b(?:has|have|need|needs)\s+to\b", _FLAGS
)


def _day(m: re.Match[str]) -> int | None:
    if m.groupdict().get("dnum"):
        return int(m.group("dnum"))
    if nw := m.groupdict().get("dnw"):
        return DAY_WORDS.get(nw.lower())
    word = m.groupdict().get("dword")
    return ORDINALS.get(word.lower().replace("  ", " ")) if word else None


def _safe(y: int, mo: int, d: int) -> date | None:
    try:
        return date(y, mo, d)
    except ValueError:
        return None


def _roll_forward(mo: int, d: int, today: date) -> date | None:
    """The first (month, day) strictly after today."""
    for y in (today.year, today.year + 1):
        cand = _safe(y, mo, d)
        if cand and cand > today:
            return cand
    return None


def _add_months(start: date, months: int) -> date:
    mo = start.month - 1 + months
    y, mo = start.year + mo // 12, mo % 12 + 1
    return date(y, mo, min(start.day, calendar.monthrange(y, mo)[1]))


def _resolve(kind: str, m: re.Match[str], today: date) -> DateCandidate | None:
    text = m.group(0)
    notes: list[str] = []
    said_wd: int | None = None
    year_spoken = False
    value: date | None = None

    if kind == "numeric_dmy":
        y = int(m.group("y"))
        y = y + 2000 if y < 100 else y
        value, year_spoken, kind = _safe(y, int(m.group("m")), int(m.group("d"))), True, "absolute"
    elif kind == "numeric_dm":
        value = _roll_forward(int(m.group("m")), int(m.group("d")), today)
        if value:
            notes.append(f"Read as day/month; year assumed {value.year}.")
    elif kind in {"day_month", "month_day"}:
        d = _day(m)
        mo = MONTHS[m.group("month").lower()]
        if d is None:
            return None
        if m.group("year"):
            value, year_spoken = _safe(int(m.group("year")), mo, d), True
        else:
            value = _roll_forward(mo, d, today)
            if value:
                notes.append(f"Year not said: assumed {value.year}.")
        kind = "absolute"
    elif kind == "next_month":
        d = _day(m)
        nm = _add_months(today.replace(day=1), 1)
        value = _safe(nm.year, nm.month, d) if d else None
        notes.append("Read as the next calendar month.")
    elif kind in {"day_only", "weekday_day"}:
        said_wd = WEEKDAYS[m.group("wd").lower()] if kind == "weekday_day" else None
        kind = "day_only"
        d = _day(m)
        if d is None or not 1 <= d <= 31:
            return None
        for months_ahead in (0, 1):
            base = _add_months(today.replace(day=1), months_ahead)
            cand = _safe(base.year, base.month, d)
            if cand and cand > today:
                value = cand
                break
        notes.append("Only the day was said: month and year assumed.")
    elif kind == "tomorrow":
        value = today + timedelta(days=2 if m.group("dat") else 1)
    elif kind == "weekday":
        wd = WEEKDAYS[m.group("wd").lower()]
        ahead = (wd - today.weekday()) % 7 or 7
        value = today + timedelta(days=ahead)
        if m.group("nw") or m.group("nw2"):
            monday_next_week = today + timedelta(days=7 - today.weekday())
            value = monday_next_week + timedelta(days=wd)
            notes.append("Read as that day in the coming week.")
        elif _NEXT_WORD.fullmatch(m.group("mod") or ""):
            notes.append(
                f"'{text.strip()}' read as {value:%A %d %B %Y}; check if the week after was meant."
            )
    elif kind == "duration":
        if (m.group("prep") or "").lower() == "within":
            return None  # "within four weeks" is a deadline inside a direction, not a posting
        if m.group("nextweek"):
            value = today + timedelta(days=7)
        elif m.group("fort"):
            value = today + timedelta(days=14)
        else:
            raw = m.group("n").lower()
            n = int(raw) if raw.isdigit() else NUMBER_WORDS[raw]
            unit = m.group("unit").lower()
            if unit.startswith("day"):
                value = today + timedelta(days=n)
            elif unit.startswith("week"):
                value = today + timedelta(weeks=n)
            else:
                value = _add_months(today, n)
        notes.append("Only a gap was said, not the exact day: the court may pick a nearby date.")

    if value is None:
        return None
    cand = DateCandidate(value, m.start(), m.end(), text, year_spoken, kind, notes)
    if said_wd is not None and value.weekday() != said_wd:
        said = date(2024, 1, 1) + timedelta(days=said_wd)  # 1 Jan 2024 was a Monday
        cand.clash = f"{value:%d %b %Y} is a {value:%A}, but {said:%A} was said."
        cand.notes.append(cand.clash)
    return cand


# Between a weekday and the date it names: "Tuesday, 12 January", "Tuesday ko 12 Jan",
# "Tuesday the 12th", "12 January, Tuesday".
_WITH_WEEKDAY = re.compile(r"^[\s,]*(?:(?:ko|को|ku|kku|the|on|அன்று)[\s,]+)?$", _FLAGS)
_NAMED_DAY = {"absolute", "day_only", "numeric_dm", "next_month"}
# "20th January, no wait, 22nd": the later one, flagged, so the lawyer checks the month.
_CORRECTED = re.compile(
    r"^[\s,.;-]*(?:no\s+wait|no\s+no|sorry|i\s+mean|correction|actually|nahi\s+nahi|matlab"
    r"|illa\s+illa|illai\s+illai)[\s,.;-]+(?:it'?s\s+|it\s+is\s+|the\s+|to\s+)?$",
    _FLAGS,
)
# "Monday or Tuesday": two dates offered. Not bare Tamil "illa": "naalaikku illa Jan 14" is
# "not tomorrow, Jan 14".
_EITHER = re.compile(
    r"^\s*,?\s*(?:or|ya|या|illana|illanna|allathu|அல்லது)\s+(?:on\s+|the\s+)?$", _FLAGS
)


def _one_date(found: list[DateCandidate], text: str) -> list[DateCandidate]:
    """A weekday said next to a date is the same day, not a second date: keep the date.
    If the weekday doesn't fall on it, keep the date with a clash note, never a guess."""
    out: list[DateCandidate] = []
    i = 0
    while i < len(found):
        a = found[i]
        b = found[i + 1] if i + 1 < len(found) else None
        pair = (
            b is not None
            and {a.kind, b.kind} & {"weekday"}
            and (
                (a.kind == "weekday" and b.kind in _NAMED_DAY)
                or (b.kind == "weekday" and a.kind in _NAMED_DAY)
            )
        )
        if b is not None and pair and _WITH_WEEKDAY.match(text[a.end : b.start]):
            day, said = (b, a) if a.kind == "weekday" else (a, b)
            merged = DateCandidate(
                day.value, a.start, b.end, text[a.start : b.end], day.year_spoken, day.kind,
                list(day.notes),
            )  # fmt: skip
            if day.value.weekday() != said.value.weekday():
                merged.alternatives = (said.value,)
                merged.clash = (
                    f"{day.value:%d %b %Y} is a {day.value:%A}, but {said.value:%A} was said."
                )
                merged.notes.append(merged.clash)
            out.append(merged)
            i += 2
            continue
        if b is not None and _CORRECTED.match(text[a.end : b.start]):
            fixed = DateCandidate(
                b.value, a.start, b.end, text[a.start : b.end], b.year_spoken, b.kind, list(b.notes)
            )  # fmt: skip
            fixed.alternatives = (a.value,)
            fixed.clash = (
                f"Corrected while speaking: {a.value:%a %d %b %Y}, then {b.value:%a %d %b %Y}."
            )
            fixed.notes.append(fixed.clash)
            out.append(fixed)
            i += 2
            continue
        if b is not None and _EITHER.match(text[a.end : b.start]):
            either = DateCandidate(
                a.value, a.start, b.end, text[a.start : b.end], a.year_spoken, a.kind, list(a.notes)
            )  # fmt: skip
            either.alternatives = (b.value,)
            either.clash = f"Two dates said: {a.value:%a %d %b %Y} or {b.value:%a %d %b %Y}."
            either.notes.append(either.clash)
            out.append(either)
            i += 2
            continue
        out.append(a)
        i += 1
    return out


def find_dates(text: str, today: date) -> list[DateCandidate]:
    """Every date-like span in the text, resolved against today. Non-overlapping."""
    taken: list[tuple[int, int]] = []
    found: list[DateCandidate] = []
    for kind, pat in PATTERNS:
        for m in pat.finditer(text):
            if any(m.start() < e and s < m.end() for s, e in taken):
                continue
            if kind == "day_ko" and _COUNTED_BEFORE.search(
                text[max(0, m.start() - 24) : m.start()]
            ):
                continue
            cand = _resolve("day_only" if kind == "day_ko" else kind, m, today)
            if cand is None:
                continue
            taken.append((m.start(), m.end()))
            found.append(cand)
    return _one_date(sorted(found, key=lambda c: c.start), text)


def _sentence_bounds(text: str, pos: int) -> tuple[int, int]:
    start = max(text.rfind(".", 0, pos), text.rfind("?", 0, pos), text.rfind("!", 0, pos))
    # Skip abbreviations like "O.S." / "No." when finding the sentence start.
    while start > 0 and re.search(r"(?:\b[A-Za-z]{1,3}\.)$", text[: start + 1]):
        start = max(text.rfind(".", 0, start), -1)
    ends = [i for i in (text.find(".", pos), text.find("?", pos), text.find("!", pos)) if i != -1]
    return start + 1, (min(ends) if ends else len(text))


def score_candidates(text: str, today: date, cands: list[DateCandidate]) -> None:
    """How likely each candidate is the next hearing date. Mutates `score`."""
    prev_end = 0
    for c in sorted(cands, key=lambda c: c.start):
        before = text[max(0, c.start - 60) : c.start]
        # A past cue counts for the date right after it, never across another date ("pona
        # date 5th, ippo 20th": only the 5th is past), and may sit inside the span ("date 5th").
        since_prev = text[max(prev_end, c.start - 60) : c.start]
        prev_end = c.end
        s_start, s_end = _sentence_bounds(text, c.start)
        sentence = text[s_start:s_end]
        score = 0
        if _CUE_BEFORE.search(before) or _CUE_BEFORE.search(c.text):
            score += 4
        if _CUE_AFTER.search(text[c.end : c.end + 8]):
            score += 3
        if _SENTENCE_CUE.search(sentence) and not _NEGATION.search(sentence):
            score += 2
        past = _PAST_BEFORE.search(since_prev) or _PAST_BEFORE.search(since_prev + c.text)
        if past or re.search(r"\blast\b|\bprevious", sentence, _FLAGS):
            score -= 6
        if _TASK_MODAL.search(text[s_start : c.start]) and score < 4:
            score -= 3  # "I need to check the cause list tomorrow" is a task deadline
        if c.kind == "numeric_dm" and score < 4:
            score -= 10  # a bare "5.5" is a number unless a posting cue sits right before it
        if c.value <= today:
            score -= 10
        c.score = score
