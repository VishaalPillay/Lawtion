"""Payment, read by rules: the amount, how it was paid, the day and the client's name. Zero-key.

Every value is a span the lawyer said (shown in their own script); nothing is guessed:

- **amount**: one amount said is `ok`. Two different amounts ("25,000 before, 2,000 today")
  stay empty and `ambiguous`, both named in the note, for the lawyer to pick.
- **method**: a word that names it (UPI, GPay, PhonePe, cash, नकद, ரொக்கம், cheque, NEFT…)
  is `ok`. Two different ones are `ambiguous`. "Online" and "transfer" alone say too little.
- **occurred_on**: only "yesterday" / नेत्து / நேற்று (or "today") is read; otherwise it stays
  empty and the card shows today. Hindi "kal" (yesterday or tomorrow) is not read.
- **client_name**: the name next to a payment word ("from X", "X paid", "X ne", "X se",
  "X kitta irundhu", a name opening the sentence before the amount). Always `inferred`:
  the lawyer checks it, and case matching runs on its own.

With a key and consent the LLM's spans fill what the rules left empty and a disagreement
is flagged (`llm.apply_payment`).
"""

import re
from datetime import date, timedelta

from lawtion.domain.schemas import (
    Extracted,
    FieldStatus,
    InputLanguage,
    PaymentDraft,
    PaymentMethod,
)
from lawtion.understand.extract.names import (
    HONORIFIC,
    NOT_NAME,
    RELATIVE,
    TITLES,
    clean,
    name_from,
    run_back,
    strip_from,
)
from lawtion.understand.extract.names import is_name_word as _plain_name_word
from lawtion.understand.normalise import (
    Amount,
    AnalysisView,
    analysis_view,
    find_amounts,
    find_phones,
    latin_words,
)

# --- Method -------------------------------------------------------------------------------

_METHODS: dict[PaymentMethod, re.Pattern[str]] = {
    PaymentMethod.upi: re.compile(
        r"\b(?:upi|yuupiiaaii|yuupiai|g ?pay|google ?pay|guugal pe|kuukul pe|jipe|phone ?pe"
        r"|fonape|phonape|ponpe|paytm|petiiem|petiem|bhim)\b"
    ),
    PaymentMethod.cash: re.compile(
        r"\b(?:cash|kaish|kesh|keshaa?|kaash|rokkam\w*|nakad|nakd|nagad|nagdi|nakadi)\b"
    ),
    # Not English "check" (a verb far more often than a cheque).
    PaymentMethod.cheque: re.compile(r"\b(?:cheques?|chq|chek|sek|kaasolai\w*)\b"),
    PaymentMethod.bank: re.compile(r"\b(?:neft|imps|rtgs|bank|baink|bainka|pengk|vangki\w*)\b"),
}
# "Came into my account" says where the money landed, not how it was sent: bank transfer only
# when no other way was said ("GPay pannina 3000 akkavuntla vandhuduchu" is UPI).
_ACCOUNT = re.compile(r"\b(?:account|akkavunt\w*|akkaunt\w*)\b")


def _method(view: AnalysisView) -> Extracted[PaymentMethod]:
    text = view.latin.lower()
    said = {
        method: m for method, pattern in _METHODS.items() if (m := pattern.search(text)) is not None
    }
    if not said and (m := _ACCOUNT.search(text)):
        said[PaymentMethod.bank] = m
    if not said:
        return Extracted[PaymentMethod]()
    if len(said) > 1:
        words = ", ".join(view.original_span(m.start(), m.end()) for m in said.values())
        return Extracted[PaymentMethod](
            status=FieldStatus.ambiguous,
            evidence=words,
            note=f"More than one way of paying was said ({words}): pick one.",
        )
    method, m = next(iter(said.items()))
    return Extracted[PaymentMethod](
        value=method, status=FieldStatus.ok, evidence=view.original_span(*m.span())
    )


# --- Amount -------------------------------------------------------------------------------


def _rupees(paise: int) -> str:
    return f"₹{paise // 100:,}" if paise % 100 == 0 else f"₹{paise / 100:,.2f}"


def _money(view: AnalysisView) -> list[Amount]:
    """Amounts said, without the pieces of a phone number ("81770 23124")."""
    phones = find_phones(view.latin, spoken=True)
    return [
        a
        for a in find_amounts(view.latin, spoken=True)
        if a.cued or not any(p.start < a.end and a.start < p.end for p in phones)
    ]


def _amount(view: AnalysisView) -> Extracted[int]:
    found = _money(view)
    values = list(dict.fromkeys(a.paise for a in found))
    if not values:
        return Extracted[int]()
    if len(values) > 1:
        said = " and ".join(_rupees(v) for v in values)
        return Extracted[int](
            status=FieldStatus.ambiguous,
            evidence=", ".join(view.original_span(a.start, a.end) for a in found),
            note=f"More than one amount was said ({said}): pick the one paid.",
        )
    first = found[0]
    return Extracted[int](
        value=values[0], status=FieldStatus.ok, evidence=view.original_span(first.start, first.end)
    )


# --- Day ----------------------------------------------------------------------------------

_YESTERDAY = re.compile(
    r"\b(?:yesterday|nettu|nethu|netthu|nerru|netru|nerthu)\b(?!'s|\s+(?:ki|ka|ke)\b)"
)
_DAY_BEFORE = re.compile(r"\bday before yesterday\b")
_TODAY = re.compile(r"\b(?:today|aaj|aj|innaikku|inniki|innikku|inru|indru)\b")


def _day(view: AnalysisView, today: date) -> Extracted[date]:
    text = view.latin.lower()
    for pattern, back in ((_DAY_BEFORE, 2), (_YESTERDAY, 1)):
        if m := pattern.search(text):
            return Extracted[date](
                value=today - timedelta(days=back),
                status=FieldStatus.ok,
                evidence=view.original_span(*m.span()),
            )
    if m := _TODAY.search(text):
        return Extracted[date](
            value=today, status=FieldStatus.ok, evidence=view.original_span(*m.span())
        )
    return Extracted[date]()


# --- Client name --------------------------------------------------------------------------


def _is_name_word(word: str) -> bool:
    """A name word that isn't a way of paying ("by UPI", "Google Pay") or an account."""
    bare = clean(word)
    return (
        _plain_name_word(word)
        and not any(p.search(bare) for p in _METHODS.values())
        and not _ACCOUNT.search(bare)
    )


# The client is before these: "X paid", "X ne", "X se" (when it isn't "UPI se").
_NAME_BEFORE = re.compile(
    r"^(?:paid|pays|gave|has|sent|transferred|deposited|ne|se|kitta|kitte|kittai|taan|thaan)$"
)
# Words that open a line without meaning anything: skipped before a name that opens it.
_FILLERS = set(
    """
    ok okay so see haan ha haa ji yes aama aamaa ama sari mm mmm hmm hm aang aan ang um umm
    uh matlab basically actually toh to wo woh ye yeh dekho achha accha acha appuram ippo
    bhai arey arre
    """.split()  # noqa: SIM905
)
# A day opening the line is passed over too: "நேத்து மல்லிகா பத்தாயிரம் அனுப்பினாங்க".
_DAY_WORD = re.compile(
    r"yesterday|nettu|nethu|netthu|nerru|netru|nerthu|today|aaj|innaikku|inniki|innikku|inru|indru"
)
_NAME_AFTER = re.compile(r"^(?:from|by)$")
# Between a name and its "se"/"ne": "Gaurav ki taraf se", "Kamal ke bhai ne".
_LINKS = {"ke", "ki", "ka", "kii", "kaa", "taraf", "taraph", "or", "aur"}


def _client(view: AnalysisView) -> Extracted[str]:
    words = latin_words(view)
    if len(words) != len(view.tokens):  # never expected; don't guess on a misaligned view
        return Extracted[str]()
    amounts = _money(view)
    # Money and phone numbers are never a name: "Salma madam balance two thousand paid".
    numbers = [(a.start, a.end) for a in amounts] + [
        (p.start, p.end) for p in find_phones(view.latin, spoken=True)
    ]
    words = [
        "" if any(t.latin_start < end and start < t.latin_end for start, end in numbers) else w
        for t, w in zip(view.tokens, words, strict=True)
    ]
    # 1. "from X", "by X" (not "by UPI"); "from Mr. Ansari" -> Ansari.
    for i, word in enumerate(words[:-1]):
        if not _NAME_AFTER.match(clean(word)):
            continue
        while i + 2 < len(words) and clean(words[i + 1]) in TITLES:
            i += 1
        if _is_name_word(words[i + 1]):
            j = i + 1
            while (
                j + 1 < len(words)
                and j - i < 3
                and _is_name_word(words[j + 1])
                and not re.search(r"[.,!?;:।]$", words[j])
            ):
                j += 1
            return name_from(view, words, i + 1, j)
    for i, word in enumerate(words):
        bare = clean(word)
        # 2. "X paid", "X ne", "X se", "X kitta", and "X's wife paid", "X ke bhai ne".
        if i and _NAME_BEFORE.match(bare):
            end = i - 1
            while end > 0 and clean(words[end]) in RELATIVE | HONORIFIC | _LINKS:
                end -= 1
            if bare == "se" and not _is_name_word(words[end]):
                continue
            if _is_name_word(words[end]):
                return name_from(view, words, run_back(words, end, _is_name_word), end)
        # 3. A name with "from" attached: இசக்கிமுத்துகிட்ட, isakkimuttukitta.
        if strip_from(word) and _is_name_word(bare[: -strip_from(word)]):
            return name_from(view, words, i, i)
    # 4. A name opening the sentence before the amount: "Ramesh 3,000 GPay pannitaaru",
    #    "ஆயிஷா 2500 கொடுத்தாங்க". Only when the amount follows within two words.
    #    Fillers before it are skipped ("ஆமா அஸ்வின் ..."), and so is an opening sentence
    #    of payment words alone ("Fee received. Meena. 45,000."); at most two name words.
    start = 0
    while start < len(words) - 1 and (
        clean(words[start]) in _FILLERS or _DAY_WORD.fullmatch(clean(words[start]))
    ):
        start += 1
    opening = next((i for i, w in enumerate(words) if w.endswith(".")), None)
    if (
        opening is not None
        and opening < 3
        and all(clean(w) in NOT_NAME for w in words[start : opening + 1])
    ):
        start = opening + 1
    if amounts and _is_name_word(words[start]):
        end = start
        while end + 1 < len(words) and end < start + 1 and _is_name_word(words[end + 1]):
            end += 1
        first_amount = next(i for i, t in enumerate(view.tokens) if t.latin_end > amounts[0].start)
        between = [clean(w) for w in words[end + 1 : first_amount]]
        skippable = NOT_NAME | HONORIFIC | {""}
        if 0 <= first_amount - end <= 3 and all(w in skippable for w in between):
            return name_from(view, words, start, end)
    return Extracted[str]()


def draft(transcript: str, language: InputLanguage, today: date) -> PaymentDraft:
    view = analysis_view(transcript)
    return PaymentDraft(
        transcript=transcript,
        input_language=language,
        client_name=_client(view),
        amount_paise=_amount(view),
        method=_method(view),
        occurred_on=_day(view, today),
    )
