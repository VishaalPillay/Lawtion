"""Stage 1 (§8.7): the Latin analysis view, and our own number, amount, phone and date
parsers. Deterministic, zero-key.

The transcript of record stays exactly what was heard. Rules, models and matching also see
a Latin reading of it, with an alignment map back to the original so evidence is shown in
the lawyer's own script. Nothing is translated.

The parsers are what turn words into values, for the rules AND for the LLM's spans (D47).
TODO(ta, hi): number words (rendu aayiram, dedh lakh, saade), digit words for phones, and
the date words of §8.7 (naalanniki, agle hafte, kal with a tense cue). Today these read
English and digits; anything else stays missing or ambiguous.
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
    for i, word in enumerate(words):
        if _NUMERIC.fullmatch(word):
            current += Decimal(word.replace(",", "").rstrip("."))
        elif word in _WORD_VALUES:
            current += _WORD_VALUES[word]
        elif word == "half":
            current += Decimal("0.5")
        elif word == "and" or (word in {"a", "an"} and words[i + 1 : i + 2] == ["half"]):
            continue
        elif word in {"a", "an"}:
            current = current or Decimal(1)  # "a thousand"; "half a lakh" keeps its half
        elif word == "hundred":
            current = (current or Decimal(1)) * 100
        elif word in _SCALES:
            total += (current or Decimal(1)) * _SCALES[word]
            current = Decimal(0)
        else:
            return None
    return total + current


def _is_number(word: str) -> bool:
    return bool(_NUMERIC.fullmatch(word)) or word in _WORD_VALUES or word == "half"


def _number_runs(tokens: list[re.Match[str]]) -> list[tuple[int, int]]:
    """Index ranges [i, j) of consecutive tokens that read as one number."""
    words = [t.group() for t in tokens]
    scale = {"hundred", *_SCALES}
    runs: list[tuple[int, int]] = []
    i = 0
    while i < len(words):
        follows = words[i + 1] if i + 1 < len(words) else ""
        starts = _is_number(words[i]) or words[i] in scale - {"k"}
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


def find_amounts(text: str) -> list[Amount]:
    """Numbers that read as money: said with ₹ or rupees, or large enough and not a date,
    year, case number, section or phone number. Whether money changed hands is the
    router's job, not this one's."""
    tokens = list(_TOKEN.finditer(text.lower()))
    words = [t.group() for t in tokens]
    found: list[Amount] = []
    for i, j in _number_runs(tokens):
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
    runs = _number_runs(tokens)
    if len(runs) != 1:
        return None
    i, j = runs[0]
    value = parse_number([t.group() for t in tokens[i:j]])
    return int(value * 100) if value and value > 0 else None


# --- Phone numbers ----------------------------------------------------------------------

_DIGIT_WORDS = {w: str(i) for i, w in enumerate(_ONES[:10])} | {"oh": "0"}
_REPEATS = {"double": 2, "triple": 3}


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


def find_phones(text: str) -> list[Phone]:
    """Runs of at least 8 spoken or written digits, including "double nine" and "oh"."""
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
    found = find_phones(analysis_view(span).latin)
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
