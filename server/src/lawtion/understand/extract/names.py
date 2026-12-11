"""Reading a person's name out of what the lawyer said, for the payment and new-case cards.

A name is the words next to a cue ("from X", "client X", "X ne"); these helpers decide which
words can be part of one and map them back to the lawyer's own script. A name read this way
is always `inferred`: the lawyer checks it.
"""

import re
from collections.abc import Callable

from lawtion.domain.schemas import Extracted, FieldStatus
from lawtion.understand.normalise import AnalysisView

NAME_NOTE = "Name read from what you said: check it."

# Words that are never (part of) a name here, in the Latin view, lower case. Grouped by
# what they are, not by line seen: payment words, function words, honorifics, relatives.
NOT_NAME = set(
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
    vantu vandhu vandu
    pelans pelens balans google phone g net
    """.split()  # noqa: SIM905 (a word block reads better than 300 quoted strings)
)
HONORIFIC = {
    "ji", "jii", "sir", "saab", "sahab", "saahab", "saahib", "madam", "amma", "anna", "akka",
    "garu",
}  # fmt: skip
RELATIVE = {
    "wife", "husband", "son", "daughter", "brother", "sister", "father", "mother", "mom",
    "dad", "uncle", "aunt", "bhai", "bhaaii", "behen", "bahan", "beti", "betii", "beta",
    "betaa", "bete", "patni", "patnii", "pati", "maa", "papa", "manaivi", "makan", "makal",
    "tampi", "thambi", "annan", "appa", "kanavar", "kanavan", "purushan", "maamiyaar",
    "maamanaar", "thangachi", "thangai", "sasur", "saas", "devar", "bhabhi", "bhaabhii",
    "chacha", "chaachaa", "mama", "maamaa", "bachche", "bachcha", "bachchon", "bachchii",
    "child", "children", "kuzhandhai", "kulandhai",
}  # fmt: skip
TITLES = {"mr", "mrs", "ms", "dr", "shri", "smt", "sri", "thiru", "tirumati"}
TA_FROM = ("கிட்டயிருந்து", "கிட்டருந்து", "கிட்டே", "கிட்ட", "கிட்டை")
LATIN_FROM = ("kittairundhu", "kittairuntu", "kitte", "kitta", "kittai")


def clean(word: str) -> str:
    """Lower case, edge punctuation and a possessive off: "Dhanapal's," -> dhanapal."""
    return re.sub(r"['\u2019]s$", "", word.lower().strip('.,!?;:"()₹-/।')).strip("'\u2019")


def is_name_word(word: str) -> bool:
    bare = clean(word)
    return (
        bool(bare)
        and bare.replace("'", "").isalpha()  # D'Souza
        and not bare.endswith(("kku", "fees", "feesku"))  # Tamil "to/for": kesukku, feesku
        and not bare.startswith(("fee", "hpiis", "phiis", "court", "kort"))  # கோர்ட்ல, courtla
        and bare not in NOT_NAME
        and bare not in HONORIFIC
        and bare not in RELATIVE
    )


def strip_from(latin: str) -> int:
    """How many Latin letters at the end of a word are an attached "from" (isakkimuttukitta)."""
    bare = clean(latin)
    for suffix in LATIN_FROM:
        if bare.endswith(suffix) and len(bare) > len(suffix) + 2:
            return len(suffix)
    return 0


def name_from(view: AnalysisView, words: list[str], first: int, last: int) -> Extracted[str]:
    """The original words behind tokens first..last (inclusive), possessive and attached
    "from" taken off: "Dhanapal's" -> Dhanapal; இசக்கிமுத்துகிட்ட -> இசக்கிமுத்து."""
    tokens = view.tokens[first : last + 1]
    text = view.original[tokens[0].start : tokens[-1].end].strip(".,!?;:'\"()-।")
    text = re.sub(r"['\u2019]s$", "", text)
    for suffix in TA_FROM:
        if text.endswith(suffix) and len(text) > len(suffix) + 1:
            text = text[: -len(suffix)]
            break
    if strip_from(words[last]) and text.isascii():
        text = text[: -strip_from(words[last])].rstrip("-")
    return Extracted[str](value=text, status=FieldStatus.inferred, evidence=text, note=NAME_NOTE)


def run_back(words: list[str], end: int, is_name: Callable[[str], bool] = is_name_word) -> int:
    """First index of the run of name words that ends at `end` (at most 2 words: "X Y ne")."""
    start = end
    while start > 0 and end - start < 1 and is_name(words[start - 1]):
        if re.search(r"[.,!?;:।]$", words[start - 1]):
            break
        start -= 1
    return start
