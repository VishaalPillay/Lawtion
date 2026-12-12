"""Has the advance changed hands? Read from the words around it, never assumed.

**paid** only when a paying verb says so about the advance ("paid", "gave", "received",
"de diya", "kuduthaar"). A negation or a future turns the same verb into **not_paid** ("hasn't
been paid", "will pay", "baad mein dega", "innum kudukala"), as do "pending" and "baaki".
Anything else is **not_said**, flagged for the lawyer: "advance 5,000" names an amount and says
nothing about payment. So is a mix ("part paid", another amount handed over).

The words are those of the clause that names the advance, or the one straight after it when
that one is plainly about paying and nothing else ("…advance 5,000, not paid yet"). A verb
about another thing ("gave the documents"), a condition ("once it is received") or a request
("kuduthidunga") says nothing. The same reading is used for the words the LLM points at
(`at_words`). A wrong "paid" costs the lawyer money, so every doubt is `not_said`.
"""

import re
from collections.abc import Collection, Sequence

from lawtion.domain.schemas import AdvanceStatus, Extracted, FieldStatus
from lawtion.understand.extract.names import clean
from lawtion.understand.normalise import AnalysisView, latin_words

ADVANCE_WORDS = {"advance", "edavaans", "atvaans", "munpanam", "agrim", "advans", "adwance"}

NOT_SAID = "You didn't say if it was paid: check."
MIXED = "Heard both paid and not paid, or only a part: check."

_STOP = re.compile(r"[.,!?;:।]$")
# A new clause starts before these: what follows is about something else, or contrasts.
_BEFORE = {"and", "but", "lekin", "magar", "aur", "aanaa", "aana", "balance", "rest", "remaining"}
# What a paying verb can be about instead of the advance: "gave the documents".
_ELSE = {
    "fee", "fees", "phiis", "fiis", "piis", "balance", "rest", "remaining", "court", "documents",
    "document",
    "papers", "paper", "copy", "copies", "vakalat", "vakalatnama", "notice", "fir", "aadhaar",
    "aadhar", "proof", "photo", "photos", "details", "address", "file", "appearance", "stamp",
}  # fmt: skip
# The only words (besides the verbs) a following clause may hold to be about the advance.
_TALK = set(
    """
    i we he she they it that which this the a an and but so also just only already still yet today
    yesterday tomorrow tonight now later soon morning evening next week month monday tuesday
    wednesday thursday friday saturday sunday on in by at via to from for of with me us him her
    them his my our is was are were has have had been be being will would shall should can could
    not no never can't won't hasn't haven't hadn't isn't wasn't didn't doesn't don't it's i've
    we've i'll she's he's they've client cash upi gpay phonepe paytm cheque check bank online
    account full fully completely whole entire amount money rupees rupee rs itself same day over
    half part partly
    usne usane unhone unhonne inhone isne wo woh vo vah ye yeh abhi abhii tak aaj kal parson
    baad mein men mai maine hamne hai hain he tha thaa thi thii hua huaa hui huii hue ho gaya
    gayaa gayi gayii gaye ko se ne pe par bhi hi to toh pura puraa poora puuraa sab kar ke de le
    li mil rupaye paise paisa paisaa nakad nagad aadha aadhaa
    avar avanga avangka avaru avan aval inniki innaikku nethu nettu netru nalaiku naalaikku
    naalai apram appuram innum ippo ipo sari thaan taan than nu nnu sonnaanga sonnaangka
    sonnaaru sonnaar kaasu kaas panam ruba rooba rubai roobai ruupaay illa illai
    """.split()  # noqa: SIM905
)
# A condition or a guess ("shayad de diya hoga") is not a report of payment.
_CONDITION = re.compile(
    r"\b(?:if|once|after|when|unless|maybe|probably|perhaps|agar|jab|shaa?yad|hoga|hogi|honge"
    r"|pola|irukkum|iruppaa\w*)\b"
)
_PART = re.compile(r"\b(?:half|part|partly|partial\w*|aadhaa?|paadi|paati)\b")

# Not a report: "kuduthaa" (if they give), "vaanginaa" (if got), "kuduthidunga" (please give).
_MAYBE = re.compile(
    r"\b(?:(?:ku|ko)[dt]u?t+h?|th?an(?:dh?|th?)|vaa?ng?k?in|kattin|anuppin)aal?\b"
    r"|\b(?:ku|ko)[dt]u?t+h?(?:u|i)d(?:u|unga|ungo|ungka)?\b"
)
_PAID = re.compile(
    r"\b(?:paid|gave|given|received|collected|took|taken|transferred|handed|deposited|credited"
    r"|sent"
    # Hindi: "de diya", "mil gaya", "le liya", "jama kiya". A "diya" after "kar" or "bata" is a
    # helper verb ("tay kar diya" fixed it, it didn't pay it).
    r"|(?<!kar )(?<!bata )(?<!bol )(?<!likh )(?<!rakh )di(?:ya|yaa|ye)"
    r"|de di+|(?<!kar )(?<!ke )li(?:ya|yaa|a)|le li+|mil (?:gayaa?|gayi+|chukaa?)"
    r"|(?:advance|advans|edavaans|rupaye|paise|\d[\d,]*) (?:mil(?:a|aa)|aa gayaa?)"
    r"|bhej(?:a|aa| diyaa?)|jamaa?"
    # Tamil: kuduthaar / kotuttaangka, thandhaanga, vaangiten, kattinaar, anuppinaanga
    r"|(?:ku|ko)[dt]u?t+h?(?:aa|a|u|i)\w*"
    r"|th?an(?:dh?|th?)(?:aa|u[tcs])\w*"
    r"|vaa?ng?k?(?:in|itt?|iy|ikk?itt?)\w*"
    r"|katt(?:in|itt?|iy)\w*|anupp(?:in|itt?|iy)\w*"
    r"|van(?:dh?|t)(?:u(?:ch|ss|[dt]u[cs])|idu[cs])\w*)\b"
)
_NEGATION = re.compile(r"\b(?:not|no|never|nahii?n?|nahee|nhi|illai?|ille|ila)\b|n't\b")
# Said to be coming, not done.
_FUTURE = re.compile(
    r"(?:\b(?:will|shall|would|should|must|gonna|going to|yet to|to be|has to|have to|had to"
    r"|needs? to|supposed to|promised to|ready to|agreed to|wants? to)|'ll)\b"
    r"(?:\s+\w+){0,2}?\s+(?:be\s+)?(?:pay|paid|give|given|receive|received|collect|collected"
    r"|take|taken|transfer\w*|send|sent|bring|deposit\w*|hand|clear|settle)\b"
    r"|\b(?:to pay|will bring|promised|promises)\b"
    r"|\b(?:degaa?|degi+|denge|dengi|dung[ai]a?|denaa?|dene (?:v|w)aa?l\w+|bhejeg\w+|bhejenge"
    r"|mileg\w+|milenge|(?:jamaa?|transfer|pay) kar(?:eg\w+|enge|na))\b"
    r"|\bja{0,2}[ey]{1,2}g[aei]\w*"  # "diya jayega", "mil jaayega"
    # Tamil "-uduren / -iduvaanga": I will give, they will give
    r"|\b(?:(?:ku|ko)[dt]u?t+h?|th?an(?:dh?|th?)|vaa?ng?k?|katt|anupp)[ui]?d(?:uv|ur|r[ae])\w*"
    r"|\b(?:th?aruv|th?ar(?:ae?n|en|an|aan)|(?:ku|ko)[dt]u(?:pp|kk?a ?(?:num|po|poo)|t+h?uduv))"
    r"\w*"
)
# The verb itself says no: kudukkala, tharala, vaangala, varala.
_NOT_DONE = re.compile(
    r"\b(?:(?:ku|ko)[dt]uk?k?a|th?ara|vaa?ng?k?a|katta|anuppa|vara)(?:la|lai|lle)\b"
    r"|\b(?:ku|ko)[dt]u\w*(?:illai?|ille)\b"
    r"|\b(?:(?:ku|ko)[dt]uk\w*|th?ara\w*|vaa?ng?k?a\w*)\s+illai?\b"  # "kudukkave illa"
)
# Only ever a "no": "didn't give", "can't pay".
_BASE = re.compile(r"\b(?:pay|give|send|transfer|bring|receive|collect|deposit)\b")
_NOT_COME = re.compile(r"(?:\bnot|n't|\bnahii?n?)\b.*\b(?:come|came|aayaa?|mil(?:a|aa))\b")
# Owed, with no verb: counts only in the clause that names the advance.
_OWED = re.compile(
    r"(?<!balance )(?<!rest )(?<!fee )(?<!fees )"
    r"\b(?:pending|unpaid|outstanding|due|later|baa?ki+|bakaa?yaa?|udhaa?r|paakki|not yet)\b"
)


def _clauses(words: Sequence[str]) -> list[range]:
    out: list[range] = []
    start = 0
    for i, word in enumerate(words):
        if i > start and clean(word) in _BEFORE:
            out.append(range(start, i))
            start = i
        if _STOP.search(word):
            out.append(range(start, i + 1))
            start = i + 1
    if start < len(words):
        out.append(range(start, len(words)))
    return out


def _text(words: Sequence[str], clause: range) -> str:
    return " ".join(w.lower().strip('.,!?;:"()।') for w in words[clause.start : clause.stop])


def _something_else(text: str, verb: re.Match[str]) -> bool:
    """Is the paying verb about another thing: "gave the documents", "documents diye"?"""
    near = (text[verb.end() :].split()[:4], text[: verb.start()].split()[-2:][::-1])
    for side in near:
        for word in side:
            if word in ADVANCE_WORDS or word[:1].isdigit():
                break
            if word in _ELSE:
                return True
    return False


def _negated(text: str, verb: re.Match[str]) -> bool:
    before = " ".join(text[: verb.start()].split()[-4:])
    after = " ".join(text[verb.end() :].split()[:2])
    return bool(_NEGATION.search(before) or _NEGATION.search(after))


def _only_payment_talk(text: str) -> bool:
    for pattern in (_NOT_DONE, _FUTURE, _PAID, _BASE):
        text = pattern.sub(" ", text)
    return all(word in _TALK or word[:1].isdigit() for word in text.split())


def _read(words: Sequence[str], clause: range, *, names_it: bool) -> set[AdvanceStatus]:
    """What one clause says about paying: nothing, paid, not paid, or both. A clause that
    doesn't name the advance counts only when it talks of nothing but paying."""
    if words[clause.stop - 1].endswith("?"):
        return set()
    text = _text(words, clause)
    if _CONDITION.search(text) or (not names_it and not _only_payment_talk(text)):
        return set()
    text = _MAYBE.sub(" ", text)
    if _NOT_DONE.search(text) or _FUTURE.search(text):
        return {AdvanceStatus.not_paid}
    said: set[AdvanceStatus] = set()
    verb = next((m for m in _PAID.finditer(text) if not _something_else(text, m)), None)
    if verb:
        said.add(AdvanceStatus.not_paid if _negated(text, verb) else AdvanceStatus.paid)
    elif _NOT_COME.search(text) or any(_negated(text, m) for m in _BASE.finditer(text)):
        said.add(AdvanceStatus.not_paid)
    if names_it and _OWED.search(text):
        said.add(AdvanceStatus.not_paid)
    return said


def _evidence(view: AnalysisView, clauses: Sequence[range]) -> str:
    parts = [
        view.original[view.tokens[c.start].start : view.tokens[c.stop - 1].end].strip(" .,;:।")
        for c in clauses
    ]
    return ", ".join(dict.fromkeys(parts))


def status(
    view: AnalysisView,
    *,
    amount_words: Collection[int] = (),
    other_amount_words: Collection[int] = (),
) -> Extracted[AdvanceStatus]:
    """The card's `advance_status`. `amount_words` are the tokens of the advance's amount;
    `other_amount_words` those of amounts that belong to no fee, which a payment clause must
    not hand over instead. Missing when no advance was named or spoken about."""
    words = latin_words(view)
    clauses = _clauses(words)
    names = [any(clean(words[i]) in ADVANCE_WORDS or i in amount_words for i in c) for c in clauses]
    said: set[AdvanceStatus] = set()
    heard: list[range] = []
    mixed = False
    for n, clause in enumerate(clauses):
        if not names[n]:
            continue
        found, where = _read(words, clause, names_it=True), clause
        if not found and n + 1 < len(clauses) and not names[n + 1]:
            where = clauses[n + 1]
            found = _read(words, where, names_it=False)
        if not found:
            continue
        said |= found
        heard.append(where)
        mixed = mixed or bool(_PART.search(_text(words, where)))
        mixed = mixed or (
            AdvanceStatus.paid in found and any(i in other_amount_words for i in where)
        )
    if len(said) == 1 and not mixed:
        return Extracted[AdvanceStatus](
            value=said.pop(), status=FieldStatus.ok, evidence=_evidence(view, heard)
        )
    if not said and not amount_words:
        return Extracted[AdvanceStatus]()
    return Extracted[AdvanceStatus](
        value=AdvanceStatus.not_said,
        status=FieldStatus.ambiguous,
        evidence=_evidence(view, heard) if heard else None,
        note=MIXED if said else NOT_SAID,
    )


def at_words(view: AnalysisView, span: str) -> AdvanceStatus | None:
    """The same reading for words the LLM points at: the clause they are in, or None when it
    says neither (or both). `span` must be in the transcript."""
    words = latin_words(view)
    wanted = " ".join(span.casefold().split()).strip(" .,;:।")
    for clause in _clauses(words):
        raw = view.original[view.tokens[clause.start].start : view.tokens[clause.stop - 1].end]
        texts = (" ".join(raw.casefold().split()), _text(words, clause))
        if wanted and any(wanted in t or t.strip(" .,;:।") in wanted for t in texts):
            found = _read(words, clause, names_it=True)
            if len(found) == 1 and not _PART.search(texts[1]):
                return found.pop()
    return None
