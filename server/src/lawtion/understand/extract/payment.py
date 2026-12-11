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
from lawtion.understand.normalise import (
    Amount,
    AnalysisView,
    analysis_view,
    find_amounts,
    find_phones,
)

NAME_NOTE = "Name read from what you said: check it."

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
    PaymentMethod.bank: re.compile(
        r"\b(?:neft|imps|rtgs|bank|baink|bainka|pengk|vangki\w*|bank account|account)\b"
    ),
}


def _method(view: AnalysisView) -> Extracted[PaymentMethod]:
    text = view.latin.lower()
    said = {
        method: m for method, pattern in _METHODS.items() if (m := pattern.search(text)) is not None
    }
    if not said:
        return Extracted()
    if len(said) > 1:
        words = ", ".join(view.original_span(m.start(), m.end()) for m in said.values())
        return Extracted(
            status=FieldStatus.ambiguous,
            evidence=words,
            note=f"More than one way of paying was said ({words}): pick one.",
        )
    method, m = next(iter(said.items()))
    return Extracted(value=method, status=FieldStatus.ok, evidence=view.original_span(*m.span()))


# --- Amount -------------------------------------------------------------------------------


def _rupees(paise: int) -> str:
    return f"₹{paise // 100:,}" if paise % 100 == 0 else f"₹{paise / 100:,.2f}"


def _money(view: AnalysisView) -> list[Amount]:
    """Amounts said, without the pieces of a phone number ("81770 23124")."""
    phones = find_phones(view.latin)
    return [
        a
        for a in find_amounts(view.latin, spoken=True)
        if a.cued or not any(p.start < a.end and a.start < p.end for p in phones)
    ]


def _amount(view: AnalysisView) -> Extracted[int]:
    found = _money(view)
    values = list(dict.fromkeys(a.paise for a in found))
    if not values:
        return Extracted()
    if len(values) > 1:
        said = " and ".join(_rupees(v) for v in values)
        return Extracted(
            status=FieldStatus.ambiguous,
            evidence=", ".join(view.original_span(a.start, a.end) for a in found),
            note=f"More than one amount was said ({said}): pick the one paid.",
        )
    first = found[0]
    return Extracted(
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
            return Extracted(
                value=today - timedelta(days=back),
                status=FieldStatus.ok,
                evidence=view.original_span(*m.span()),
            )
    if m := _TODAY.search(text):
        return Extracted(value=today, status=FieldStatus.ok, evidence=view.original_span(*m.span()))
    return Extracted()


# --- Client name --------------------------------------------------------------------------

# Words that are never (part of) a name here, in the Latin view, lower case. Grouped by
# what they are, not by line seen: payment words, function words, honorifics, relatives.
_NOT_NAME = set(
    """
    a an the and or but so to of in on at for by with from my me i he she his her him we our
    you your they their them it its this that is was were has have had will would be been
    okay ok yes no not just also only now then today yesterday tomorrow morning evening
    received receive got get paid pay pays paying gave give given sent send transferred
    transfer deposited deposit credited credit came come brought handed collected took
    payment payments fee fees fess amount money balance advance part full installment
    instalment rupees rupee rs inr cash cheque upi gpay phonepe paytm bank account neft imps
    rtgs online receipt number case hearing appearance remaining pending later next new
    sir madam mam mr mrs ms dr client clients side behalf
    actually basically matlab toh to bhai haan ha accha acha achha arey arre um umm uh
    ne se ka ki ke ko ne mein me par pe aur bhi hai he hain tha thi the ho gaya gayi gaye
    diya diye die di de dena mila mile mili milaa milii aaya aayaa aaj kal abhi ab pehle
    phir baad liye liya lie wala wali wale unki unka unke uski uska uske usne usi apni apna
    fees phiis pement peshii peshi kist kisht kisth hissa baaki baki puraa pura jii ji
    taraph taraf saath kar karke kiya kiye kii kaa
    avar avanga avangka avanka avaru avan aval taan thaan than tan naan enakku ennoda
    kitta kitte kittai iruntu irundhu irunthu vantussu vandhuchu vanthuchu vantatu
    kotuttaar kotuttaangka kuduthaanga kuduthaaru koduthaanga koduthaar kuduthaar
    kattinaaru kattinaar kattinaanga anuppinaar anuppinaanga anuppinatu pannitaaru
    pannitaanga panninaaru vaangkinen vaanginen vaangitten panam hpiis fees ku ukku
    adhu athu idhu ithu inniki innaikku nettu nethu inru amount la le
    bad baad baat turant wo woh yeh ye mujhe mujhko wahi vahi usi isi chuke chuka kaafi
    hisaab after before came then outside inside near towards via less aama aamaa ama
    paakki baakki bakki atvaans advaans shri smt appuram ippo ipo sari tavanai thavanai
    mutal mudhal irantaavatu rentaavatu motta mottam kanakku muulamaa moolama
    mm mmm hmm hm aang aan ang haa court kort kortt adaalat office chamber hall hue hua hui
    pelans pelens balans google phone g net
    """.split()  # noqa: SIM905 (a word block reads better than 300 quoted strings)
)
_HONORIFIC = {"ji", "jii", "sir", "saab", "sahab", "madam", "amma", "anna", "akka", "garu"}
_RELATIVE = {
    "wife", "husband", "son", "daughter", "brother", "sister", "father", "mother", "mom",
    "dad", "uncle", "aunt", "bhai", "bhaaii", "behen", "bahan", "beti", "betii", "beta",
    "betaa", "bete", "patni", "patnii", "pati", "maa", "papa", "manaivi", "makan", "makal",
    "tampi", "thambi", "annan", "appa",
}  # fmt: skip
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
_NAME_AFTER = re.compile(r"^(?:from|by)$")
_TITLES = {"mr", "mrs", "ms", "dr", "shri", "smt", "sri", "thiru", "tirumati"}
# Between a name and its "se"/"ne": "Gaurav ki taraf se", "Kamal ke bhai ne".
_LINKS = {"ke", "ki", "ka", "kii", "kaa", "taraf", "taraph", "or", "aur"}
_TA_FROM = ("கிட்டயிருந்து", "கிட்டருந்து", "கிட்டே", "கிட்ட", "கிட்டை")
_LATIN_FROM = ("kittairundhu", "kittairuntu", "kitte", "kitta", "kittai")


def _clean(word: str) -> str:
    """Lower case, edge punctuation and a possessive off: "Dhanapal's," -> dhanapal."""
    return re.sub(r"['\u2019]s$", "", word.lower().strip('.,!?;:"()₹-/।')).strip("'\u2019")


def _is_name_word(word: str) -> bool:
    bare = _clean(word)
    return (
        bool(bare)
        and bare.replace("'", "").isalpha()  # D'Souza
        and not bare.endswith(("kku", "fees", "feesku"))  # Tamil "to/for": kesukku, feesku
        and not bare.startswith(("fee", "hpiis", "phiis"))
        and bare not in _NOT_NAME
        and bare not in _HONORIFIC
        and bare not in _RELATIVE
        and not any(p.search(bare) for p in _METHODS.values())
    )


def _strip_from(latin: str) -> int:
    """How many Latin letters at the end of a word are an attached "from" (isakkimuttukitta)."""
    bare = _clean(latin)
    for suffix in _LATIN_FROM:
        if bare.endswith(suffix) and len(bare) > len(suffix) + 2:
            return len(suffix)
    return 0


def _name_from(view: AnalysisView, words: list[str], first: int, last: int) -> Extracted[str]:
    """The original words behind tokens first..last (inclusive), possessive and attached
    "from" taken off: "Dhanapal's" -> Dhanapal; இசக்கிமுத்துகிட்ட -> இசக்கிமுத்து."""
    tokens = view.tokens[first : last + 1]
    text = view.original[tokens[0].start : tokens[-1].end].strip(".,!?;:'\"()-।")
    text = re.sub(r"['\u2019]s$", "", text)
    for suffix in _TA_FROM:
        if text.endswith(suffix) and len(text) > len(suffix) + 1:
            text = text[: -len(suffix)]
            break
    if _strip_from(words[last]) and text.isascii():
        text = text[: -_strip_from(words[last])]
    return Extracted(value=text, status=FieldStatus.inferred, evidence=text, note=NAME_NOTE)


def _run_back(words: list[str], end: int) -> int:
    """First index of the run of name words that ends at `end` (at most 2 words: "X Y ne")."""
    start = end
    while start > 0 and end - start < 1 and _is_name_word(words[start - 1]):
        if re.search(r"[.,!?;:।]$", words[start - 1]):
            break
        start -= 1
    return start


def _client(view: AnalysisView) -> Extracted[str]:
    words = view.latin.split()
    if len(words) != len(view.tokens):  # never expected; don't guess on a misaligned view
        return Extracted()
    amounts = _money(view)
    # Money and phone numbers are never a name: "Salma madam balance two thousand paid".
    numbers = [(a.start, a.end) for a in amounts] + [
        (p.start, p.end) for p in find_phones(view.latin)
    ]
    words = [
        "" if any(t.latin_start < end and start < t.latin_end for start, end in numbers) else w
        for t, w in zip(view.tokens, words, strict=True)
    ]
    # 1. "from X", "by X" (not "by UPI"); "from Mr. Ansari" -> Ansari.
    for i, word in enumerate(words[:-1]):
        if not _NAME_AFTER.match(_clean(word)):
            continue
        while i + 2 < len(words) and _clean(words[i + 1]) in _TITLES:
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
            return _name_from(view, words, i + 1, j)
    for i, word in enumerate(words):
        bare = _clean(word)
        # 2. "X paid", "X ne", "X se", "X kitta", and "X's wife paid", "X ke bhai ne".
        if i and _NAME_BEFORE.match(bare):
            end = i - 1
            while end > 0 and _clean(words[end]) in _RELATIVE | _HONORIFIC | _LINKS:
                end -= 1
            if bare == "se" and not _is_name_word(words[end]):
                continue
            if _is_name_word(words[end]):
                return _name_from(view, words, _run_back(words, end), end)
        # 3. A name with "from" attached: இசக்கிமுத்துகிட்ட, isakkimuttukitta.
        if _strip_from(word) and _is_name_word(bare[: -_strip_from(word)]):
            return _name_from(view, words, i, i)
    # 4. A name opening the sentence before the amount: "Ramesh 3,000 GPay pannitaaru",
    #    "ஆயிஷா 2500 கொடுத்தாங்க". Only when the amount follows within two words.
    #    Fillers before it are skipped ("ஆமா அஸ்வின் ..."), and so is an opening sentence
    #    of payment words alone ("Fee received. Meena. 45,000."); at most two name words.
    start = 0
    while start < len(words) - 1 and _clean(words[start]) in _FILLERS:
        start += 1
    opening = next((i for i, w in enumerate(words) if w.endswith(".")), None)
    if (
        opening is not None
        and opening < 3
        and all(_clean(w) in _NOT_NAME for w in words[start : opening + 1])
    ):
        start = opening + 1
    if amounts and _is_name_word(words[start]):
        end = start
        while end + 1 < len(words) and end < start + 1 and _is_name_word(words[end + 1]):
            end += 1
        first_amount = next(i for i, t in enumerate(view.tokens) if t.latin_end > amounts[0].start)
        between = [_clean(w) for w in words[end + 1 : first_amount]]
        skippable = _NOT_NAME | _HONORIFIC | {""}
        if 0 <= first_amount - end <= 3 and all(w in skippable for w in between):
            return _name_from(view, words, start, end)
    return Extracted()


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
