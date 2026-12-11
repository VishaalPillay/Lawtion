"""Find which of the lawyer's cases a spoken update is about.

1. Pull a case reference out of the transcript: a case number ("O.S. No. 412 of 2025") and
   party names ("Ramesh versus Suresh", "bail petition of Vignesh", "ராமு எதிர் சீனு").
2. Score every case: an exact normalised case number wins outright; otherwise party names
   are fuzzy-matched (STT spells Indian names many ways: Saravanan / Sharavanan).
3. One clear winner -> matched. Close scores -> ambiguous with candidates. Nothing -> none.
"""

import re
from collections.abc import Sequence
from dataclasses import dataclass
from uuid import UUID

from rapidfuzz import fuzz

from lawtion.domain.schemas import CaseCandidate, CaseMatch, CaseMatchStatus

MATCH_AT = 0.85  # top score needed to attach the case without asking
MARGIN = 0.10  # ... and it must beat the runner-up by this much
CANDIDATE_AT = 0.55  # below this a case isn't worth showing in the picker
MAX_CANDIDATES = 5


@dataclass(frozen=True)
class CaseRecord:
    """What matching needs to know about one case. Built by the API layer from the DB row."""

    id: UUID
    title: str
    petitioner: str
    respondent: str
    case_number: str | None = None


@dataclass(frozen=True)
class CaseReference:
    petitioner: str | None = None
    respondent: str | None = None
    case_number: str | None = None
    case_number_norm: str | None = None
    evidence: str | None = None


# "O.S. No. 412 of 2025", "C.C. 112/2025", "Crl.M.P. 3301 of 2026", "HMOP 156 of 2025"
_CASE_NO = re.compile(
    # Type tokens are ALL CAPS ("HMOP", "O.S.") or dotted ("Crl."), so "In" / "Case" aren't.
    r"(?<![\w])(?P<type>(?:(?:[A-Z]{1,6}\.?|[A-Z][a-z]{1,4}\.)\s?){1,4})\s*(?:No\.?\s*)?"
    r"(?P<num>\d{1,6})\s*(?:of|/)\s*(?P<year>(?:19|20)\d{2})(?!\d)"
)
_NAME = r"[A-Z][\w.&'-]*(?:\s+(?:[A-Z][\w.&'-]*|of|and|&))*"
_VERSUS = re.compile(
    rf"(?P<pet>{_NAME})\s+(?:versus|vs\.?|v\.|v/s|v)\s+(?:the\s+)?(?:M/s\.?\s+)?(?P<res>{_NAME})"
)
_TA_VERSUS = re.compile(r"(?P<pet>[஀-௿]+)\s+எதிர்\s+(?P<res>[஀-௿]+)")
_OF_PARTY = re.compile(
    rf"(?:petition|case|matter|appeal|application|suit|complaint)\s+of\s+(?P<pet>{_NAME})"
)
_STOP = re.compile(
    r"\b(?:case|matter|suit|petition|the|in|rental|dispute|bail|writ|divorce|partition)\b.*$",
    re.IGNORECASE,
)
_LEADING = re.compile(r"^(?:In|Case\s+of|The|So|Uh|Um|Today|And)\s+", re.IGNORECASE)


def normalise_case_number(raw: str | None) -> str | None:
    """'O.S. No. 412 of 2025' -> 'OS/412/2025'. Same shape the DB stores in case_number_norm."""
    if not raw:
        return None
    m = _CASE_NO.search(raw)
    if not m:
        return None
    kind = re.sub(r"[^A-Za-z]", "", m.group("type")).upper()
    kind = re.sub(r"NO$", "", kind)
    return f"{kind}/{int(m.group('num'))}/{m.group('year')}"


def _clean_name(name: str | None) -> str | None:
    if not name:
        return None
    name = _LEADING.sub("", name.strip())
    name = _STOP.sub("", name).strip(" ,.")
    return name or None


def find_case_reference(transcript: str) -> CaseReference:
    text = " ".join(transcript.split())
    num = _CASE_NO.search(text)
    m = _VERSUS.search(text) or _TA_VERSUS.search(text)
    pet = res = evidence = None
    if m:
        pet, res, evidence = _clean_name(m.group("pet")), _clean_name(m.group("res")), m.group(0)
    else:
        single = _OF_PARTY.search(text)
        if single:
            pet, evidence = _clean_name(single.group("pet")), single.group(0)
    return CaseReference(
        petitioner=pet,
        respondent=res,
        case_number=num.group(0) if num else None,
        case_number_norm=normalise_case_number(num.group(0)) if num else None,
        evidence=evidence or (num.group(0) if num else None),
    )


def _name_sim(said: str, actual: str) -> float:
    """0..1. 'Suresh' vs 'Suresh Babu' is a strong match: people say first names."""
    a = said.lower()
    b = re.sub(r"^m/s\.?\s+", "", actual.lower())
    first = b.split()[0] if b.split() else b
    return max(fuzz.ratio(a, b), fuzz.ratio(a, first), fuzz.token_set_ratio(a, b)) / 100


# Words that sit in party names but say little on their own ("Chennai Metro Housing"): a hit
# on one of these never attaches a case by itself.
GENERIC = {
    "chennai", "madras", "metro", "housing", "builders", "limited", "private", "bank",
    "state", "india", "union", "corporation", "municipal", "company", "board", "kumar",
}  # fmt: skip
_NAME_WORD = re.compile(r"[A-Za-z]{4,}")


def _names(party: str) -> list[str]:
    return [n.lower() for n in _NAME_WORD.findall(party)]


_SOUNDS = [
    (re.compile(r"ksh|ks|x"), "ts"),
    (re.compile(r"nys"), "nj"),
    (re.compile(r"([kgtdpbcsjz])h"), r"\1"),
    (re.compile(r"[cs]"), "s"),
    # Tamil writes "ksh" before m/n/v with a vowel in between: லட்சுமி "latsumi" is Lakshmi,
    # லட்சுமணன் "latsumanan" is Lakshmanan.
    (re.compile(r"tsu(?=[mnv])"), "ts"),
    (re.compile(r"[kg]"), "k"),
    (re.compile(r"[td]"), "t"),
    (re.compile(r"[pbf]"), "p"),
    (re.compile(r"[wv]"), "v"),
    (re.compile(r"[iy]+"), "i"),
    (re.compile(r"ee+"), "i"),
    (re.compile(r"oo+"), "u"),
    (re.compile(r"(.)\1+"), r"\1"),
]  # fmt: skip  (no final-vowel rule: Selvi and Selva, Kamal and Kamala are different people)


def sound_key(name: str) -> str:
    """A rough sound of a name, for names heard in Tamil or Hindi script: Tamil writes one
    letter for k/g, t/d, p/b and s/ch, and the Latin view doubles long vowels, so "கோபால்"
    reads "kopaal" and "பாரதி" "paarati". Gopal and kopaal share the key "kopal"."""
    key = name.lower()
    for pat, rep in _SOUNDS:
        key = pat.sub(rep, key)
    return key


_FINAL_VOWELS = re.compile(r"[aeiouy]+$")


def _spelling(name: str) -> str:
    """One spelling for the vowels: Selvee, Selvy and Selvi; Priyaa and Priya."""
    name = name.replace("ee", "i").replace("oo", "u")
    return re.sub(r"y$", "i", re.sub(r"([aeiou])\1+", r"\1", name))


def _other_person(a: str, b: str) -> bool:
    """Names that differ only in their final vowel are usually two people, not a
    mishearing: Selvi and Selva, Karthik and Karthika, Kamal and Kamala. A long vowel
    written double ("Priyaa") is the same name."""
    a, b = (_spelling(n) for n in (a, b))
    if a == b:
        return False
    return _FINAL_VOWELS.sub("", a) == _FINAL_VOWELS.sub("", b)


def _heard(name: str, words: set[str], *, by_sound: bool = False) -> bool:
    """A party name in what was said, allowing for how STT misspells Indian names:
    Saravanan as "Sarvanan", Karthik as "Karpik", "Ramesh Suresh" run into "Rameshiresh".
    `by_sound`: also by `sound_key`, for words read from Tamil or Hindi script."""
    if name in words:
        return True
    if by_sound and len(name) >= 4:
        key = sound_key(name)
        if any(len(w) >= 4 and sound_key(w) == key for w in words):
            return True
    spelt = _spelling(name)
    for w in words:
        if len(w) >= 4 and _spelling(w) == spelt:  # Selvee, Gopaal
            return True
        if _other_person(name, w):
            continue
        # Near misses only for longer words with the same first letter: "sure" is not Suresh.
        close = abs(len(w) - len(name)) <= 3 and fuzz.ratio(name, w)
        if len(w) >= 5 and w[0] == name[0] and close >= 80:
            return True
        if len(w) >= 6 and close >= 83:  # a misheard first sound: Suresh as "Kuresh"
            return True
        if len(name) >= 5 and len(w) > len(name) and name in w:
            return True
    return False


def _score(
    ref: CaseReference, case: CaseRecord, text: str, shared: frozenset[str] = frozenset()
) -> float:
    if ref.case_number_norm and ref.case_number_norm == normalise_case_number(case.case_number):
        return 1.0
    if ref.petitioner and ref.respondent:
        straight = (
            _name_sim(ref.petitioner, case.petitioner) + _name_sim(ref.respondent, case.respondent)
        ) / 2
        crossed = (
            _name_sim(ref.petitioner, case.respondent) + _name_sim(ref.respondent, case.petitioner)
        ) / 2
        title = fuzz.token_set_ratio(f"{ref.petitioner} {ref.respondent}", case.title) / 100
        return max(straight, crossed * 0.95, title * 0.95)
    if ref.petitioner:  # "bail petition of Vignesh": one name, could be either party
        return 0.9 * max(
            _name_sim(ref.petitioner, case.petitioner), _name_sim(ref.petitioner, case.respondent)
        )
    # No explicit reference: does any distinctive party name appear in what was said?
    words = {w.lower() for w in _NAME_WORD.findall(text)}
    by_sound = not text.isascii()

    def said(party: str) -> list[str]:
        return [n for n in _names(party) if _heard(n, words, by_sound=by_sound)]

    pet_hits, res_hits = said(case.petitioner), said(case.respondent)
    # A name from each side ("the Lakshmi Karthik matter") picks the case out, like
    # "Lakshmi versus Karthik" would.
    if pet_hits and res_hits:
        return 0.9
    hits = pet_hits + res_hits
    # A name only this case has ("the Saravanan case") picks it out too. A name two cases
    # share (Ramesh has two) or a generic word only offers the case in the picker.
    if any(h not in shared and h not in GENERIC for h in hits):
        return 0.88
    return min(0.8, 0.4 + 0.2 * len(hits)) if hits else 0.0


def _shared_names(cases: Sequence[CaseRecord]) -> frozenset[str]:
    """Names that appear in more than one of the lawyer's cases."""
    seen: dict[str, int] = {}
    for c in cases:
        for n in set(_names(f"{c.petitioner} {c.respondent}")):
            seen[n] = seen.get(n, 0) + 1
    return frozenset(n for n, k in seen.items() if k > 1)


def names_hint(cases: Sequence[CaseRecord], limit: int = 600) -> str:
    """The lawyer's party names and case numbers, as a spelling hint for speech-to-text."""
    names: list[str] = []
    for c in cases:
        for p in (c.petitioner, c.respondent):
            if p and p not in names:
                names.append(p)
    numbers = [c.case_number for c in cases if c.case_number]
    hint = f"Parties: {', '.join(names)}. Case numbers: {', '.join(numbers)}."
    return hint[:limit].rsplit(",", 1)[0] + "." if len(hint) > limit else hint


def match_case(
    transcript: str, cases: Sequence[CaseRecord], preselected: UUID | None = None
) -> CaseMatch:
    if preselected is not None:
        return CaseMatch(status=CaseMatchStatus.matched, case_id=preselected)
    if not cases:
        return CaseMatch()

    ref = find_case_reference(transcript)
    text = " ".join(transcript.split())
    if not text.isascii():
        # Names said in Tamil or Hindi script are compared in the Latin view ("செல்வி" is
        # "selvi"), next to the original words.
        from lawtion.understand.normalise import analysis_view  # it reads extraction, not us

        text = f"{text} {analysis_view(text).latin}"
    shared = _shared_names(cases)
    scored = sorted(((_score(ref, c, text, shared), c) for c in cases), key=lambda x: -x[0])
    candidates = [
        CaseCandidate(case_id=c.id, case_number=c.case_number, title=c.title, score=round(s, 3))
        for s, c in scored[:MAX_CANDIDATES]
        if s >= CANDIDATE_AT
    ]
    if not candidates:
        return CaseMatch(status=CaseMatchStatus.none)
    top = candidates[0].score
    runner_up = candidates[1].score if len(candidates) > 1 else 0.0
    if top >= MATCH_AT and top - runner_up >= MARGIN:
        return CaseMatch(
            status=CaseMatchStatus.matched, case_id=candidates[0].case_id, candidates=candidates[:1]
        )
    return CaseMatch(status=CaseMatchStatus.ambiguous, candidates=candidates)
