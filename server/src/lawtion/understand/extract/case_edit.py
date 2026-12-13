"""Changing one detail of a case already in the diary, read by rules (D62). Zero-key.

"Change the opposing party's name in Murugan versus Selvam from Selvam to Ravi", "correct the
client's phone in Kavitha's case to 98400 12345", "their advocate in the Joseph case is now
Raghavan": what to change (`field`), the new value as said, and the old value if said.

Nothing here is saved. The card shows the diary's value next to the new one, and only the
lawyer's tap sends `PATCH /api/cases/{id}`, which keeps the old value in the case's history.

Every value is a span the lawyer said. A field that can't be told is `missing`, a value that
can't be found is `missing`, and the card asks; nothing is guessed. "The other side" becomes
the petitioner or the respondent only from the matched case (`resolve_side`).
"""

import re
from dataclasses import dataclass

from lawtion.domain.schemas import (
    CaseEditDraft,
    CaseEditField,
    CaseSummary,
    Extracted,
    FeeKind,
    FieldStatus,
    InputLanguage,
    OurSide,
)
from lawtion.understand.answer import rupees
from lawtion.understand.extract import case_details as details
from lawtion.understand.normalise import AnalysisView, analysis_view, find_amounts, find_phones

_I = re.IGNORECASE

# "change", "correct", "update", "replace", "fix", "edit", "modify", "set", and the Hindi
# and Tamil verbs said with them ("badal do", "maathunga").
_VERB = (
    r"(?:change[sd]?|chang(?:ing)|correct(?:ed)?|update[sd]?|replace[sd]?|fix|edit|modify"
    r"|set|increase[sd]?|raise[sd]?|reduce[sd]?|revise[sd]?|badal\w*|badlo|maath\w*|maatt\w*)"
)
# A fee or the advance: "the fee amount", "appearance fee", "total fee", "the advance".
_MONEY = (
    r"(?:(?:appearance|hearing|total|fixed|whole|case|per[- ]appearance)\s+)?fees?(?:\s+amount)?"
    r"|advance(?:\s+amount)?"
)
_PHONE = r"(?:phone|mobile|contact|number|no\.?|phone\s+number|mobile\s+number)"
_LAWYER = r"(?:advocate|lawyer|counsel|vakil|vakeel|vakkeel)"
_OTHER = (
    r"(?:opposing|opposite|opposition|other)\s+(?:party|side)|their|the\s+other\s+side"
    r"|respondent|defendant|accused|petitioner|complainant|plaintiff|opponent"
)
# The thing changed, in the words that name it.
_THING = re.compile(
    rf"\b(?:case\s+(?:number|no\.?)|cnr|{_MONEY}|(?:court\s+)?hall|court(?:\s+name)?|{_LAWYER}"
    rf"(?:'s)?(?:\s+(?:name|{_PHONE}))?|name|{_PHONE})\b",
    _I,
)
# A change is asked: a change verb, a thing it changes, and the new value after "to"/"as"/
# "is now"/"should be". "Next date changed to 5th" names no thing here: that's a hearing.
_ASKS_TO_CHANGE = re.compile(
    rf"\b{_VERB}\b.{{0,80}}?{_THING.pattern}.{{0,120}}?\b(?:to|as|into|with)\b\s+\S"
    rf"|{_THING.pattern}.{{0,80}}?\b(?:is\s+now|should\s+be|has\s+changed\s+to|changed\s+to"
    rf"|is\s+changed\s+to)\b\s+\S",
    _I,
)
_HEARING_WORDS = re.compile(
    r"\b(?:adjourn\w*|next\s+date|posted|heard|argued|order\s+reserved|disposed|hearing\s+on)\b",
    _I,
)


# Where the case is, said or added on its own: "case number is 456 of 2026", "court hall is
# 4", "add the case number CC 789/2026", "the court is Saidapet Magistrate Court". On a case's
# own page this is how a missing detail gets added; the change card asks which case if the
# words don't name one.
_PLACES_A_DETAIL = re.compile(
    r"\b(?:case\s+(?:number|no\.?|num)|(?:court\s+)?hall(?:\s+(?:number|no\.?))?"
    r"|court\s*(?:room\s*)?(?:number|no\.?)|court(?:\s+name)?)"
    rf"(?:{details.FOR_CASE})?\s*(?:is|was|will\s+be|:|=)\s+\S"
    r"|\b(?:court\s+)?hall\s+(?:number|no\.?)\s+\S"
    r"|\b(?:add|set|put|enter|record|save|note)\b.{0,40}?\b(?:case\s+(?:number|no)|hall|court)\b",
    _I,
)
# Intake says these too ("new client…, case number 412"): that's the new-case card.
_INTAKE = re.compile(
    r"\bnew\s+(?:case|client|matter)\b|\bper\s+(?:court\s+)?(?:appearance|hearing)\b"
    r"|\badvance\b|\bfee\b|\bmy\s+client\s+is\b|\bpaid\b",
    _I,
)


# "Which court is the Murugan case in?" asks; it changes nothing.
_ASKED = re.compile(
    r"\?|^\W*(?:what|which|where|when|who|whose|is|are|does|do|did|tell\s+me|show\s+me)\b", _I
)


def _places_a_detail(text: str) -> bool:
    if not _PLACES_A_DETAIL.search(text) or _INTAKE.search(text) or _ASKED.search(text):
        return False
    return any(read(text) for read in (details.case_number, details.court_hall, details.court_name))


def asks_to_change(view: AnalysisView) -> bool:
    """A change to a case detail is asked for, and nothing of a hearing is said."""
    text = view.latin
    if _HEARING_WORDS.search(text):
        return False
    return bool(_ASKS_TO_CHANGE.search(text)) or _places_a_detail(text)


# --- What is changed ----------------------------------------------------------------------

_CLIENT = re.compile(r"\b(?:my\s+)?client(?:'s)?\b", _I)
_OTHER_RX = re.compile(rf"\b(?:{_OTHER})(?:'s)?\b", _I)
_SIDE_WORD = {
    "petitioner": CaseEditField.petitioner,
    "complainant": CaseEditField.petitioner,
    "plaintiff": CaseEditField.petitioner,
    "respondent": CaseEditField.respondent,
    "defendant": CaseEditField.respondent,
    "accused": CaseEditField.respondent,
}
OTHER_SIDE = "other side"  # a placeholder for `resolve_side`, never sent


@dataclass(frozen=True)
class _Read:
    field: CaseEditField | None
    other_side: bool  # "the opposing party's name": petitioner or respondent, from the case
    evidence: str
    note: str | None = None


def _what(head: str) -> _Read:
    """From the words before the new value: which detail, and whose."""
    low = head.lower()
    lawyer = re.search(rf"\b{_LAWYER}", low)
    phone = re.search(rf"\b{_PHONE}\b", low)
    if re.search(r"\bcase\s+(?:number|no\.?)|\bcnr\b", low):
        return _Read(CaseEditField.case_number, False, "case number")
    if re.search(r"\bhall\b", low):
        return _Read(CaseEditField.court_hall, False, "hall")
    if lawyer:
        if phone and phone.start() > lawyer.start():
            return _Read(CaseEditField.opposite_advocate_phone, False, "advocate's phone")
        return _Read(CaseEditField.opposite_advocate, False, "advocate")
    if re.search(r"\bcourt\b", low):
        return _Read(CaseEditField.court_name, False, "court")
    other = _OTHER_RX.search(head)
    client = _CLIENT.search(head)
    # The person nearest the thing changed decides: "the client's phone in the case against
    # Selvam" is the client's.
    whose_other = other is not None and (client is None or other.start() > client.start())
    if phone:
        if whose_other:
            return _Read(CaseEditField.opposite_party_phone, False, "the other side's phone")
        note = None if client else "Read as your client's phone: check it."
        return _Read(CaseEditField.client_phone, False, "phone", note)
    if re.search(r"\bname\b", low) or other or client:
        if whose_other and other is not None:
            word = other.group(0).lower().removesuffix("'s")
            if word in _SIDE_WORD:
                return _Read(_SIDE_WORD[word], False, word)
            return _Read(None, True, "the other side's name")
        if client:
            return _Read(CaseEditField.client_name, False, "client's name")
        return _Read(None, False, "name", "Whose name? Pick it.")
    return _Read(None, False, "")


# --- The values ---------------------------------------------------------------------------

_TO = re.compile(
    r"\b(?:to|as|into|with|is\s+now|should\s+be|has\s+changed\s+to|changed\s+to"
    r"|is\s+changed\s+to)\s+",
    _I,
)
_CASE_AFTER = re.compile(
    r"\s+(?:in|for|on|of)\s+(?:the\s+|my\s+)?(?:[\w'\u2019]+\s+){0,4}(?:case|matter)\b", _I
)
_FROM = re.compile(r"\bfrom\s+(.+?)\s*$", _I)
_FILLER_END = re.compile(
    r"\s*(?:please|sir|madam|only|now|instead|in\s+the\s+diary|in\s+(?:that|this|the)\s+case"
    r"|for\s+(?:that|this|the)\s+case)\s*$",
    _I,
)
_ARTICLE = re.compile(r"^(?:the\s+(?:name\s+)?|a\s+|mr\.?\s+|mrs\.?\s+|ms\.?\s+)?", _I)


def _tidy(value: str) -> str:
    value = value.strip(" .,!?;:\"'\u201c\u201d")
    for _ in range(3):
        value = _FILLER_END.sub("", value).strip(" .,!?;:\"'\u201c\u201d")
    return value


def _new_value(text: str, field: CaseEditField | None) -> tuple[str | None, int]:
    """The words after the last "to"/"as": up to the end of that sentence."""
    found = list(_TO.finditer(text))
    if not found:
        return None, -1
    m = found[-1]
    rest = re.split(r"(?<=[^\s.])[.!?।](?:\s|$)", text[m.end() :], maxsplit=1)[0]
    # "to Raghavan in the Murugan case": the case named after the value is not part of it.
    rest = _CASE_AFTER.split(rest, maxsplit=1)[0]
    value = _tidy(rest)
    if field not in _PHONE_FIELDS and field is not CaseEditField.case_number:
        value = _ARTICLE.sub("", value)
        value = value.title() if value.islower() else value
    return (value or None), m.start()


_PHONE_FIELDS = {
    CaseEditField.client_phone,
    CaseEditField.opposite_party_phone,
    CaseEditField.opposite_advocate_phone,
}


_DETAIL_FIELDS = {
    CaseEditField.case_number,
    CaseEditField.court_hall,
    CaseEditField.court_name,
}


def _with_detail(
    card: CaseEditDraft, view: AnalysisView, field: CaseEditField, said: str | None, at: int
) -> CaseEditDraft:
    """The case number, hall or court: read the same way as on the new-case card. A value
    after "to" wins ("change the hall to 5"); else the one said with its cue ("hall is 4")."""
    text = view.latin
    value: str | None = None
    if said is not None:
        if field is CaseEditField.court_hall:
            value = details.hall_value(said) or (
                h.value if (h := details.court_hall(said)) else None
            )
        elif field is CaseEditField.case_number:
            value = said if re.search(r"\d", said) else None
        else:
            value = said
    if value is None:
        reader = {
            CaseEditField.case_number: details.case_number,
            CaseEditField.court_hall: details.court_hall,
            CaseEditField.court_name: details.court_name,
        }[field]
        found = reader(text)
        value = found.value if found else None
    if value is None:
        card.new_value = Extracted[str](note="The new value wasn't heard: say or type it.")
        return card
    card.new_value = Extracted[str](value=value, status=FieldStatus.ok, evidence=value)
    if at >= 0 and (m := _FROM.search(text[:at])):
        old = _tidy(m.group(1))
        if old and len(old.split()) <= 6:
            card.said_old_value = Extracted[str](value=old, status=FieldStatus.ok, evidence=old)
    return card


_MONEY_RX = re.compile(rf"\b(?:{_MONEY})\b", _I)
_FEE_EACH = re.compile(
    r"\bper\s+(?:court\s+)?(?:appearance|hearing|sitting|date)|\beach\s+(?:appearance|hearing)"
    r"|\bappearance\s+fee|\bevery\s+(?:appearance|hearing)",
    _I,
)
_FEE_WHOLE = re.compile(r"\b(?:total|fixed|whole|lump\s*sum)\b", _I)
FEE_UNSURE = "fee"  # evidence of a fee whose kind comes from the case (`resolve_side`)
_MONEY_FIELDS = {CaseEditField.appearance_fee, CaseEditField.total_fee, CaseEditField.advance}


def _money_field(text: str) -> CaseEditField | None:
    if re.search(r"\badvance\b", text, _I):
        return CaseEditField.advance
    if _FEE_EACH.search(text):
        return CaseEditField.appearance_fee
    if _FEE_WHOLE.search(text):
        return CaseEditField.total_fee
    return None  # "the fee": the case's own kind decides


def _with_amount(card: CaseEditDraft, view: AnalysisView) -> CaseEditDraft:
    """A fee or the advance: the amount after "to" (else the only one said) is the new one;
    one after "from" is what the lawyer said it was."""
    text = view.latin
    field = _money_field(text)
    if field is not None:
        card.field = Extracted[CaseEditField](value=field, status=FieldStatus.ok, evidence="fee")
    else:
        card.field = Extracted[CaseEditField](
            status=FieldStatus.ambiguous, evidence=FEE_UNSURE, note="Which fee? Set from the case."
        )
    amounts = find_amounts(text, spoken=True)
    to = list(_TO.finditer(text))
    after = [a for a in amounts if to and a.start >= to[-1].end()]
    new = after[0] if after else (amounts[0] if len(amounts) == 1 else None)
    if new is None:
        card.new_value = Extracted[str](note="The new amount wasn't heard: say or type it.")
        return card
    said = view.original_span(new.start, new.end)
    card.new_amount_paise = Extracted[int](value=new.paise, status=FieldStatus.ok, evidence=said)
    card.new_value = Extracted[str](value=rupees(new.paise), status=FieldStatus.ok, evidence=said)
    if to and (m := _FROM.search(text[: to[-1].start()])):
        old = [a for a in amounts if a.start >= m.start() and a.end <= to[-1].start()]
        if old:
            shown = rupees(old[0].paise)
            card.said_old_value = Extracted[str](value=shown, status=FieldStatus.ok, evidence=shown)
    return card


def draft(transcript: str, language: InputLanguage) -> CaseEditDraft:
    view = analysis_view(transcript)
    text = view.latin
    card = CaseEditDraft(transcript=transcript, input_language=language)
    thing = _THING.search(text)
    if thing is None:
        return card
    if _MONEY_RX.match(text, thing.start()):
        return _with_amount(card, view)
    to = _TO.search(text, thing.end())
    read = _what(text[: to.start()] if to else text)
    if read.field is not None:
        card.field = Extracted[CaseEditField](
            value=read.field,
            status=FieldStatus.inferred if read.note else FieldStatus.ok,
            evidence=read.evidence,
            note=read.note,
        )
    elif read.other_side:
        card.field = Extracted[CaseEditField](
            status=FieldStatus.ambiguous,
            evidence=read.evidence,
            note="The other side: set from the case.",
        )
    else:
        card.field = Extracted[CaseEditField](
            status=FieldStatus.missing, note=read.note or "What should change? Pick it."
        )
    value, at = _new_value(text, read.field)
    if read.field is not None and read.field in _DETAIL_FIELDS:
        return _with_detail(card, view, read.field, value, at)
    if value is None:
        card.new_value = Extracted[str](note="The new value wasn't heard: say or type it.")
        return card
    if read.field in _PHONE_FIELDS:
        phones = [p for p in find_phones(text[at:], spoken=True) if p.number]
        if len(phones) == 1 and phones[0].number:
            card.new_value = Extracted[str](
                value=phones[0].number,
                status=FieldStatus.ok,
                evidence=view.original_span(at + phones[0].start, at + phones[0].end),
            )
        else:
            card.new_value = Extracted[str](
                status=FieldStatus.ambiguous if phones else FieldStatus.missing,
                evidence=value,
                note="Not a 10-digit mobile number: check it.",
            )
    else:
        card.new_value = Extracted[str](value=value, status=FieldStatus.ok, evidence=value)
    if m := _FROM.search(text[:at]):
        old = _ARTICLE.sub("", _tidy(m.group(1)))
        if old and len(old.split()) <= 4:
            card.said_old_value = Extracted[str](value=old, status=FieldStatus.ok, evidence=old)
    return card


def _same(said: str | None, party: str | None) -> bool:
    """ "Karthik" names "Karthik Narayanan": every word said is a word of the party's name."""
    if not said or not party:
        return False
    words = set(re.findall(r"\w+", party.lower()))
    return set(re.findall(r"\w+", said.lower())) <= words


def resolve_side(card: CaseEditDraft, case: CaseSummary | None) -> CaseEditDraft:
    """With the case found: "the other side" becomes its petitioner or respondent, and the
    diary's value now is put next to the new one."""
    out = card.model_copy(deep=True)
    if case is None:
        return out
    old = out.said_old_value.value
    if out.field.value is None and out.field.evidence == FEE_UNSURE:
        # "The fee": the kind of fee this case has.
        kind = case.fee.kind if case.fee else None
        picked = (
            CaseEditField.appearance_fee
            if kind is FeeKind.per_appearance
            else CaseEditField.total_fee
            if kind in (FeeKind.fixed, FeeKind.per_stage)
            else None
        )
        if picked is not None:
            note = "The fee this case has: check it."
            out.field = out.field.model_copy(
                update={"value": picked, "status": FieldStatus.inferred, "note": note}
            )
        else:
            out.field = out.field.model_copy(update={"note": "Which fee? Pick it."})
    elif out.field.value is None and out.field.status is FieldStatus.ambiguous:
        # The party the lawyer named as the old value, else the one that isn't our client.
        if _same(old, case.petitioner):
            side, status, note = CaseEditField.petitioner, FieldStatus.ok, None
        elif _same(old, case.respondent):
            side, status, note = CaseEditField.respondent, FieldStatus.ok, None
        elif case.our_side in (OurSide.respondent, OurSide.accused):
            side, status, note = CaseEditField.petitioner, FieldStatus.inferred, _SIDE_NOTE
        elif case.our_side is not None:
            side, status, note = CaseEditField.respondent, FieldStatus.inferred, _SIDE_NOTE
        else:
            side, status, note = None, FieldStatus.ambiguous, "Which party? Pick it."
        out.field = out.field.model_copy(update={"value": side, "status": status, "note": note})
    if out.field.value is not None:
        out.current_value = current(case, out.field.value)
    return out


def current(case: CaseSummary, field: CaseEditField) -> str | None:
    """The diary's value now, as the card shows it (money in rupees)."""
    if field is CaseEditField.appearance_fee:
        paise = case.fee.appearance_fee_paise if case.fee else None
    elif field is CaseEditField.total_fee:
        paise = case.fee.total_paise if case.fee else None
    elif field is CaseEditField.advance:
        paise = case.advance_paise
    else:
        return getattr(case, field.value, None)
    return rupees(paise) if paise else None


_SIDE_NOTE = "Read as the other side in this case: check it."
