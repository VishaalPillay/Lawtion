"""New case (intake), read by rules: no key needed. Every value is words the lawyer said.

- **client_phone**: a 10-digit Indian mobile number (`ok`); two different ones are `ambiguous`.
- **client_name**: after "client" / "new client" / "naya client" / புது கிளையன்ட் /
  கட்சிக்காரர் / "vakalat from", or before "is my new client", "ki taraf se", சார்பா,
  "-kitte irundhu vakalat", "நாம் மீனாவுக்காக". Always `inferred`.
- **parties**: "X versus / vs / v. / எதிர் / बनाम Y"; a respondent alone from "against Y",
  "Y ke khilaaf", "Y mela", "opposite party Y", "other side is Y", "divorce from Y". When the
  client is filing against someone, the client is the petitioner (`inferred`).
- **our_side**: "we are for the plaintiff", "he is the petitioner", "I will defend"; or the
  client is one of the parties (`inferred`).
- **case_type**: from the lawyer's words, never a legal judgement: divorce, maintenance;
  bail, FIR, police, complaint, cheque bounce, assault; sue, suit, damages, recovery, money
  back, eviction (ஜாமீன், तलाक…). Always `inferred`; words of two types are `ambiguous`
  ("assaulted … suing for damages").
- **category** (the card's "Matter"): what the dispute is about, in the words said ("assault,
  damages", "498A"), `inferred`.
- **fees**: each amount takes the nearest fee word: advance / एडवांस / முன்பணம்; per
  appearance / har peshi; fee / फ़ीस / பீஸ் / total / agreed / तय. An amount with no fee
  word is not read.
- **next_date**: only a date with a hearing word ("next date", "hearing 18 December ko",
  "pehli peshi 18 March"), read by the hearing card's date rules.
- **client_language**: "messages in Hindi", "Tamil pesuvaanga", "unki bhasha hindi".
- **court_name**, **case_number**: "Sessions Court", "HMOP 628/2024" as said (Latin script).

With a key and consent the LLM's spans fill what the rules left empty and a disagreement is
flagged (`llm.apply_new_case`).
"""

import re
from collections.abc import Callable
from datetime import date

from lawtion.domain.schemas import (
    CaseType,
    Extracted,
    FeeKind,
    FieldStatus,
    InputLanguage,
    Language,
    NewCaseDraft,
    OurSide,
)
from lawtion.extraction.rules import extract_next_date
from lawtion.understand.extract import advance, other_side
from lawtion.understand.extract import case_details as details
from lawtion.understand.extract.names import (
    HONORIFIC,
    RELATIVE,
    TITLES,
    clean,
    is_name_word,
    name_from,
    run_back,
    strip_from,
)
from lawtion.understand.normalise import (
    Amount,
    AnalysisView,
    analysis_view,
    find_amounts,
    find_phones,
    latin_words,
)

_END = re.compile(r"[.,!?;:।]$")
_ABBREVIATIONS = {"rs.", "no.", "mr.", "mrs.", "ms.", "dr.", "st.", "sr.", "jr.", "adv.", "smt."}


def _stops(word: str) -> bool:
    """Does the word end a sentence? Not "Rs." or "No." (Fee Rs. 45000)."""
    return bool(_END.search(word)) and word.lower() not in _ABBREVIATIONS


NAME_NOTE_CLIENT = "Client read from what you said: check it."

# --- Case type ----------------------------------------------------------------------------

_TYPES: dict[CaseType, re.Pattern[str]] = {
    CaseType.family: re.compile(
        r"\b(?:divorce|divors|vivaakarattu\w*|talaa[kq]\w*|maintenance|mentenens\w*|meyintenans\w*"
        r"|jiivanaamsam\w*|jeevanamsam\w*|bharana-poshan\w*|bharan[ -]poshan\w*"
        r"|child custody|custody of (?:the )?(?:child|children|son|daughter|kids?)|kastadii"
        r"|guardianship|conjugal|family court|kutumpa|hmop|phaimilii|domestic violence"
        r"|family (?:dispute|matter|case|problem|issue)s?|matrimonial"
        r"|gharelu+ hinsaa?|dv act)\b"
    ),
    CaseType.criminal: re.compile(
        r"\b(?:bail|anticipatory|jamaanat\w*|jaamiin\w*|munjaamiin\w*|fir|ndps|quash\w*"
        r"|cheque bounce|check bounce|chek baauns|chek pavuns\w*|ni act|138|theft|chorii"
        r"|tiruttu\w*|maarapiit|murder|assault(?:ed|ing)?|stab(?:bed|bing)?|jail(?:ed)?|jel|jeyil"
        r"|arrest(?:ed)?|criminal|kriminal|kiriminal|dowry|dahej"
        r"|varatatsanai\w*|police|pulis|poliis\w*|complaint|shikaayat|pukaar\w*"
        r"|ephaaaiiaar|ehpaiaar|pcr|498a|cheating|dhokhaa\w*)\b"
    ),
    CaseType.civil: re.compile(
        r"\b(?:suit|recovery|rikavarii?|eviction|bedakhalii|rent|vaatakai|property|partition|injunction"
        r"|specific performance|sale deed|gift deed|probate|declaration|land|zameen|zamiin"
        r"|jameen|jamiin|sivil"
        r"|civil|consumer|mact|motor accident|cottu|sottu|sotthu|encroachment|paartiishan"
        r"|mutation|daakhila?-khaarij|kiraaya\w*|kiraya|vasiiyat|wasiyat"
        r"|su(?:e|es|ed|ing)|damages?|money back|(?:get|getting|recover|recovering) "
        r"(?:(?:the|his|her|my|our|their) )?money|(?:paise|paisaa?) (?:v|w)aa?pas"
        r"|(?:panam|kaasu) th?irupp\w*|na(?:sh|s)ta ?(?:ii|ee)[dt]u|harjaa?naa?)\b"
    ),
}


# "A consumer complaint" is the consumer forum's, not a criminal complaint.
_CONSUMER_COMPLAINT = re.compile(
    r"(?<=consumer )(?:(?:court|forum|commission) )?complaint"
    r"|(?<=nukarvoor )pukaar|(?<=upabhoktaa )shikaayat"
)


# What the lawyer says will be done about it, as against what happened.
_CRIMINAL_STEP = re.compile(
    r"\b(?:complaint|shikaayat|pukaar\w*|fir|ephaaaiiaar|ehpaiaar|police|pulis|poliis\w*"
    r"|jail(?:ed)?|jel|jeyil|arrest(?:ed)?|bail|jamaanat\w*|jaamiin\w*)\b"
)
# Civil words that only say money is wanted too; "suit", "sue" and "recovery" are steps.
_MONEY_WISH = re.compile(
    r"damages?|money back|(?:get|getting|recover|recovering) (?:\w+ )?money"
    r"|(?:paise|paisaa?) (?:v|w)aa?pas|(?:panam|kaasu) th?irupp\w*|na(?:sh|s)ta ?(?:ii|ee)[dt]u"
    r"|harjaa?naa?"
)


def _case_type(view: AnalysisView) -> Extracted[CaseType]:
    # Blanked, not removed, so the other words stay where the evidence expects them.
    text = _CONSUMER_COMPLAINT.sub(lambda m: " " * len(m.group()), view.latin.lower())
    said = {kind: m for kind, pattern in _TYPES.items() if (m := pattern.search(text))}
    if not said:
        return Extracted[CaseType]()
    words = ", ".join(view.original_span(*m.span()) for m in said.values())
    # "A complaint, put him in jail, and money for the damage": the step named is criminal.
    # Shown as that, still to be checked.
    if (
        set(said) == {CaseType.criminal, CaseType.civil}
        and (step := _CRIMINAL_STEP.search(text))
        and all(_MONEY_WISH.fullmatch(m.group()) for m in _TYPES[CaseType.civil].finditer(text))
    ):
        return Extracted[CaseType](
            value=CaseType.criminal,
            status=FieldStatus.ambiguous,
            evidence=view.original_span(*step.span()),
            note="Criminal from your words, but money is claimed too: check it.",
        )
    if len(said) > 1:
        return Extracted[CaseType](
            status=FieldStatus.ambiguous,
            evidence=words,
            note=f"Words of more than one kind of case ({words}): check it.",
        )
    kind = next(iter(said))
    return Extracted[CaseType](
        value=kind,
        status=FieldStatus.inferred,
        evidence=words,
        note=f"Read as {kind.value} from '{words}': check it.",
    )


# What the dispute is about. Process words (suit, police, complaint, civil) say how it is
# fought, not what over, so they are not here.
_MATTER = re.compile(
    r"\b(?:assault(?:ed|ing)?|maarapiit|stab(?:bed|bing)?|(?<!heart )attack(?:ed|ing)?"
    r"|(?:verbal(?:ly)? )?abus(?:e|ed|es|ing)|harass(?:ed|es|ing|ment)?|threat(?:s|en\w*)?"
    r"|damages?|harjaa?naa?|na(?:sh|s)ta ?(?:ii|ee)[dt]u"
    r"|cheque bounce|check bounce|chek baauns|chek pavuns\w*"
    r"|money recovery|recovery of (?:the )?money|recovery|money suit|money back"
    r"|(?<=for )money|(?:paise|paisaa?) (?:v|w)aa?pas|(?:panam|kaasu) th?irupp\w*"
    r"|divorce|talaa[kq]|vivaakarattu\w*|maintenance|jiivanaamsam\w*|jeevanamsam\w*"
    r"|child custody|guardianship|domestic violence|gharelu+ hinsaa?|dowry|dahej"
    r"|anticipatory bail|bail|jamaanat|jaamiin|theft|chorii|tiruttu\w*|cheating|dhokhaa\w*"
    r"|murder|ndps|498a|138|eviction|bedakhalii|rent|vaatakai|kiraayaa?|kiraya"
    r"|(?:family|land|property) dispute|partition|property|cottu|sottu|sotthu|land|zameen"
    r"|zamiin|jameen|jamiin|encroachment|injunction|specific performance|sale deed|gift deed"
    r"|probate|motor accident|accident|mact)\b"
)


def _matter(view: AnalysisView) -> Extracted[str]:
    said: dict[str, str] = {}
    for m in _MATTER.finditer(view.latin.lower()):
        words = view.original_span(*m.span()).strip(" .,;:!?।\"'()")
        said.setdefault(words.casefold(), words)
    if not said:
        return Extracted[str]()
    matter = ", ".join(said.values())
    return Extracted[str](
        value=matter,
        status=FieldStatus.inferred,
        evidence=matter,
        note="The matter, in your words: check it.",
    )


# --- Phone --------------------------------------------------------------------------------


# --- Names: client and parties ------------------------------------------------------------

_INTAKE_WORDS = set(
    """
    new naya nayaa naye nai naii putu pudhu puthu putiya client clients clint klaaint kalaaint
    kilaiyant katsikkaarar case kes cases matter matters maamalaa mukadamaa vakalat vakaalat
    vakkaalattu wakalat vakalatnama petition petitions suit appeal file filing filed entry
    divorce maintenance bail versus vs against side party opposite opposing opposition opponent
    other name named called phone phon pon number
    mobile whatsapp fee fees total advance agreed court hearing date posting tomorrow today
    first next sir madam our we us i my me will defend notice received husband wife
    mera meraa mere meri merii hamara hamaraa humara ye yeh wo woh unka unki unke
    wants want wanted needs need came come comes has have had is was wants to file engaged
    ni act sec section ipc crpc bns bnss under paas up took taking accepted ek minat minute
    matalab entrii notis suno suniye dekho achchhaa achchaa acha achha accha yaanii majistret
    magistrate judge jaj person guy man lady gentleman someone like one called
    """.split()  # noqa: SIM905
)
_CLIENT_AFTER = {
    "client", "clint", "klaaint", "kalaaint", "kilaiyant", "katsikkaarar", "muvakkil",
    "muvakkila",
}  # fmt: skip
_ENGAGED = re.compile(r"^(?:engaged|retained|instructed|hired)$")
# "vakalat" and "matter" name the client only as "new vakalat X", "vakalat from X",
# "naya matter X": "vakalat sign ki" and "vakalat vaangiten" are not names.
_CLIENT_AFTER_NEW = {"vakalat", "vakaalat", "vakkaalattu", "wakalat", "matter", "maamalaa"}
_NEW = {"new", "naya", "nayaa", "naye", "nai", "naii", "nae", "putu", "pudhu", "puthu", "putiya"}
_VERSUS = {"vs", "v", "versus", "v/s", "etir", "banaam", "vs."}
_AGAINST_AFTER = {"against", "vipakshii", "saamane", "vipaksh"}
_AGAINST_BEFORE = {"khilaaph", "khilaaf", "khilaf", "khilaph", "mela", "melai", "etiraa"}
_FOR_SUFFIXES = ("வுக்காக", "க்காக", "ukkaaka", "kkaaka")
# Words that follow a party's name: the name before them is not part of the client's.
# Done to the client by the other side, said in the passive: "was attacked by X".
_HARMED = {
    "attacked", "assaulted", "beaten", "beat", "hit", "stabbed", "slapped", "injured", "hurt",
    "threatened", "intimidated", "harassed", "abused", "insulted", "defamed", "blackmailed",
    "cheated", "defrauded", "duped", "conned", "deceived", "misled", "robbed", "looted",
    "mugged", "kidnapped", "molested", "tortured", "evicted", "dispossessed", "sued",
    "betrayed", "attacked,", "cheated,",
}  # fmt: skip
_PARTY_AFTER_NAME = _AGAINST_BEFORE | _VERSUS | {"opposite", "ke", "kku", "ukku"}
_MINE = {"enakku", "mera", "meraa", "mere", "meri", "my", "hamara", "naan", "en"}
_DEFEND = re.compile(
    r"\b(?:i will defend|we will defend|defend(?:ing)? (?:him|her|them)|received a notice"
    r"|got a notice|notice from|against us|against him|against her)\b"
)


def name_word(word: str) -> bool:
    return (
        is_name_word(word)
        and clean(word) not in _INTAKE_WORDS
        and not clean(word).endswith(_VERB_ENDINGS)
        and not _types_in(word)
    )


def _types_in(word: str) -> bool:
    bare = clean(word)
    return any(p.fullmatch(bare) for p in _TYPES.values())


# Said between a cue and the name: "client is basically X", "client vandhu X", "client hai na X",
# "a person called X".
_FILLERS = {
    "is", "name", "named", "called", "basically", "actually", "like", "so", "just", "one",
    "this", "that", "the", "a", "an", "person", "guy", "man", "lady", "gentleman", "someone",
    "you", "know", "okay", "ok", "well", "um", "uh",
    "hai", "he", "na", "naa", "matlab", "matalab", "toh", "yaani", "yaanii", "ye", "yeh",
    "wo", "woh", "vo", "ek",
    "vantu", "vandhu", "vandu", "oru", "athu", "adhu",
}  # fmt: skip
# And between a cue and the other party: "versus the opposing party X", "vipakshi party X".
_OTHER_SIDE = _FILLERS | {
    "opposing", "opposite", "opposition", "other", "party", "paartii", "paarty", "side",
}  # fmt: skip
# After a name, these end it for certain, so three or four words are one name.
_NAME_ENDS = _VERSUS | {
    "opposite", "opposing", "opposition", "against", "phone", "phon", "pon", "number", "mobile",
}  # fmt: skip
# Tamil verbs that sit where a name would ("client vandhu sonnaanga"); no capital to tell by.
_VERB_ENDINGS = ("naangka", "naanga", "taangka", "taanga", "naaru", "taaru")


def _skip(words: list[str], at: int, over: set[str]) -> int:
    """The first word at or after `at` that could be a name: fillers are passed over, but
    never past the end of a sentence."""
    while at < len(words) - 1 and clean(words[at]) in over and not words[at].endswith((".", "।")):
        at += 1
    return at


def _anywhere(_: int) -> bool:
    return True


def _capitals(view: AnalysisView) -> Callable[[int], bool]:
    """Where speech-to-text capitalises names, a lower-case word isn't one: "my client,
    punched him", "the opposing party is Ramesh hit me". Typing with no capitals gives no
    such signal, and Tamil and Hindi have none."""
    said = [view.original[t.start : t.end].lstrip("\"'(") for t in view.tokens]
    cased = any(
        i and len(w) > 1 and w[0].isupper() and not said[i - 1].endswith((".", "!", "?", "।"))
        for i, w in enumerate(said)
    )
    return lambda i: not (cased and said[i][:1].isascii() and said[i][:1].islower())


def _run_forward(
    words: list[str], first: int, most: int = 2, proper: Callable[[int], bool] = _anywhere
) -> int | None:
    """Last index of the name that starts at `first`, or None if no name starts there. A
    name is `most` words, or up to four where something plainly ends it ("X Y Z versus")."""
    while first < len(words) and clean(words[first]) in TITLES:
        first += 1
    if first >= len(words) or not (name_word(words[first]) and proper(first)):
        return None
    last = first
    while (
        last + 1 < len(words)
        and last - first < 3
        and not _END.search(words[last])
        and name_word(words[last + 1])
        and proper(last + 1)
        and not _is_the_other_party(words, last + 1)
    ):
        last += 1
    ended = (
        last + 1 >= len(words)
        or bool(_END.search(words[last]))
        or clean(words[last + 1]) in _NAME_ENDS
    )
    return last if ended else min(last, first + most - 1)


def _is_the_other_party(words: list[str], at: int) -> bool:
    """Is the word at `at` the other party's name, not more of this one: "client
    Chandrasekar Kaveri mela", "client Dinesh Padma opposite party"? Not when the other party
    is named after it ("client Arun Prakash opposite party Selvam"), and never before
    "versus", where it is the end of this name."""
    after = [clean(w) for w in words[at + 1 : at + 3]]
    if not after or _END.search(words[at]):
        return False
    if after[0] in _AGAINST_BEFORE | {"kku", "ukku"}:
        return True
    if after[0] == "ke":
        return after[1:] != [] and after[1] in _AGAINST_BEFORE
    if after[0] != "opposite":
        return False
    named = _skip(words, at + 2, _OTHER_SIDE)
    return named >= len(words) or not name_word(words[named])


_BUSINESS = {
    "traders", "agencies", "agency", "enterprises", "stores", "store", "industries", "finance",
    "motors", "textiles", "jewellers", "electricals", "hardwares", "hardware", "company",
}  # fmt: skip


def _skip_titles(words: list[str], start: int, last: int) -> int:
    """Where a name starting at `start` begins once titles are dropped. A business keeps its
    "Sri" ("Sri Lakshmi Traders" is the firm's name), a person loses it ("Mr Raghu")."""
    if clean(words[last]) in _BUSINESS:
        return start
    while start < last and clean(words[start]) in TITLES:
        start += 1
    return start


def _name_before(
    view: AnalysisView, words: list[str], end: int, *, skip: bool = True
) -> Extracted[str] | None:
    """The name ending at `end`. With `skip`, honorifics and relatives in between are passed
    over ("Kamal ke bhai"): right for "who is the client", wrong for "who is the case
    against" ("கார்த்திகேயன் தம்பி மேல" is against the brother, not Karthikeyan)."""
    while (
        skip and end > 0 and clean(words[end]) in RELATIVE | HONORIFIC | {"ke", "ki", "ka", "kii"}
    ):
        end -= 1
    while not skip and end > 0 and clean(words[end]) in HONORIFIC:
        end -= 1
    if end < 0 or not name_word(words[end]):
        return None
    return name_from(view, words, run_back(words, end, name_word), end)


def _client(view: AnalysisView, words: list[str]) -> Extracted[str]:
    proper = _capitals(view)
    for i, word in enumerate(words):
        bare = clean(word)
        # "client Kumar Raja", "naya client Imran Sheikh", "vakalat from Rajeshwari"
        from_next = i + 1 < len(words) and clean(words[i + 1]) in {"from", "by"}
        # "I have been engaged by Manoj"
        if _ENGAGED.match(bare) and from_next:
            by = _skip(words, i + 2, _FILLERS)
            if (last := _run_forward(words, by)) is not None:
                return name_from(view, words, by, last)
        new_before = i > 0 and clean(words[i - 1]) in _NEW
        anchor = bare in _CLIENT_AFTER or (bare in _CLIENT_AFTER_NEW and (from_next or new_before))
        # "ஷீலா புது கிளையன்ட்", "Sheela new client"
        # "ஷீலா புது கிளையன்ட்", "Abirami enakku pudhu client"
        before = i - 2 - (i >= 3 and clean(words[i - 2]) in _MINE)
        if (
            bare in _CLIENT_AFTER
            and new_before
            and before >= 0
            and (found := _name_before(view, words, before, skip=False)) is not None
        ):
            return found
        if anchor and (not _END.search(word) or word.endswith((":", ","))):
            start = i + 2 if from_next else i + 1
            nxt = _skip(words, start, _FILLERS)
            # After "is" or a filler only a capitalised word is a name: "client is coming".
            if nxt > start and view.original[view.tokens[nxt].start].islower():
                continue
            # "the client is Tamil speaking": a language is not a name.
            if (
                nxt < len(words)
                and clean(words[nxt]) not in _LANGUAGES
                and (last := _run_forward(words, nxt, proper=proper)) is not None
            ):
                return name_from(view, words, _skip_titles(words, nxt, last), last)
        # "Mohammed Rafi is my new client", "Tausif ki taraf se", "ஷகீலா சார்பா"
        if i and (
            (
                bare == "is"
                and [clean(w) for w in words[i + 1 : i + 3]] in (["my", "new"], ["my", "client"])
            )
            or (bare in {"taraf", "taraph"} and i >= 2)
            or bare in {"saarpaa", "saarpaaka", "saarbaa"}
        ):
            end = i - 2 if bare in {"taraf", "taraph"} else i - 1
            if (found := _name_before(view, words, end)) is not None:
                return found
        # "Poongodi-kitte irundhu vakalat", "நாம் மீனாவுக்காக"
        near = [clean(w) for w in words[max(0, i - 3) : i + 4]]
        if strip_from(word) and any(w in _CLIENT_AFTER | _CLIENT_AFTER_NEW for w in near):
            return name_from(view, words, i, i)
        if (
            i
            and clean(words[i - 1]) in {"naam", "naan", "naanga"}
            and bare.endswith(_FOR_SUFFIXES[2:])
        ):
            text = view.original[view.tokens[i].start : view.tokens[i].end].strip(".,")
            for suffix in _FOR_SUFFIXES:
                if text.endswith(suffix) and len(text) > len(suffix) + 1:
                    text = text[: -len(suffix)]
                    break
            return Extracted[str](
                value=text, status=FieldStatus.inferred, evidence=text, note=NAME_NOTE_CLIENT
            )
    return _client_by_case(view, words) or Extracted[str]()


_CASE_NOUNS = {
    "case", "cases", "kes", "kesa", "matter", "maamalaa", "maamlaa", "mamla", "file", "phail",
    "phaail", "phaaila", "suit", "claim", "petition", "complaint", "appeal", "mukadamaa",
    "yaachikaa", "daavaa", "daava",
}  # fmt: skip
_OF = {"ka", "ki", "ke", "kaa", "kii"}
_FOR = {"liye", "lie", "liya"}
# "X has engaged me", "X wants to file", "X walked in", "X came to the chamber".
_ARRIVED = {
    ("has", "engaged"), ("wants", "to"), ("walked", "in"), ("came", "in"), ("came", "to"),
    ("came", "with"), ("came", "for"),
}  # fmt: skip


def _client_by_case(view: AnalysisView, words: list[str]) -> Extracted[str] | None:
    """The client from whose case it is, for lines with no client word: "Irfan ka naya MACT
    case", "Thomas sir's consumer complaint", "रीता गुप्ता की प्रॉपर्टी की फाइल", "भूपेंद्र
    के लिए नया केस", "Selvi has engaged me". Never through a relative ("Srinivas's brother
    came" is the brother, whose name wasn't said) or a party cue ("Rekha ke khilaf")."""
    for i, word in enumerate(words):
        bare = clean(word)
        nxt = [clean(w) for w in words[i + 1 : i + 5]]
        if not nxt or nxt[0] in RELATIVE | _PARTY_AFTER_NAME | _AGAINST_AFTER:
            continue
        # "चेक बाउंस का केस", "tenancy ka matter": a case word straight after "ka" makes the
        # word before it the subject, not a person; a name is followed by more ("X ka naya
        # case", "X ki property ki file").
        case_follows = (
            any(w in _CASE_NOUNS for w in nxt)
            and nxt[0] not in _CASE_NOUNS
            and not _END.search(word)
        )
        end: int | None = None
        if bare in _OF and i and case_follows and nxt[0] not in _FOR:
            end = i - 1  # "Irfan ka", "आयशा बेगम जी का"
        elif (
            bare in _FOR
            and i >= 2
            and clean(words[i - 1]) == "ke"
            and case_follows
            # not a verb: "नोटिस भेजने के लिए केस" is a case "for sending a notice"
            and not clean(words[i - 2]).endswith("ne")
        ):
            end = i - 2  # "X ke liye naya case"
        elif word.lower().endswith(("'s", "\u2019s")) and case_follows:
            stem = word[:-2]
            if clean(stem) in HONORIFIC and i:  # "Thomas sir's"
                end = i - 1
            elif name_word(stem):
                return name_from(view, words, run_back(words, i, name_word), i)
        elif (bare, nxt[0]) in _ARRIVED and i:
            end = i - 1
        # "cheque bounce ka naya case", "डिवोर्स का नया मामला": the kind of case, not a name.
        topic = " ".join(clean(w) for w in words[max(0, (end or 0) - 1) : (end or 0) + 1])
        if end is not None and any(p.search(topic) for p in _TYPES.values()):
            continue
        if (
            end is not None
            and end >= 0
            and (found := _name_before(view, words, end, skip=False)) is not None
        ):
            return found
    return None


def _in_full(party: Extracted[str], client: Extracted[str]) -> Extracted[str]:
    """ "Meena Lakshmi Sundaram versus": the words before "versus" are read two at a time, so
    a party that is the end of the client's name is the client."""
    if party.value and client.value and client.value.endswith(f" {party.value}"):
        return party.model_copy(update={"value": client.value, "evidence": client.value})
    return party


def _parties(
    view: AnalysisView, words: list[str], client: Extracted[str]
) -> tuple[Extracted[str], Extracted[str], bool]:
    """(petitioner, respondent, the client is filing)."""
    for i, word in enumerate(words):
        bare = clean(word)
        if bare in _VERSUS and i and i + 1 < len(words) and clean(words[i + 1]) != "tarappu":
            first = _skip(words, i + 1, _OTHER_SIDE)
            last = _run_forward(words, first, most=3)  # "Shree Ganesh Agencies"
            pet = _name_before(view, words, i - 1, skip=False)
            if last is not None and pet is not None:
                start = _skip_titles(words, first, last)
                return _in_full(pet, client), name_from(view, words, start, last), False
    respondent: Extracted[str] | None = None
    proper = _capitals(view)
    for i, word in enumerate(words):
        bare, after = clean(word), [clean(w) for w in words[i + 1 : i + 3]]
        starts: int | None = None
        if bare in _AGAINST_AFTER or (
            bare == "from" and i and clean(words[i - 1]) in {"divorce", "talaak", "separation"}
        ):
            starts = i + 1
        elif bare == "opponent" and after[:1] == ["is"]:
            starts = i + 2
        elif bare == "by" and i and clean(words[i - 1]) in _HARMED:
            # "My client Sanjay was attacked by Suresh": the one who did it is the other side.
            starts = i + 1
        elif (
            bare in {"opposite", "opposing", "opposition", "other"}
            and after[:1] in (["party"], ["side"])
        ) or (bare == "etir" and after[:1] == ["tarappu"]):
            # "Kavitha is the other party", "Raghavan opposite party": the name is before it,
            # unless that name is the client's ("New client Dinesh opposite party").
            back = [clean(w) for w in words[max(0, i - 2) : i]]
            end = i - 3 if back == ["is", "the"] else i - 1
            before = _name_before(view, words, end, skip=False) if end >= 0 else None
            if before and not _END.search(words[end]) and not _overlaps(before, client):
                respondent = before
                break
            # "opposite party Prem Bhat", "other side is Joseph": after it, unless a comma
            # or a full stop ends the phrase ("…the other party, language Marathi").
            if not _END.search(words[i + 1]):
                starts = i + 2
                if starts < len(words) and clean(words[starts]) in {"is", "was"}:
                    starts += 1
        elif bare in _AGAINST_BEFORE and i:
            end = i - 2 if clean(words[i - 1]) in {"ke", "ki", "kku", "ukku"} else i - 1
            respondent = _name_before(view, words, end, skip=False)
            if respondent:
                break
        if starts is not None:
            starts = _skip(words, starts, _OTHER_SIDE)
            if (last := _run_forward(words, starts, proper=proper)) is not None:
                respondent = name_from(view, words, _skip_titles(words, starts, last), last)
                break
    if respondent is None:
        return Extracted[str](), Extracted[str](), False
    if client.value and respondent.value and respondent.value.startswith(client.value + " "):
        rest = respondent.value[len(client.value) + 1 :]
        respondent = respondent.model_copy(update={"value": rest, "evidence": rest})
    if client.value and not _DEFEND.search(view.latin.lower()):
        filed = client.model_copy(
            update={"note": "Your client is taken to be the one filing: check it."}
        )
        return filed, respondent, True
    return Extracted[str](), respondent, False


_SIDE_WORDS = {
    "plaintiff": OurSide.petitioner,
    "petitioner": OurSide.petitioner,
    "complainant": OurSide.complainant,
    "accused": OurSide.accused,
    "respondent": OurSide.respondent,
    "defendant": OurSide.respondent,
}
_OUR_SIDE = re.compile(
    r"\b(?:(?:we are|we're|i am|i'm|appearing|appear) (?:for|on behalf of)(?: the)?"
    r"|(?:he|she|client|they) (?:is|are) the) (?P<side>plaintiff|petitioner|complainant|accused"
    r"|respondent|defendant)s?\b"
)


def _overlaps(a: Extracted[str], b: Extracted[str]) -> bool:
    """Do the two names share a word ("Dinesh Padma" and "Padma")?"""
    if not (a.value and b.value):
        return False
    return bool({clean(w) for w in a.value.split()} & {clean(w) for w in b.value.split()})


def _same(a: Extracted[str], b: Extracted[str]) -> bool:
    return bool(a.value and b.value and clean(a.value) == clean(b.value))


_COMPLAINT = re.compile(r"\b(?:complaint|shikaayat|pukaar\w*)\b")


def _our_side(
    view: AnalysisView, client: Extracted[str], pet: Extracted[str], res: Extracted[str]
) -> Extracted[OurSide]:
    text = view.latin.lower()
    if m := _OUR_SIDE.search(text):
        return Extracted[OurSide](
            value=_SIDE_WORDS[m.group("side")],
            status=FieldStatus.ok,
            evidence=view.original_span(*m.span()),
        )
    for party, side in ((pet, OurSide.petitioner), (res, OurSide.respondent)):
        if _same(client, party):
            if side is OurSide.petitioner and _COMPLAINT.search(text):
                side = OurSide.complainant
            return Extracted[OurSide](
                value=side,
                status=FieldStatus.inferred,
                evidence=party.evidence,
                note=f"Your client is the {side.value}: check it.",
            )
    return Extracted[OurSide]()


# --- Fees ---------------------------------------------------------------------------------

_TOTAL = {
    "fee",
    "fees",
    "phiis",
    "hpiis",
    "fiis",  # फ़ीस
    "piis",  # பீஸ் (Tamil has no "f")
    "total",
    "agreed",
    "tay",
    "fix",
    "fixed",
    "pakki",
    "settled",
}
_APPEARANCE = re.compile(
    r"^(?:per appearance|appearance fee|appearance|har peshi|per hearing|per date|ovvoru vaaytaa)$"
)


_FIRST_ONLY = re.compile(
    r"\bonly\s+(?:for\s+)?(?:the\s+)?first\s+(?:one|appearance|hearing|date|sitting)\b"
    r"|\b(?:first|pehli|pahli|mudhal)\s+(?:appearance|hearing|peshi|date)\s+(?:only|ke\s+liye\s+hi)\b"
    r"|\blater\s+(?:appearances?|hearings?)\s+(?:later|afterwards)\b"
    r"|\bupdate\s+the\s+(?:later|next|other)\s+(?:appearances?|hearings?)\b",
    re.IGNORECASE,
)
_SITTINGS = {"appearance", "hearing", "sitting", "peshi", "date"}
_EACH = {"per", "each", "every"}


def _cue(words: list[str], k: int) -> str | None:
    bare = clean(words[k])
    pair = " ".join(clean(w) for w in words[k : k + 2])
    # "appearance fee of 2,500", "2,500 per court appearance": one fee, charged each time
    before = clean(words[k - 1]) if k else ""
    each = bare in _EACH and {clean(w) for w in words[k + 1 : k + 3]} & _SITTINGS
    fee_word = bare.startswith(("fee", "hpiis", "phiis", "fiis", "piis"))
    named = before in {"appearance", "hearing"} and fee_word
    # "1500 per court appearance and 20000 advance": the "per" already named this phrase's
    # amount; its "appearance" must not also claim the next one (it sits nearer the 20000
    # than "advance" does, which read the advance as a second appearance fee).
    if bare == "appearance" and {clean(w) for w in words[max(0, k - 2) : k]} & _EACH:
        return None
    if _APPEARANCE.match(pair) or bare == "appearance" or each or named:
        return "appearance"
    if bare in advance.ADVANCE_WORDS:
        return "advance"
    if bare in _TOTAL or bare.startswith(("hpiis", "phiis", "fiis", "piis", "fee")):
        return "total"
    return None


def _distance(words: list[str], k: int, span: tuple[int, int]) -> float | None:
    """How far fee word k is from the amount in tokens span, or None if out of reach: up to
    4 words before it or 3 after, not across a full stop. Before it counts as nearer."""
    i, j = span
    if k < i:
        between = words[k:i]
        if i - k > 4 or any(_stops(w) and not w.endswith(",") for w in between):
            return None
        # A comma in between: the word more likely belongs to an amount on its own side
        # ("फीस 2,000 तय, डेढ़ हज़ार एडवांस": तय is the 2,000's).
        return i - k + (1.0 if any(w.endswith(",") for w in between) else 0.0)
    if k >= j:
        if k - j + 1 > 3 or any(_stops(w) for w in words[j - 1 : k]):
            return None
        return k - j + 1.5
    return None


def _each_time_follows(words: list[str], after: int) -> bool:
    """ "fee 2,500 for each hearing": what follows the amount says it is charged every time."""
    for k in range(after, min(after + 4, len(words))):
        if words[k][:1].isdigit() or _stops(words[k - 1]):
            return False
        if clean(words[k]) in {"per", "each", "every"}:
            return bool({clean(w) for w in words[k + 1 : k + 3]} & _SITTINGS)
    return False


def _fees(
    view: AnalysisView, words: list[str]
) -> tuple[dict[str, Extracted[int]], set[int], set[int]]:
    """The fees by kind, then the tokens of the advance amount and of amounts with no fee
    word (for reading whether the advance was paid)."""
    phones = find_phones(view.latin, spoken=True)
    amounts: list[tuple[Amount, tuple[int, int]]] = []
    for a in find_amounts(view.latin, spoken=True):
        if not a.cued and any(p.start < a.end and a.start < p.end for p in phones):
            continue
        i = next(n for n, t in enumerate(view.tokens) if t.latin_end > a.start)
        j = next((n for n, t in enumerate(view.tokens) if t.latin_start >= a.end), len(words))
        amounts.append((a, (i, j)))
    # Each fee word belongs to the amount nearest it ("fee 2500 tay hui, 500 aaj": "tay" is
    # the 2,500's), and each amount takes the kind of its nearest fee word.
    best: dict[int, tuple[float, str]] = {}
    for k in range(len(words)):
        kind = _cue(words, k)
        if kind is None:
            continue
        reach = [
            (d, n)
            for n, (_, span) in enumerate(amounts)
            if (d := _distance(words, k, span)) is not None
        ]
        if not reach:
            continue
        d, n = min(reach)
        if n not in best or d < best[n][0]:
            best[n] = (d, kind)
    for n, (d, kind) in best.items():
        if kind == "total" and _each_time_follows(words, amounts[n][1][1]):
            best[n] = (d, "appearance")
    found: dict[str, list[Amount]] = {}
    for n, (_, kind) in best.items():
        found.setdefault(kind, []).append(amounts[n][0])
    out: dict[str, Extracted[int]] = {}
    for kind, said in found.items():
        values = list(dict.fromkeys(a.paise for a in said))
        evidence = ", ".join(view.original_span(a.start, a.end) for a in said)
        if len(values) > 1:
            out[kind] = Extracted[int](
                status=FieldStatus.ambiguous,
                evidence=evidence,
                note=f"More than one {kind} amount was said: pick one.",
            )
        else:
            out[kind] = Extracted[int](value=values[0], status=FieldStatus.ok, evidence=evidence)
    named = {i for n, (_, kind) in best.items() if kind == "advance" for i in range(*amounts[n][1])}
    loose = {i for n, (_, span) in enumerate(amounts) if n not in best for i in range(*span)}
    return out, named, loose


# --- Other fields -------------------------------------------------------------------------

_LANGUAGES = {
    "hindi": Language.hi, "hindii": Language.hi, "tamil": Language.ta, "tamizh": Language.ta,
    "english": Language.en, "inglish": Language.en, "angrezi": Language.en,
}  # fmt: skip
_LANGUAGE_CUE = re.compile(
    r"\b(?:messages?|msgs?|whatsapp|bhaashaa|bhasha|bhaasha|language|pesu\w*|bol\w*|speaks?"
    r"|samajh\w*|puriyum)\b"
)


def _client_language(view: AnalysisView, words: list[str]) -> Extracted[Language]:
    said: dict[Language, int] = {}
    for i, word in enumerate(words):
        language = _LANGUAGES.get(clean(word).removesuffix("la").removesuffix("le"))
        window = " ".join(clean(w) for w in words[max(0, i - 4) : i + 4])
        if language and _LANGUAGE_CUE.search(window):
            said.setdefault(language, i)
    if len(said) != 1:
        return Extracted[Language]()
    language, i = next(iter(said.items()))
    return Extracted[Language](
        value=language,
        status=FieldStatus.ok,
        evidence=view.original_span(view.tokens[i].latin_start, view.tokens[i].latin_end),
    )


def _court(view: AnalysisView) -> Extracted[str]:
    said = details.court_name(view.original)
    if said is None:
        return Extracted[str]()
    return Extracted[str](value=said.value, status=FieldStatus.inferred, evidence=said.value)


def _court_hall(view: AnalysisView) -> Extracted[str]:
    said = details.court_hall(view.original)
    if said is None:
        return Extracted[str]()
    evidence = view.original[said.start : said.end]
    return Extracted[str](value=said.value, status=FieldStatus.ok, evidence=evidence)


def _case_number(transcript: str) -> Extracted[str]:
    said = details.case_number(transcript)
    if said is None:
        return Extracted[str]()
    return Extracted[str](value=said.value, status=FieldStatus.ok, evidence=said.value)


def _next_date(transcript: str, today: date) -> Extracted[date]:
    found, candidate, _ = extract_next_date(transcript, today, None)
    # Only a date said with a hearing word: a lone date may be the filing day.
    return found if candidate is not None and candidate.score > 0 else Extracted[date]()


def draft(transcript: str, language: InputLanguage, today: date) -> NewCaseDraft:
    view = analysis_view(transcript)
    words = latin_words(view)
    card = NewCaseDraft(transcript=transcript, input_language=language)
    if len(words) != len(view.tokens):  # never expected; don't guess on a misaligned view
        return card
    numbers = [(a.start, a.end) for a in find_amounts(view.latin, spoken=True)] + [
        (p.start, p.end) for p in find_phones(view.latin, spoken=True)
    ]
    named = [
        "" if any(t.latin_start < end and start < t.latin_end for start, end in numbers) else w
        for t, w in zip(view.tokens, words, strict=True)
    ]
    card.client_name = _client(view, named)
    card.petitioner, card.respondent, _ = _parties(view, named, card.client_name)
    card.our_side = _our_side(view, card.client_name, card.petitioner, card.respondent)
    said_phones = other_side.phones(view)
    card.client_phone = said_phones.client
    card.opposite_party_phone = said_phones.other_side
    card.opposite_advocate_phone = said_phones.other_advocate
    card.opposite_advocate = other_side.their_advocate(view)
    card.case_type = _case_type(view)
    card.category = _matter(view)
    alleged = other_side.allegations(view)
    card.allegations = alleged.field
    if alleged.mixed_types and card.case_type.value is not None:
        card.case_type = card.case_type.model_copy(
            update={"status": FieldStatus.ambiguous, "note": other_side.MIXED_NOTE}
        )
    elif card.case_type.value is None and card.case_type.status is FieldStatus.missing:
        card.case_type = other_side.case_type_from(alleged)
    card.client_language = _client_language(view, words)
    card.court_name = _court(view)
    card.court_hall = _court_hall(view)
    card.case_number = _case_number(transcript)
    card.next_date = _next_date(transcript, today)
    fees, advance_words, loose_amounts = _fees(view, words)
    if "advance" in fees:
        card.advance_paise = fees["advance"]
    card.advance_status = advance.status(
        view, amount_words=advance_words, other_amount_words=loose_amounts
    )
    if "appearance" in fees:
        card.fee.appearance_fee_paise = fees["appearance"]
        card.fee.kind = Extracted[FeeKind](
            value=FeeKind.per_appearance,
            status=FieldStatus.ok,
            evidence=fees["appearance"].evidence,
        )
        # "Actually no, 1500 is only for the first appearance": not a fee for every hearing.
        if m := _FIRST_ONLY.search(view.latin):
            note = "You said this fee is only for the first appearance: check it."
            card.fee.kind = card.fee.kind.model_copy(
                update={"status": FieldStatus.ambiguous, "note": note}
            )
            card.fee.appearance_fee_paise = fees["appearance"].model_copy(
                update={
                    "status": FieldStatus.inferred,
                    "note": note,
                    "evidence": view.original_span(*m.span()),
                }
            )
    if "total" in fees:
        card.fee.total_paise = fees["total"]
        if "appearance" not in fees:
            card.fee.kind = Extracted[FeeKind](
                value=FeeKind.fixed,
                status=FieldStatus.inferred,
                evidence=fees["total"].evidence,
                note="A fee for the whole case: check it.",
            )
    return card
