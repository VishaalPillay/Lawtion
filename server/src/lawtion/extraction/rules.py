"""Rule-based extractor: outcome, next date, purpose, directions, tasks with owners.

Always on, zero keys, no network. Every value it returns carries `evidence`: a span copied
from the transcript (whitespace-normalised), so the grounding check and the lawyer can trace
it. When the rules aren't sure, the field is `inferred` or `ambiguous`, never silently guessed.
Word lists live in `lexicon.py`; the date grammar lives in `dates.py`.
"""

import re
from dataclasses import dataclass
from datetime import date

from lawtion.domain.schemas import (
    DraftTask,
    Extracted,
    ExtractionSource,
    FieldStatus,
    HearingDraft,
    Language,
    Outcome,
    TaskOwner,
)
from lawtion.extraction.dates import DateCandidate, find_dates, score_candidates
from lawtion.extraction.lexicon import (
    CODEMIX_TASKS,
    DIRECTION_PATTERNS,
    IMPERATIVE_VERBS,
    MODALS,
    NEGATIONS,
    NOT_A_PURPOSE,
    OUTCOME_PATTERNS,
    OWNER_SUBJECTS,
    PURPOSE_CANON,
    TASK_TAIL_NOISE,
)

_I = re.IGNORECASE


@dataclass(frozen=True)
class Span:
    start: int
    end: int
    text: str


# --- Sentences and clauses --------------------------------------------------------------

_ABBREV_END = re.compile(r"(?:(?<![\w])[A-Za-z]{1,4}\.)+$")


def split_sentences(text: str) -> list[Span]:
    """Split on . ! ? and newlines, but not after "O.S." / "No." / "v." style abbreviations."""
    spans: list[Span] = []
    start = 0

    def push(a: int, b: int) -> None:
        piece = text[a:b]
        if piece.strip():
            lead = len(piece) - len(piece.lstrip())
            spans.append(Span(a + lead, a + lead + len(piece.strip()), piece.strip()))

    for m in re.finditer(r"[.!?।]+(?=\s|$)|\n+", text):
        if m.group(0).startswith(".") and _ABBREV_END.search(text[start : m.end()]):
            nxt = text[m.end() :].lstrip()
            if not nxt or nxt[:1].isdigit() or nxt[:1].islower():
                continue
            last_word = text[start : m.end()].split()[-1]
            # "Anita Sharma vs. Bright Builders": STT writes "vs." mid-title, any case.
            if last_word.lower() in {"vs.", "v.", "versus."}:
                continue
            if len(last_word) <= 4 and last_word[:1].isupper() and last_word.count(".") >= 1:
                # "O.S." / "No." / "Crl.M.P." are abbreviations unless the sentence is long
                # enough that the full stop is clearly an ending ("... Lok Adalat.").
                if last_word.lower().rstrip(".") in {"no", "os", "cc", "ep", "v", "vs", "dr"}:
                    continue
                if last_word.count(".") >= 2:
                    continue
        push(start, m.end())
        start = m.end()
    push(start, len(text))
    return spans


_SUBJECT_WORDS = (
    r"i|we|client|my\s+client|the\s+client|our\s+client|opposite\s+party|other\s+side|"
    r"respondents?|petitioners?|defendants?|plaintiffs?|they|he|she"
)
_CLAUSE_SPLIT = re.compile(
    rf"\s*;\s*|,?\s+and\s+also\s+|"
    rf",?\s+and\s+(?=(?:{_SUBJECT_WORDS})\s+(?:\w+\s+)?{MODALS}(?![\w]))|"
    rf",\s+(?=(?:{_SUBJECT_WORDS})\s+{MODALS}(?![\w]))",
    _I,
)


def split_clauses(sentence: Span) -> list[Span]:
    out: list[Span] = []
    pos = 0
    for m in _CLAUSE_SPLIT.finditer(sentence.text):
        piece = sentence.text[pos : m.start()]
        if piece.strip():
            out.append(Span(sentence.start + pos, sentence.start + m.start(), piece.strip()))
        pos = m.end()
    tail = sentence.text[pos:]
    if tail.strip():
        out.append(Span(sentence.start + pos, sentence.end, tail.strip()))
    return out


# --- Outcome ----------------------------------------------------------------------------

_NEG = re.compile(NEGATIONS, _I)


def _hits(text: str, patterns: list[str]) -> list[re.Match[str]]:
    hits: list[re.Match[str]] = []
    for p in patterns:
        for m in re.finditer(rf"(?<![\w]){p}", text, _I):
            # A negation only counts in the same clause: "Witness did not turn up, matter
            # adjourned" is still adjourned.
            before = re.split(r"[,.;:]", text[max(0, m.start() - 20) : m.start()])[-1]
            if not _NEG.search(before):
                hits.append(m)
    return sorted(hits, key=lambda m: m.start())


def extract_outcome(text: str, has_future_posting: bool) -> tuple[Extracted[Outcome], list[str]]:
    found = {outcome: _hits(text, pats) for outcome, pats in OUTCOME_PATTERNS}
    for outcome, _ in OUTCOME_PATTERNS:  # priority order
        hits = found[outcome]
        if not hits:
            continue
        evidence = hits[0].group(0)
        if outcome is Outcome.disposed and found[Outcome.adjourned] and has_future_posting:
            # "IA disposed, main case posted to ..." - don't pick one silently.
            return Extracted(
                value=outcome,
                status=FieldStatus.ambiguous,
                evidence=evidence,
                note="Disposed, but a next date was also said (maybe only an IA was disposed).",
            ), ["Both 'disposed' and a next posting were said: check the outcome."]
        return Extracted(value=outcome, status=FieldStatus.ok, evidence=evidence), []
    return Extracted(), ["Outcome not recognised: pick one."]


# --- Next date --------------------------------------------------------------------------


def extract_next_date(
    text: str, today: date, outcome: Outcome | None
) -> tuple[Extracted[date], DateCandidate | None, list[str]]:
    cands = find_dates(text, today)
    score_candidates(text, today, cands)
    usable = sorted((c for c in cands if c.score > 0), key=lambda c: (-c.score, c.start))
    flags: list[str] = []

    # No posting words, but exactly one clean future date in the whole update: it is very
    # likely the next date. Offer it amber (inferred) so the lawyer confirms, never as sure.
    neutral = [c for c in cands if c.score == 0]
    if not usable and len(neutral) == 1 and outcome is not Outcome.disposed:
        only = neutral[0]
        flags.append(f"Next date {only.value:%d %b %Y} guessed (no 'adjourned to'): check it.")
        notes = [*only.notes, "Only future date in the update; no posting words around it."]
        if only.clash:
            flags.append(f"Check the next date: {only.clash}")
        return (
            Extracted(
                value=only.value,
                status=FieldStatus.ambiguous if only.clash else FieldStatus.inferred,
                evidence=only.text.strip().rstrip("."),
                note=" ".join(notes),
            ),
            only,
            flags,
        )

    if not usable:
        if outcome not in {Outcome.disposed, Outcome.order_reserved}:
            flags.append("Next date not found in the update: add it before saving.")
        return Extracted(), None, flags

    best = usable[0]
    rivals = [c for c in usable[1:] if c.score == best.score and c.value != best.value]
    notes = list(best.notes)
    status = FieldStatus.inferred if best.inferred else FieldStatus.ok

    if best.clash:
        status = FieldStatus.ambiguous
        flags.append(f"Check the next date: {best.clash}")
    if rivals:
        status = FieldStatus.ambiguous
        options = ", ".join(f"{c.value:%a %d %b %Y}" for c in [best, *rivals])
        notes.append(f"More than one possible next date: {options}.")
        flags.append(f"Two possible next dates ({options}): pick one.")
    if best.value.weekday() == 6:
        status = FieldStatus.ambiguous
        notes.append("This falls on a Sunday; courts are usually closed.")
        flags.append(f"Next date {best.value:%d %b %Y} is a Sunday: check it.")
    if (best.value - today).days > 366:
        notes.append("More than a year away.")
        flags.append("Next date is more than a year away: check it.")
    if status is FieldStatus.inferred and best.kind == "absolute" and not best.year_spoken:
        flags.append(f"Year not said for the next date: assumed {best.value.year}.")

    return (
        Extracted(
            value=best.value,
            status=status,
            evidence=best.text.strip().rstrip("."),
            note=" ".join(notes) or None,
        ),
        best,
        flags,
    )


# --- Purpose ----------------------------------------------------------------------------

_FOR = re.compile(r"(?<![\w])for\s+(?:the\s+)?(?P<p>[^.,;!?]+)", _I)
_PURPOSE_STOP = re.compile(
    r"\s+(?:and|because|as|since|so|but|on|by|before|after|till|until|within|next)\b.*$", _I
)
_NOT_PURPOSE = re.compile(rf"^(?:{'|'.join(NOT_A_PURPOSE)})$", _I)


def _canon_purpose(phrase: str) -> str:
    for pat, canon in PURPOSE_CANON:
        if re.fullmatch(pat, phrase, _I):
            return canon
    return phrase[:1].upper() + phrase[1:]


def _sentence_at(sentences: list[Span], pos: int) -> Span | None:
    return next((s for s in sentences if s.start <= pos <= s.end), None)


def extract_purpose(
    text: str, date_cand: DateCandidate | None, outcome: Extracted[Outcome]
) -> Extracted[str]:
    sentences = split_sentences(text)
    order: list[Span] = []
    if date_cand:
        s = _sentence_at(sentences, date_cand.start)
        if s:
            order.append(s)
    if outcome.evidence:
        s = _sentence_at(sentences, text.find(outcome.evidence))
        if s and s not in order:
            order.append(s)

    for sent in order:
        for m in _FOR.finditer(sent.text):
            abs_start = sent.start + m.start()
            if date_cand and date_cand.start <= abs_start < date_cand.end:
                continue  # the "for" of "adjourned for two weeks"
            if date_cand and abs_start < date_cand.start and sent.start + m.end() > date_cand.start:
                continue
            phrase = _PURPOSE_STOP.sub("", m.group("p")).strip()
            phrase = re.sub(r"^(?:(?:uh|um|the)\s+)+", "", phrase, flags=_I)
            if not phrase or _NOT_PURPOSE.match(phrase) or len(phrase.split()) > 7:
                continue
            if re.match(r"(?:want\s+of|some\s+reason|the\s+same)", phrase, _I):
                continue
            evidence = m.group(0).strip()
            evidence = evidence[: evidence.lower().find(phrase.lower()) + len(phrase)]
            return Extracted(value=_canon_purpose(phrase), status=FieldStatus.ok, evidence=evidence)

    # "Arguments part heard ... to be continued tomorrow" -> continuation of arguments
    cont = re.search(r"(?:to\s+be\s+)?continued|part[\s-]?heard", text, _I)
    if cont and outcome.value is Outcome.heard:
        what = re.search(r"\b(arguments?|evidence|cross[\s-]?examination|trial)\b", text, _I)
        side = re.search(
            r"\b(plaintiff|defendant|petitioner|respondent|prosecution|defence|defense)(?:'s)?"
            r"(?:\s+side)?\s+(?=evidence|arguments?)",
            text,
            _I,
        )
        if what and side:  # "plaintiff side evidence part heard" -> "Plaintiff evidence"
            label = f"{side.group(1).capitalize()} {what.group(1).lower()}"
        else:
            label = f"Continuation of {what.group(1).lower()}" if what else "Continuation"
        return Extracted(value=label, status=FieldStatus.inferred, evidence=cont.group(0))
    if outcome.value is Outcome.order_reserved and outcome.evidence:
        has_word = "order" in outcome.evidence.lower()
        return Extracted(
            value="Orders",
            status=FieldStatus.ok if has_word else FieldStatus.inferred,
            evidence=outcome.evidence,
        )
    return Extracted()


_FILE_TASK = re.compile(
    r"^(?:file|submit|produce)\s+(?:the\s+|their\s+|his\s+|her\s+|a\s+)?(?P<obj>.+)$", _I
)


def purpose_from_tasks(tasks: list[DraftTask]) -> Extracted[str]:
    """No "for ..." was said, but "opposite party has to file their reply" implies the
    next hearing is for that reply. Marked inferred so the card highlights it."""
    for t in tasks:
        if t.owner.value is TaskOwner.opposite_party and t.owner.status is FieldStatus.ok:
            m = _FILE_TASK.match(t.description)
            if m:
                obj = _canon_purpose(m.group("obj"))
                return Extracted(
                    value=f"{obj} by opposite party",
                    status=FieldStatus.inferred,
                    evidence=t.evidence,
                    note="Not said directly: taken from the opposite party's task.",
                )
    return Extracted()


# --- Directions -------------------------------------------------------------------------


def extract_directions(text: str) -> list[tuple[Extracted[str], str]]:
    """Court directions, plus the raw directed text (used to derive tasks)."""
    out: list[tuple[Extracted[str], str]] = []
    seen: set[str] = set()
    for pat in DIRECTION_PATTERNS:
        for m in re.finditer(pat, text, _I):
            raw = m.group("text").strip()
            value = re.sub(r"^the\s+", "", raw, flags=_I)
            value = value[:1].upper() + value[1:]
            if any(value.lower() in s or s in value.lower() for s in seen):
                continue
            seen.add(value.lower())
            out.append((Extracted(value=value, status=FieldStatus.ok, evidence=m.group(0)), raw))
    return out


# --- Tasks ------------------------------------------------------------------------------

_MODAL = re.compile(rf"(?<![\w]){MODALS}(?![\w])", _I)
_TAIL = re.compile(TASK_TAIL_NOISE, _I)
_IMPLIED_FROM_CLIENT = re.compile(
    r"\b(?:collect|get|take|obtain|ask\s+for)\s+(?P<obj>.+?)\s+from\s+(?:my\s+|the\s+|our\s+)?"
    r"client\b",
    _I,
)
_ASK_CLIENT_TO = re.compile(
    r"\b(?:ask|tell|remind)\s+(?:my\s+|the\s+|our\s+)?client\s+to\s+(?P<act>.+)$", _I
)
_NON_TASK_SUBJECT = re.compile(
    r"\b(?:judge|court|bench|orders?|it|matter|case|date|hearing|that|this)\b", _I
)


def _owners_in(subject: str) -> list[TaskOwner]:
    hits: list[tuple[int, TaskOwner]] = []
    rest = subject
    for owner, pat in OWNER_SUBJECTS:
        for m in re.finditer(pat, rest, _I):
            hits.append((m.start(), owner))
        rest = re.sub(pat, lambda m: " " * len(m.group(0)), rest, flags=_I)  # no double count
    if not hits:
        return []
    if re.search(r"\b(?:and|both|as\s+well\s+as)\b", subject, _I):
        ordered: list[TaskOwner] = []
        for _, o in sorted(hits):
            if o not in ordered:
                ordered.append(o)
        return ordered
    return [max(hits)[1]]  # the subject word nearest the modal


def _clean_action(action: str) -> str:
    action = re.sub(
        r"^(?:(?:also|please|definitely|surely|then|both)\s+)+", "", action.strip(), flags=_I
    )
    action = _TAIL.sub("", action.strip(" .,;!?")).strip(" .,;!?")
    return action[:1].upper() + action[1:]


def _task(
    owner: TaskOwner,
    desc: str,
    evidence: str,
    status: FieldStatus = FieldStatus.ok,
    note: str | None = None,
) -> DraftTask:
    return DraftTask(
        owner=Extracted(value=owner, status=status, evidence=evidence, note=note),
        description=desc,
        evidence=evidence,
    )


_OWNER_TO = re.compile(
    r"^(?:(?:also|and|then)\s+)?(?P<who>(?:the\s+|my\s+|our\s+)?\w+(?:\s+\w+){0,2}?)\s+to\s+"
    r"(?P<act>(?!be\b|the\b|\d)[a-z]\w+\b.*)$",
    _I,
)


def _clause_owners(c: str, prev: list[TaskOwner] | None) -> tuple[list[TaskOwner], str] | None:
    """(owners, action) for one clause, or None when it isn't a task."""
    m = _MODAL.search(c)
    if m:
        if _NEG.search(c[: m.end() + 12]):
            return None
        subject = c[: m.start()]
        subject_tail = " ".join(subject.split()[-6:])
        owners = _owners_in(subject_tail)
        if not owners and not subject.strip(" ,"):
            owners = [TaskOwner.lawyer]  # "Need to inform client." / "Will file memo."
        if not owners:
            return None
        if _NON_TASK_SUBJECT.search(subject_tail.split()[-1] if subject_tail else ""):
            return None
        return owners, c[m.end() :]
    if _NEG.search(c):
        return None
    if re.match(r"^(?:need|have)\s+to\s+", c, _I):
        return [TaskOwner.lawyer], re.sub(r"^\w+\s+to\s+", "", c, flags=_I)
    if re.match(rf"^(?:(?:also|then|and)\s+)?{IMPERATIVE_VERBS}\s+(?!on\b)", c, _I):
        return [TaskOwner.lawyer], c  # "Ask client to bring the deed." / "File memo."
    # Diary shorthand: "Client to bring the rent receipts", "Opposite party to file counter".
    short = _OWNER_TO.match(c)
    if short and (owners := _owners_in(short.group("who"))):
        return owners, short.group("act")
    if prev and re.match(r"^[a-z]", c):
        return prev, c  # "... and also file the memo of appearance"
    for owner, pat, template in CODEMIX_TASKS:
        cm = re.search(pat, c.rstrip(" .!?"), _I)
        if cm:
            if template and cm.groupdict().get("obj"):
                obj = cm.group("obj").strip(" ,")
                if obj.istitle():  # Whisper Title-Cases Tanglish: "Rent Receipts"
                    obj = obj.lower()
                return [owner], template.format(obj=obj)
            return [owner], c
    return None


def extract_tasks(text: str, directions_raw: list[str]) -> list[DraftTask]:
    tasks: list[DraftTask] = []
    for sentence in split_sentences(text):
        prev: list[TaskOwner] | None = None
        for clause in split_clauses(sentence):
            c = clause.text
            got = _clause_owners(c, prev)
            if not got:
                prev = None
                continue
            owners, action = got
            desc = _clean_action(action)
            if not desc:
                prev = None
                continue
            prev = owners
            for owner in owners:
                tasks.append(_task(owner, desc, c))

            # "I need to collect the receipts from my client" -> the client has to provide them
            if owners == [TaskOwner.lawyer]:
                imp = _IMPLIED_FROM_CLIENT.search(action)
                ask = _ASK_CLIENT_TO.search(action)
                if imp:
                    obj = re.sub(r"^(?:the|all\s+the)\s+", "", imp.group("obj"), flags=_I)
                    tasks.append(
                        _task(
                            TaskOwner.client,
                            f"Bring {obj}",
                            c,
                            FieldStatus.inferred,
                            "Implied: the lawyer needs this from the client.",
                        )
                    )
                elif ask:
                    tasks.append(
                        _task(
                            TaskOwner.client,
                            _clean_action(ask.group("act")),
                            c,
                            FieldStatus.inferred,
                            "Implied: the lawyer will ask the client to do this.",
                        )
                    )

    for raw in directions_raw:
        to = re.search(r"\s+to\s+", raw, _I)
        if not to:
            continue
        for owner in _owners_in(raw[: to.start()]):
            tasks.append(
                _task(owner, _clean_action(raw[to.end() :]), raw, note="From a court direction.")
            )

    unique: list[DraftTask] = []
    seen: set[tuple[str, str]] = set()
    for t in tasks:
        key = (str(t.owner.value), t.description.lower())
        if key not in seen:
            seen.add(key)
            unique.append(t)
    return unique


# --- Entry point ------------------------------------------------------------------------


def extract_rules(transcript: str, *, today: date, language: Language) -> HearingDraft:
    text = " ".join(transcript.split())  # collapse STT line breaks; evidence indexes this text

    pre = find_dates(text, today)
    score_candidates(text, today, pre)
    has_future_posting = any(c.score >= 4 for c in pre)

    outcome, flags = extract_outcome(text, has_future_posting)
    next_date, date_cand, date_flags = extract_next_date(text, today, outcome.value)
    flags += date_flags

    purpose = extract_purpose(text, date_cand, outcome)
    directions = extract_directions(text)
    tasks = extract_tasks(text, [raw for _, raw in directions])
    if purpose.status is FieldStatus.missing and outcome.value is Outcome.adjourned:
        purpose = purpose_from_tasks(tasks)

    return HearingDraft(
        transcript=transcript,
        input_language=language,
        hearing_date=today,
        outcome=outcome,
        next_date=next_date,
        next_purpose=purpose,
        directions=[d for d, _ in directions],
        tasks=tasks,
        extraction_source=ExtractionSource.rules,
        flags=flags,
    )
