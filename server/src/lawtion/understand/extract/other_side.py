"""The new-case card's details about the dispute and the other side, by rules (D59, D60):
what the client alleges, named the way a diary names it, whose phone number is whose, and the
other side's advocate.

Allegations: each entry is the usual name for what was said ("attacked" → Assault,
"threatened" → Criminal intimidation, "wants his money back" → Recovery of money), with the
words said as evidence and status `inferred`: a label is a reading, so the lawyer checks it.
Only what was said is named; nothing is added. When the allegations point to both a criminal
and a civil case the case type is marked for checking (`mixed_types`).

Phones: each number said goes to the person named just before it (the client by default, the
other side after "opposite party", "their", "respondent", "husband"..., their advocate after
"advocate", "lawyer", "vakil"). Two numbers for one person are ambiguous, never picked.
"""

import re
from dataclasses import dataclass

from lawtion.domain.schemas import CaseType, Extracted, FieldStatus
from lawtion.understand.normalise import AnalysisView, find_phones

ALLEGATION_NOTE = "Named from your words: check it."
MIXED_NOTE = "What was said points to both a criminal and a civil case: check the case type."

# (label, criminal?, words in the Latin view). Criminal None: either kind of case.
_LABELS: list[tuple[str, bool | None, str]] = [
    ("Assault", True, r"assault\w*|(?<!heart )attack(?:ed|ing|s)?"
     r"|beat(?:en|ing)?\s+(?:him|her|them|up)|stab\w*|maar\s*piit\w*|maarapiit\w*|maaraa"
     r"|adi(?:ch|tt)\w*"),
    ("Criminal intimidation", True, r"threat\w*|intimidat\w*|dhamk\w*|mirat+\w*"),
    ("Verbal abuse", True, r"(?:verbal(?:ly)?\s+)?abus(?:e|ed|es|ing)|gaali\w*|th?itt?in\w*"),
    ("Harassment", True, r"harass\w*|pareshaan\w*|th?ontharav\w*|tondarav\w*"),
    ("Theft", True, r"theft|stole\w*|chorii?|th?irutt?\w*"),
    ("Cheating", True, r"cheat\w*|fraud\w*|dhokh\w*|ema(?:a)?t+r?\w*"),
    ("Dowry harassment", True, r"dowry|dahej|varad?h?at+c?h?\w*"),
    ("Domestic violence", True, r"domestic\s+violence|gharelu+\s+hinsaa?"),
    ("Murder", True, r"murder\w*|kolai|hatyaa?"),
    ("Cheque bounce", None, r"che(?:que|ck)\s+bounce\w*|chek\s+baauns\w*|chek\s+pavuns\w*"),
    ("Recovery of money", False, r"money\s+back|recovery(?:\s+of\s+(?:the\s+)?money)?"
     r"|(?:not\s+(?:returning|returned|repaying|repaid|paying\s+back))"
     r"|(?:paise|paisaa?)\s+(?:v|w)aa?pas|(?:panam|kaasu)\s+th?irupp\w*"),
    ("Damages", False, r"damage[sd]?|harjaa?naa?|na(?:sh|s)ta\w*"),
    ("Encroachment", False, r"encroach\w*|kabz\w*|aakramipp\w*|aakiramipp\w*"),
    ("Breach of contract", False, r"breach(?:\s+of)?\s+(?:the\s+)?(?:contract|agreement)"),
]  # fmt: skip
_COMPILED = [(label, kind, re.compile(rf"\b(?:{words})\b")) for label, kind, words in _LABELS]


@dataclass(frozen=True)
class Allegations:
    field: Extracted[list[str]]
    mixed_types: bool  # criminal and civil both said
    kind: bool | None = None  # True: all criminal, False: all civil, None: neither or both


def case_type_from(alleged: Allegations) -> Extracted[CaseType]:
    """Every allegation of one kind, and nothing else said the type: that kind, to check."""
    if alleged.kind is None:
        return Extracted[CaseType]()
    return Extracted[CaseType](
        value=CaseType.criminal if alleged.kind else CaseType.civil,
        status=FieldStatus.inferred,
        evidence=alleged.field.evidence,
        note="From what the client alleges: check it.",
    )


def label_for(words: str) -> str | None:
    """The usual name for words said, if the table has one."""
    low = words.lower()
    return next((label for label, _, rx in _COMPILED if rx.search(low)), None)


def allegations(view: AnalysisView) -> Allegations:
    low = view.latin.lower()
    found: list[tuple[int, str, bool | None, str]] = []
    for label, kind, rx in _COMPILED:
        if m := rx.search(low):
            said = view.original_span(*m.span()).strip(" .,;:!?।\"'()")
            found.append((m.start(), label, kind, said))
    if not found:
        return Allegations(Extracted[list[str]](), mixed_types=False)
    found.sort()
    kinds = {kind for _, _, kind, _ in found if kind is not None}
    field = Extracted[list[str]](
        value=[label for _, label, _, _ in found],
        status=FieldStatus.inferred,
        evidence=", ".join(dict.fromkeys(said for *_, said in found)),
        note=ALLEGATION_NOTE,
    )
    kind = next(iter(kinds)) if len(kinds) == 1 else None
    return Allegations(field, mixed_types=kinds == {True, False}, kind=kind)


# --- Whose number is whose --------------------------------------------------------------

_ADVOCATE = re.compile(r"\b(?:advocate|lawyer|counsel|vakh?ee?l|vakkeel|vakil)\b")
_OTHER = re.compile(
    r"\b(?:opposite|opposing|other\s+(?:side|party)|respondent|accused|their|husband|wife"
    r"|against|defendant|ethir\w*|vipaksh\w*|saamne)\b"
)
_CLIENT = re.compile(r"\b(?:client|my\s+party|mera\s+party|en\s+party)\b")
_LOOK_BACK = 60  # characters of the Latin view before a number


@dataclass(frozen=True)
class Phones:
    client: Extracted[str]
    other_side: Extracted[str]
    other_advocate: Extracted[str]


def _role(before: str) -> str:
    """The nearest person-word before a number decides. "their advocate" is the advocate."""
    cues = [(m.end(), "client") for m in _CLIENT.finditer(before)]
    cues += [(m.end(), "other") for m in _OTHER.finditer(before)]
    advocate = list(_ADVOCATE.finditer(before))
    cues += [(m.end(), "advocate") for m in advocate]
    if not cues:
        return "client"
    return max(cues)[1]


def phones(view: AnalysisView) -> Phones:
    found = [p for p in find_phones(view.latin, spoken=True) if p.number]
    by_role: dict[str, list[tuple[str, str]]] = {"client": [], "other": [], "advocate": []}
    for p in found:
        before = view.latin[max(0, p.start - _LOOK_BACK) : p.start].lower()
        # Only the words since the last number ("client 98..., opposite 97..." splits) and
        # in the same sentence: "husband Kannan mela case. Phone 98..." is the client's.
        before = re.split(r"\d{5,}|[.!?।](?:\s|$)", before)[-1]
        by_role[_role(before)].append((p.number or "", view.original_span(p.start, p.end)))

    def one(role: str, who: str) -> Extracted[str]:
        said = list(dict.fromkeys(by_role[role]))
        numbers = list(dict.fromkeys(n for n, _ in said))
        if not numbers:
            return Extracted[str]()
        evidence = ", ".join(e for _, e in said)
        if len(numbers) > 1:
            return Extracted[str](
                status=FieldStatus.ambiguous,
                evidence=evidence,
                note=f"More than one phone number was said for {who}: pick one.",
            )
        status = FieldStatus.ok if role == "client" else FieldStatus.inferred
        note = None if role == "client" else f"Read as {who}'s number: check it."
        return Extracted[str](value=numbers[0], status=status, evidence=evidence, note=note)

    return Phones(
        client=one("client", "the client"),
        other_side=one("other", "the other side"),
        other_advocate=one("advocate", "their advocate"),
    )


# --- Their advocate -----------------------------------------------------------------------

# Case matters in a name, whatever the words around it: "(?-i:...)".
_NAME = r"(?-i:((?:(?:Mr|Ms|Mrs|Adv|Advocate)\.?\s+)?[A-Z][a-z]+(?:\s+[A-Z][a-z]*\.?){0,2}))"
# Typed with no capitals ("opposing party advocate name is karur"): only after an explicit
# "is / name is / named / called", one or two words, never a word from `_NOT_A_NAME`.
_LOWER_NAME = r"([a-z]+(?:\s+[a-z]+)?)"
# The other side, however it is said: "their", "opposite party's", "the opposing side",
# "the other party", "respondent's", "saamne waale ka", "vipakshi", "ethir tharappu".
_SIDE = (
    r"(?:the\s+)?(?:(?:opposite|opposing|opposition|other)(?:\s+(?:party|side))?|their"
    r"|respondents?|defendants?|saamne(?:\s+waa?le)?(?:\s+k[aie])?|vipaksh\w*(?:\s+k[aie])?"
    r"|ethir\w*(?:\s+(?:tharapp\w*|kakshi\w*))?)(?:'s)?"
)
_LAWYER = r"(?:advocate|lawyer|counsel|vakil|vakeel|vakkeel)(?:'s)?"
_CUE = r"(?:\s+(?:is|name\s+is|named|called|naam|per)|,|:)"
_FOR_SIDE = (
    r"(?:the\s+)?(?:(?:opposite|opposing|other)\s+(?:party|side)|respondents?|defendants?"
    r"|accused)"
)
_ADVOCATE_NAME = [
    re.compile(rf"\b{_SIDE}\s+{_LAWYER}{_CUE}?\s+{_NAME}", re.IGNORECASE),
    re.compile(rf"\b{_LAWYER}\s+(?:for|of)\s+{_FOR_SIDE}{_CUE}?\s+{_NAME}", re.IGNORECASE),
    # "Opposing counsel is X" is covered above; these take a name typed in lower case.
    re.compile(rf"\b{_SIDE}\s+{_LAWYER}{_CUE}\s+{_LOWER_NAME}\b", re.IGNORECASE),
    re.compile(rf"\b{_LAWYER}\s+(?:for|of)\s+{_FOR_SIDE}{_CUE}\s+{_LOWER_NAME}\b", re.IGNORECASE),
]
_NOT_A_NAME = {
    "is", "the", "a", "an", "not", "also", "and", "he", "she", "they", "said", "phone",
    "number", "mobile", "will", "was", "has", "coming", "appearing", "absent", "from", "of",
    "in", "at", "sir", "madam", "name", "unknown", "hai", "tha", "thi", "per", "naam", "very",
    "new", "same", "senior", "junior", "my", "our", "your", "present", "sick", "busy", "late",
    "today", "tomorrow", "yesterday", "there", "here", "away", "out", "on", "leave", "known",
}  # fmt: skip
_TYPED = 2  # patterns from this index take a lower-case name: stricter about what's a name


def their_advocate(view: AnalysisView) -> Extracted[str]:
    for n, rx in enumerate(_ADVOCATE_NAME):
        for m in rx.finditer(view.original):
            words = m.group(1).split()
            # A name stops at the first word that can't be one ("Karur will appear" → Karur).
            for i, w in enumerate(words):
                if w.lower().strip(".") in _NOT_A_NAME and i > 0:
                    words = words[:i]
                    break
            name = " ".join(words).strip(" .,")
            if not name or name.lower().strip(".") in _NOT_A_NAME:
                continue
            if name.split()[0].lower().strip(".") in _NOT_A_NAME:
                continue
            # Typed in lower case: "their advocate is changed" is no name.
            if n >= _TYPED and re.search(r"(?:ed|ing|ly)$", name.split()[0].lower()):
                continue
            if name.islower():
                name = name.title()
            return Extracted[str](
                value=name,
                status=FieldStatus.inferred,
                evidence=m.group(0),
                note="Read as the other side's advocate: check it.",
            )
    return Extracted[str]()
