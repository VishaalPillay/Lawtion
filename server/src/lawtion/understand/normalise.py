"""Stage 1 (§8.7): the Latin analysis view, and our own number, amount, phone and date
parsers. Deterministic, zero-key.

The transcript of record stays exactly what was heard. Rules, models and matching also see
a Latin reading of it, with an alignment map back to the original so evidence is shown in
the lawyer's own script. Nothing is translated.

The parsers are what turn words into values, for the rules AND for the LLM's spans (D47).
Hindi and Tamil money words ("dedh hazaar", "saade teen hazaar", ezhaayiram, "oru latsam")
are read for the LLM's spans and the payment card (`find_amounts(spoken=True)`).
Phone digits said in Hindi and Tamil are read too (`find_phones(spoken=True)`).
TODO(ta, hi): the date words of §8.7 (naalanniki, agle hafte, kal with a tense cue). Today
these read English and digits; anything else stays missing or ambiguous.
"""

import re
from dataclasses import dataclass
from datetime import date
from decimal import Decimal

from lawtion.extraction.dates import DateCandidate, find_dates
from lawtion.extraction.lexicon import MONTHS

# --- Transliteration --------------------------------------------------------------------


def _table(letters: str, latin: str) -> dict[str, str]:
    return dict(zip(letters, latin.split(), strict=True))


_TAMIL_CONSONANTS = _table(
    "கஙசஞடணதநபமயரலவழளறனஜஷஸஹ",
    "k ng s ny t n t n p m y r l v zh l r n j sh s h",
)
_TAMIL_VOWELS = _table("அஆஇஈஉஊஎஏஐஒஓஔ", "a aa i ii u uu e e ai o o au")
_TAMIL_SIGNS = _table("ாிீுூெேைொோௌ", "aa i ii u uu e e ai o o au")
_HINDI_CONSONANTS = _table(
    "कखगघङचछजझञटठडढणतथदधनपफबभमयरलवशषसहळ",
    "k kh g gh ng ch chh j jh ny t th d dh n t th d dh n p ph b bh m y r l v sh sh s h l",
)
_HINDI_NUKTA = {"क": "q", "ज": "z", "फ": "f", "ड": "r", "ढ": "rh"}
_HINDI_VOWELS = _table("अआइईउऊऋएऐओऔऑ", "a aa i ii u uu ri e ai o au o")
_HINDI_SIGNS = _table("ािीुूृेैोौॉ", "aa i ii u uu ri e ai o au o")
_CONSONANTS = _TAMIL_CONSONANTS | _HINDI_CONSONANTS
_VOWELS = _TAMIL_VOWELS | _HINDI_VOWELS
_SIGNS = _TAMIL_SIGNS | _HINDI_SIGNS
_VIRAMA = {"்", "्"}
_NASAL = {"ं": "n", "ँ": "n", "ः": "h", "ஃ": "h"}  # noqa: RUF001
_DIGITS = str.maketrans("௦௧௨௩௪௫௬௭௮௯०१२३४५६७८९", "01234567890123456789")


def transliterate(word: str) -> str:
    """Tamil and Devanagari letters -> Latin; everything else unchanged. Native digits
    become ASCII digits. Hindi drops the unwritten "a" at the end of a word."""
    out: list[str] = []
    pending_a = False  # a consonant's inherent vowel, until a sign or virama replaces it
    syllables = 0
    last_hindi = False
    previous = ""
    for ch in word.translate(_DIGITS):
        before, previous = previous, ch
        if ch == "़":  # nukta: modifies the consonant just written
            if out and before in _HINDI_NUKTA:
                out[-1] = _HINDI_NUKTA[before]
            continue
        if ch in _SIGNS:
            out.append(_SIGNS[ch])
            pending_a = False
            continue
        if ch in _VIRAMA:
            pending_a = False
            continue
        if pending_a:
            out.append("a")
            pending_a = False
        if ch in _CONSONANTS:
            out.append(_CONSONANTS[ch])
            pending_a = True
            last_hindi = ch in _HINDI_CONSONANTS
            syllables += 1
        elif ch in _VOWELS:
            out.append(_VOWELS[ch])
            syllables += 1
        else:
            out.append(_NASAL.get(ch, ch))
    if pending_a and not (last_hindi and syllables > 1):
        out.append("a")
    return "".join(out)


# --- The analysis view ------------------------------------------------------------------

_FILLERS = {"uh", "um", "umm", "uhh", "erm", "hmm", "ah"}


@dataclass(frozen=True)
class Token:
    start: int  # in the original
    end: int
    latin_start: int  # in the Latin view
    latin_end: int


@dataclass(frozen=True)
class AnalysisView:
    original: str
    latin: str
    tokens: tuple[Token, ...]

    def original_span(self, start: int, end: int) -> str:
        """The original words behind `latin[start:end]`, for evidence."""
        hit = [t for t in self.tokens if t.latin_start < end and start < t.latin_end]
        return self.original[hit[0].start : hit[-1].end] if hit else ""

    def said(self, span: str) -> bool:
        """Is `span` exactly in what was heard, in either view? Used on the LLM's spans:
        a near miss is not good enough for a number or a name."""
        wanted = " ".join(span.casefold().split()).strip(" .,;:")
        return bool(wanted) and any(
            wanted in " ".join(text.casefold().split()) for text in (self.original, self.latin)
        )


def analysis_view(transcript: str) -> AnalysisView:
    parts: list[str] = []
    tokens: list[Token] = []
    at = 0
    for m in re.finditer(r"\S+", transcript):
        word = m.group()
        if word.strip(".,!?").lower() in _FILLERS:
            continue
        latin = transliterate(word)
        tokens.append(Token(m.start(), m.end(), at, at + len(latin)))
        parts.append(latin)
        at += len(latin) + 1
    return AnalysisView(original=transcript, latin=" ".join(parts), tokens=tuple(tokens))


_TRAILING = re.compile(r"[.,!?;:।'\")\]]+$")


def latin_words(view: AnalysisView) -> list[str]:
    """The Latin view one word per token, with punctuation kept off the transliteration:
    "क्लाइंट," is "klaaint," here, but "klaainta," in `view.latin` (the trailing comma hides
    the word's end, so Hindi keeps its unwritten "a"). The card readers use this; the router
    keeps `view.latin`, which the intent model was trained on, until it is retrained (the
    fix moved 2 of 413 hold-out routings, 2026-12-11)."""
    out: list[str] = []
    for token in view.tokens:
        word = view.original[token.start : token.end]
        if (tail := _TRAILING.search(word)) and tail.start() > 0:
            out.append(transliterate(word[: tail.start()]) + tail.group())
        else:
            out.append(transliterate(word))
    return out


# --- Numbers and amounts ----------------------------------------------------------------

_ONES = [
    "zero",
    "one",
    "two",
    "three",
    "four",
    "five",
    "six",
    "seven",
    "eight",
    "nine",
    "ten",
    "eleven",
    "twelve",
    "thirteen",
    "fourteen",
    "fifteen",
    "sixteen",
    "seventeen",
    "eighteen",
    "nineteen",
]
_TENS = ["twenty", "thirty", "forty", "fifty", "sixty", "seventy", "eighty", "ninety"]
_WORD_VALUES = {w: i for i, w in enumerate(_ONES)} | {w: (i + 2) * 10 for i, w in enumerate(_TENS)}
_SCALES = {
    "thousand": 1_000,
    "k": 1_000,
    "lakh": 100_000,
    "lakhs": 100_000,
    "lac": 100_000,
    "lacs": 100_000,
    "crore": 10_000_000,
    "crores": 10_000_000,
}
_TOKEN = re.compile(r"\d+(?:,\d{2,3})*(?:\.\d+)?|[a-z]+|₹|/-|/|\+")
_NUMERIC = re.compile(r"\d[\d,.]*")
_CURRENCY_BEFORE = {"₹", "rs", "inr", "rupees"}
_CURRENCY_AFTER = {"rupees", "rupee", "rs", "/-"}
# A number right after one of these is a reference, not money.
_NOT_MONEY_AFTER = {"no", "number", "section", "item", "hall", "court", "pw", "dw", "cw", "us"}


def parse_number(words: list[str]) -> Decimal | None:
    """["two", "thousand", "five", "hundred"] -> 2500; ["1.5", "lakh"] -> 150000."""
    total = current = Decimal(0)
    plus = Decimal(0)  # Hindi "saade teen hazaar" 3,500; "sava" +1/4; "paune do hazaar" 1,750
    for i, word in enumerate(words):
        if word in _FRACTION_WORDS:
            plus = _FRACTION_WORDS[word]
        elif _NUMERIC.fullmatch(word.rstrip("&")):
            current += Decimal(word.rstrip("&").replace(",", "").rstrip("."))
        elif word in _WORD_VALUES:
            current += _WORD_VALUES[word]
        elif word == "half":
            current += Decimal("0.5")
        elif word == "and" or (word in {"a", "an"} and words[i + 1 : i + 2] == ["half"]):
            continue
        elif word in {"a", "an"}:
            current = current or Decimal(1)  # "a thousand"; "half a lakh" keeps its half
        elif word == "hundred":
            current = ((current or Decimal(1)) + plus) * 100
            plus = Decimal(0)
        elif word in _SCALES:
            current = (current or Decimal(1)) + plus
            total += current * _SCALES[word]
            current, plus = Decimal(0), Decimal(0)
        else:
            return None
    return total + current


def _is_number(word: str) -> bool:
    return bool(_NUMERIC.fullmatch(word.rstrip("&"))) or word in _WORD_VALUES or word == "half"


# Hindi and Tamil money words, read in the Latin view (and as typed in Hinglish and
# Tanglish). Each word becomes ONE English word or figure, so token offsets don't move.
# "Weak" words ("do", "saath", "oru", "aaru") are ordinary words too, so they count only
# with a scale word right after them: "do laakh", "saath hazaar", "oru latsam".
_SPOKEN_SCALES = {
    **dict.fromkeys(("hazaar", "hazar", "hajaar", "hajar", "hazzar", "haajar"), "thousand"),
    **dict.fromkeys(("laakh", "lakh", "lac", "lakhs"), "lakh"),
    **dict.fromkeys(("karor", "karod", "karoda", "crore"), "crore"),
    "sau": "hundred",
    **dict.fromkeys(("aayiram", "ayiram", "aayram"), "thousand"),
    **dict.fromkeys(("nuuru", "nooru", "nuru"), "hundred"),
    **dict.fromkeys(("latsam", "latcham", "laksham", "lacham", "latsham"), "lakh"),
}
_SPOKEN_CURRENCY = {
    "rupaye", "rupae", "rupaiye", "rupaiya", "rupiya", "rupay", "ruupaay",
    "ruupaai", "rubaay", "rooba", "ruba", "rubai", "roobai", "rupaa", "ruupaa",
}  # fmt: skip
_WEAK_VALUES = {
    # Hindi
    **dict.fromkeys(("ek",), "1"),
    **dict.fromkeys(("do",), "2"),
    **dict.fromkeys(("tiin", "teen"), "3"),
    **dict.fromkeys(("chaar", "char"), "4"),
    **dict.fromkeys(("paanch", "panch"), "5"),
    **dict.fromkeys(("chhah", "chhe", "chah", "chhai"), "6"),
    **dict.fromkeys(("saat",), "7"),
    **dict.fromkeys(("aath", "aat"), "8"),
    **dict.fromkeys(("nau",), "9"),
    **dict.fromkeys(("das",), "10"),
    **dict.fromkeys(("gyaarah", "gyarah"), "11"),
    **dict.fromkeys(("baarah", "barah"), "12"),
    **dict.fromkeys(("terah",), "13"),
    **dict.fromkeys(("chaudah", "chaudaa"), "14"),
    **dict.fromkeys(("pandrah", "pandra"), "15"),
    **dict.fromkeys(("solah", "sola"), "16"),
    **dict.fromkeys(("satrah", "satra"), "17"),
    **dict.fromkeys(("athaarah", "atharah", "athara"), "18"),
    **dict.fromkeys(("biis", "bees", "bis"), "20"),
    **dict.fromkeys(("pachchiis", "pachchis", "pachees", "pachis"), "25"),
    **dict.fromkeys(("tiis", "tees"), "30"),
    **dict.fromkeys(("paintiis", "paintis"), "35"),
    **dict.fromkeys(("chaaliis", "chaalis", "chalis", "chaalees", "chalees"), "40"),
    **dict.fromkeys(("pachaas", "pachas"), "50"),
    **dict.fromkeys(("saath",), "60"),
    **dict.fromkeys(("sattar",), "70"),
    **dict.fromkeys(("assii", "assi"), "80"),
    **dict.fromkeys(("nabbe",), "90"),
    **dict.fromkeys(("derh", "dedh"), "1.5"),
    **dict.fromkeys(("dhaaii", "dhaai", "dhai", "dhaii", "adhai"), "2.5"),
    **dict.fromkeys(("saarhe", "saadhe", "sadhe", "saade", "sade"), "saade"),
    **dict.fromkeys(("savaa", "sava", "sawa", "savva"), "sava"),
    **dict.fromkeys(("paune", "pone", "paone"), "paune"),
    # Tamil
    **dict.fromkeys(("oru", "onnu", "onru"), "1"),
    **dict.fromkeys(("rendu", "randu", "irandu", "irantu", "rentu"), "2"),
    **dict.fromkeys(("muunu", "moonu", "muunru", "moonru"), "3"),
    **dict.fromkeys(("naalu", "nalu"), "4"),
    **dict.fromkeys(("anju", "ainthu", "aintu", "ainju"), "5"),
    **dict.fromkeys(("aaru",), "6"),
    **dict.fromkeys(("ezhu", "elu"), "7"),
    **dict.fromkeys(("ettu",), "8"),
    **dict.fromkeys(("ombodhu", "onbadhu", "onpatu", "onpathu"), "9"),
    **dict.fromkeys(("pathu", "pattu"), "10"),
    **dict.fromkeys(
        ("pathinaindhu", "pathinainthu", "patinaintu", "pathinanju", "padinanju"), "15"
    ),
    **dict.fromkeys(("patinonnu", "pathinonnu"), "11"),
    **dict.fromkeys(("pannendu", "pannirantu", "pannirendu"), "12"),
    **dict.fromkeys(("irupathu", "irupatu", "irubadhu", "irubathu", "irupadhu"), "20"),
    **dict.fromkeys(("muppathu", "muppatu", "muppadhu"), "30"),
    **dict.fromkeys(("naarpathu", "naarpatu", "naarpadhu"), "40"),
    **dict.fromkeys(("arubathu", "arupatu", "arubadhu"), "60"),
    **dict.fromkeys(("ezhubathu", "elupatu", "ezhubadhu"), "70"),
    **dict.fromkeys(("enbathu", "enpatu", "enbadhu"), "80"),
    **dict.fromkeys(("aimbathu", "aimpatu", "aimpathu", "ainbadhu", "aimbadhu", "ambathu"), "50"),
}
_TA_THOUSAND = {"aayiram", "ayiram", "aayram"}
# Tamil number words end in -u ("pathinettu", "tonnooru"): one before aayiram that we can't
# read means the amount can't be read either.
_UNREAD_TA_NUMBER = re.compile(r"[a-z]+(?:u|hu|du|tu)")
_FRACTION_WORDS = {"saade": Decimal("0.5"), "sava": Decimal("0.25"), "paune": Decimal("-0.25")}
# Tamil says thousands and hundreds as one word: ஏழாயிரம் (ezhaayiram) 7000, ஐநூறு 500.
# Keys are spelling-folded (`_fold`): doubled letters collapsed, th/dh/zh -> t/d/l.
_TA_COMPOUNDS = {
    **dict.fromkeys(("irantayiram", "irandayiram", "rendayiram", "rentayiram", "randayiram"), 2000),
    **dict.fromkeys(("muvayiram", "munrayiram", "mundrayiram"), 3000),
    **dict.fromkeys(("nalayiram", "nankayiram"), 4000),
    **dict.fromkeys(("aiyayiram", "ayayiram", "aintayiram", "anjayiram", "ainjayiram"), 5000),
    **dict.fromkeys(("arayiram",), 6000),
    **dict.fromkeys(("elayiram",), 7000),
    **dict.fromkeys(("etayiram",), 8000),
    **dict.fromkeys(("onpatayiram", "onbatayiram", "ombatayiram"), 9000),
    **dict.fromkeys(("patayiram",), 10000),
    **dict.fromkeys(
        ("patinaintayiram", "padinaintayiram", "patinanjayiram", "patinanysayiram"), 15000
    ),
    **dict.fromkeys(("irupatayiram", "irubatayiram"), 20000),
    **dict.fromkeys(
        ("irupataintayiram", "irubataintayiram", "irupatanysayiram", "irupatanjayiram"), 25000
    ),
    **dict.fromkeys(("mupatayiram", "mubatayiram"), 30000),
    **dict.fromkeys(("narpatayiram", "narbatayiram"), 40000),
    **dict.fromkeys(("aimpatayiram", "aimbatayiram"), 50000),
    **dict.fromkeys(("irunuru",), 200),
    **dict.fromkeys(("munuru",), 300),
    **dict.fromkeys(("nanuru",), 400),
    **dict.fromkeys(("ainuru",), 500),
    **dict.fromkeys(("arunuru",), 600),
    **dict.fromkeys(("elunuru",), 700),
    **dict.fromkeys(("anjunuru", "aynuru"), 500),
    **dict.fromkeys(("enuru", "etunuru"), 800),
    **dict.fromkeys(("tolayiram",), 900),
}


def _fold(word: str) -> str:
    word = word.replace("zh", "l").replace("th", "t").replace("dh", "d")
    return re.sub(r"(.)\1+", r"\1", word)


def _ta_compound(word: str) -> str | None:
    """ஏழாயிரம் -> "7000". The "and" form (ரெண்டாயிரத்து ஐநூறு, 2,500) ends in "&" so the
    hundreds after it join the same amount."""
    key = _fold(word).replace("noru", "nuru")  # ettunooru, ettunuuru
    joined = key.endswith("ayiratu")
    if joined:
        key = key[: -len("ayiratu")] + "ayiram"
    value = _TA_COMPOUNDS.get(key) or (1000 if joined and key == "ayiram" else None)
    return None if value is None else f"{value}&" if joined else str(value)


def _bare(word: str, table: dict[str, str] | set[str]) -> str:
    """The word as the table spells it. The Latin view keeps Hindi's unwritten "a" on a
    word followed by punctuation ("हज़ार।" reads "hazaara"), so that ending is tried
    without it."""
    if word not in table and word.endswith("a") and len(word) > 3 and word[:-1] in table:
        return word[:-1]
    return word


def _english_words(words: list[str]) -> list[str]:
    """Hindi and Tamil money words as the English the parser reads, one word for one."""
    words = [_bare(_bare(w, _SPOKEN_SCALES), _SPOKEN_CURRENCY) for w in words]
    out = list(words)
    for i, word in enumerate(words):
        # "pathinettu aayiram" with a number word we don't know: not "1,000". Left unread.
        unread = i and words[i - 1] not in _WEAK_VALUES
        if word in _TA_THOUSAND and unread and _UNREAD_TA_NUMBER.fullmatch(words[i - 1]):
            continue
        if word in _SPOKEN_SCALES:
            out[i] = _SPOKEN_SCALES[word]
        elif word in _SPOKEN_CURRENCY:
            out[i] = "rupees"
        elif (whole := _ta_compound(word)) is not None:
            out[i] = whole
    scale = {"hundred", *_SCALES}
    for i in reversed(range(len(words))):  # right to left: "saade teen hazaar"
        after = out[i + 1] if i + 1 < len(out) else ""
        value = _WEAK_VALUES.get(words[i])
        if not value:
            continue
        fraction = value in _FRACTION_WORDS  # "saade" needs a number after it, the rest a scale
        if (fraction and _is_number(after)) or (not fraction and after in scale):
            out[i] = value
    return out


def _number_runs(words: list[str]) -> list[tuple[int, int]]:
    """Index ranges [i, j) of consecutive tokens that read as one number."""
    scale = {"hundred", *_SCALES}
    runs: list[tuple[int, int]] = []
    i = 0
    while i < len(words):
        follows = words[i + 1] if i + 1 < len(words) else ""
        starts = (
            _is_number(words[i])
            or words[i] in scale - {"k"}
            or (words[i] in _FRACTION_WORDS and _is_number(follows))
        )
        if not (starts or (words[i] in {"a", "an"} and (follows in scale or follows == "half"))):
            i += 1
            continue
        j = i + 1
        while j < len(words):
            word, after = words[j], words[j + 1] if j + 1 < len(words) else ""
            joins = (
                word in scale
                or word in _WORD_VALUES
                or word == "half"
                # "saade 3 hazaar"; "2 lakh 50 thousand" (one amount, not two)
                or (_NUMERIC.fullmatch(word) and words[j - 1] in _FRACTION_WORDS)
                or (_NUMERIC.fullmatch(word) and words[j - 1].endswith("&"))
                or (_NUMERIC.fullmatch(word) and words[j - 1] in scale and after in scale)
                # "two thousand and fifty", "one and a half"; not "500 and five days later"
                or (word == "and" and words[j - 1] in scale and after in _WORD_VALUES)
                or (word == "and" and words[j + 1 : j + 3] == ["a", "half"])
                or (word in {"a", "an"} and after == "half")
                or (word in {"a", "an"} and words[j - 1] == "half" and after in scale)
            )
            if not joins:
                break
            j += 1
        runs.append((i, j))
        i = j
    return runs


@dataclass(frozen=True)
class Amount:
    paise: int
    start: int  # in the text searched
    end: int
    cued: bool  # said with ₹ or "rupees"


def find_amounts(text: str, *, spoken: bool = False) -> list[Amount]:
    """Numbers that read as money: said with ₹ or rupees, or large enough and not a date,
    year, case number, section or phone number. Whether money changed hands is the
    router's job, not this one's.

    `spoken` also reads the Hindi and Tamil money words ("pandrah hazaar", ezhaayiram).
    Off for the router: the intent model was trained on the English-only reading, and
    switching it changed 8 of 1,200 held-out routings, 5 for the worse (2026-12-11).
    Turn it on there when the model is retrained."""
    tokens = list(_TOKEN.finditer(text.lower()))
    words = [t.group() for t in tokens]
    if spoken:
        words = _english_words(words)
    found: list[Amount] = []
    for i, j in _number_runs(words):
        value = parse_number(words[i:j])
        if value is None or value <= 0:
            continue
        before = words[i - 1] if i else ""
        after = words[j] if j < len(words) else ""
        cued = before in _CURRENCY_BEFORE or after in _CURRENCY_AFTER
        scaled = any(w in _SCALES or w == "hundred" for w in words[i:j])
        if not cued:
            digits = words[i].replace(",", "").split(".")[0]
            ordinal = after in {"st", "nd", "rd", "th"}
            dated = after in MONTHS or before in MONTHS
            reference = before in _NOT_MONEY_AFTER or before == "/" or after == "/"
            case_year = after == "of" and words[j + 1 : j + 2] and words[j + 1].startswith("20")
            year = "," not in words[i] and j - i == 1 and 2015 <= value <= 2035
            phone = len(digits) >= 8 and not scaled
            if ordinal or dated or reference or case_year or year or phone:
                continue
            if value < 100 and not scaled:
                continue
        end = tokens[j - 1].end()
        found.append(Amount(int(value * 100), tokens[i].start(), end, cued))
    return found


def parse_amount(span: str) -> int | None:
    """Paise from words already known to name an amount (the LLM's span). None unless the
    span holds exactly one number."""
    tokens = list(_TOKEN.finditer(analysis_view(span).latin.lower()))
    words = _english_words([t.group() for t in tokens])
    runs = _number_runs(words)
    if len(runs) != 1:
        return None
    i, j = runs[0]
    value = parse_number(words[i:j])
    return int(value * 100) if value and value > 0 else None


# --- Phone numbers ----------------------------------------------------------------------

_DIGIT_WORDS = {w: str(i) for i, w in enumerate(_ONES[:10])} | {"oh": "0"}
# Digits said in Hindi and Tamil, as the Latin view writes them. Most are ordinary words
# too ("do", "ek", "aaru"), so only a run of 8 or more digits counts as a phone number.
_SPOKEN_DIGIT_WORDS = {
    # Hindi
    **dict.fromkeys(("shuuny", "shunya", "shuunya", "shuny", "shoonya", "sifar", "sunya"), "0"),
    **dict.fromkeys(("ek",), "1"),
    **dict.fromkeys(("do",), "2"),
    **dict.fromkeys(("tiin", "teen"), "3"),
    **dict.fromkeys(("chaar", "char"), "4"),
    **dict.fromkeys(("paanch", "panch"), "5"),
    **dict.fromkeys(("chhah", "chhe", "chah", "chhai", "chhaha"), "6"),
    **dict.fromkeys(("saat",), "7"),
    **dict.fromkeys(("aath", "aat"), "8"),
    **dict.fromkeys(("nau",), "9"),
    # Tamil
    **dict.fromkeys(("puujyam", "poojyam", "pujyam", "suunyam", "sunyam", "suuniyam"), "0"),
    **dict.fromkeys(("onnu", "onru", "ondru"), "1"),
    **dict.fromkeys(("rendu", "randu", "irandu", "irantu", "rentu"), "2"),
    **dict.fromkeys(("muunu", "moonu", "muunru", "moonru"), "3"),
    **dict.fromkeys(("naalu", "nalu", "naanku", "naangu"), "4"),
    **dict.fromkeys(("anju", "ainthu", "aintu", "ainju"), "5"),
    **dict.fromkeys(("aaru",), "6"),
    **dict.fromkeys(("ezhu", "elu"), "7"),
    **dict.fromkeys(("ettu",), "8"),
    **dict.fromkeys(("ombodhu", "onbadhu", "onpatu", "onpathu"), "9"),
}
_REPEATS = {"double": 2, "triple": 3}


def _spoken_digit(word: str) -> str | None:
    """A Hindi or Tamil digit word. The Latin view keeps Hindi's unwritten "a" on a word
    followed by punctuation ("एक," reads "eka,"), so that ending is tried without it."""
    if word in _SPOKEN_DIGIT_WORDS:
        return _SPOKEN_DIGIT_WORDS[word]
    if word.endswith("a") and len(word) > 2:
        return _SPOKEN_DIGIT_WORDS.get(word[:-1])
    return None


@dataclass(frozen=True)
class Phone:
    number: str | None  # E.164, or None: it isn't a 10-digit Indian mobile number
    start: int
    end: int


def _mobile(digits: str) -> str | None:
    for prefix in ("91", "0"):
        if len(digits) == 10 + len(prefix) and digits.startswith(prefix):
            digits = digits[len(prefix) :]
    return f"+91{digits}" if re.fullmatch(r"[6-9]\d{9}", digits) else None


def find_phones(text: str, *, spoken: bool = False) -> list[Phone]:
    """Runs of at least 8 spoken or written digits, including "double nine" and "oh".

    `spoken` also reads digits said in Hindi and Tamil ("nau aath shuuny…", "onpatu ettu
    puujyam…"). Off for the router, whose intent model was trained without it (as for
    `find_amounts`); on for the card readers and the LLM's spans."""
    tokens = list(_TOKEN.finditer(text.lower()))
    found: list[Phone] = []
    digits, start, end, repeat = "", 0, 0, 1

    def close() -> None:
        nonlocal digits, repeat
        if len(digits) >= 8:
            found.append(Phone(_mobile(digits), start, end))
        digits, repeat = "", 1

    for token in tokens:
        word = token.group()
        if word == "+":
            continue
        if word in _REPEATS:
            repeat = _REPEATS[word]
            continue
        piece = word if word.isdigit() else _DIGIT_WORDS.get(word)
        if piece is None and spoken:
            piece = _spoken_digit(word)
        if piece is None:
            close()
            continue
        if not digits:
            start = token.start()
        digits += piece[0] * repeat + piece[1:]
        end, repeat = token.end(), 1
    close()
    return found


def parse_phone(span: str) -> str | None:
    found = find_phones(analysis_view(span).latin, spoken=True)
    return found[0].number if len(found) == 1 else None


# --- Dates ------------------------------------------------------------------------------


def parse_date(span: str, today: date) -> DateCandidate | None:
    """The one date a span names, read by the same grammar as the rules (DD/MM always).
    None when it names no date, or more than one."""
    for text in (span, analysis_view(span).latin, f"on {span}"):
        found = find_dates(text, today)
        if found:
            return found[0] if len({c.value for c in found}) == 1 else None
    return None
