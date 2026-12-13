"""Stage 2 (§8.1): which of the four things was meant. Rule cues, plus a slot for the
trained intent model.

## Dropping in the trained model (no engine change)

1. Make examples as (`model_input(analysis_view(transcript))`, label), labels from `LABELS`.
   Training and runtime must see exactly the same text.
2. `lawtion.extraction.classifier.train("intent", examples, LABELS)`: the same plain-Python
   logistic regression, on the same `classifier.features`, as the outcome and owner models.
3. Save `model.to_json(meta)` as `extraction/models/intent.json`.

The file is `{"name", "classes": [labels], "bias": [one float per class],
"weights": {feature: [one float per class]}, "meta": {}}`. `load_intent_model()` picks it up
at start-up and `route()` uses it through `IntentClassifier.predict_proba`; any other model
only has to implement that method. A file with the wrong labels is ignored, with a warning.

Until the file exists, the temporary rules of D50 decide.
"""

import re
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date
from typing import Protocol
from uuid import UUID

import structlog

from lawtion.domain.schemas import Intent, QueryType, UnderstandSource
from lawtion.extraction import classifier
from lawtion.extraction.dates import find_dates
from lawtion.extraction.lexicon import NEXT_DATE_CUES, OUTCOME_PATTERNS
from lawtion.understand.normalise import AnalysisView, find_amounts, find_phones

log = structlog.get_logger()

OTHER = "other"
LABELS = ("new_case", "hearing_update", "payment", "question", OTHER)
DRAFT_INTENTS = (Intent.hearing_update, Intent.payment, Intent.new_case)

PAYMENT_ALSO = "A payment was also mentioned: record it separately."


class IntentClassifier(Protocol):
    def predict_proba(self, text: str) -> dict[str, float]:
        """Probability of each of `LABELS` for `model_input(view)`. Sums to 1."""
        ...


@dataclass(frozen=True)
class LinearIntentClassifier:
    model: classifier.LinearModel

    def predict_proba(self, text: str) -> dict[str, float]:
        return self.model.proba(text)


def load_intent_model() -> IntentClassifier | None:
    model = classifier.load("intent")
    if model is None:
        return None
    if set(model.classes) != set(LABELS):
        log.warning("intent_model_ignored", reason="labels differ", labels=model.classes)
        return None
    return LinearIntentClassifier(model)


@dataclass(frozen=True)
class Thresholds:
    """When the model counts as sure (§8.1). Set from the environment."""

    sure_p: float = 0.85
    sure_margin: float = 0.30
    accept_p: float = 0.60  # with no AI to ask


# --- Cues -------------------------------------------------------------------------------

_I = re.IGNORECASE
_OUTCOME = re.compile(
    "|".join(p for _, patterns in OUTCOME_PATTERNS for p in patterns) + r"|otthivai|vaaydaa?", _I
)
_NEXT_DATE = re.compile("|".join(NEXT_DATE_CUES), _I)
_NEW_CASE = re.compile(
    r"\bnew\s+(?:case|client|matter)\b|\bpu(?:dhu|thu)\s+(?:case|client)\b|"
    r"\bna(?:ya|yaa)\s+(?:case|client|maamla)\b",
    _I,
)
_INTAKE_WORD = re.compile(r"\bvakalat\w*|\bfile\s+a\s+(?:new\s+)?case\b", _I)
_MONEY = re.compile(
    r"\b(?:paid|received|gave|given|collected|advance|rupees?|rs|kuduth\w*|koduth\w*|diya|diye)\b"
    r"|₹|\b(?:by|through|via)\s+(?:upi|g\s?pay|cash|cheque)\b",
    _I,
)
# Someone must do something: a hearing's task or direction, whatever amount it names.
_DUTY = re.compile(
    r"\b(?:client|opposite\s+(?:party|side)|other\s+side|respondent|petitioner|plaintiff|"
    r"defendant|accused|i)\s+(?:(?:has|have|had|needs?|is|was|am)\s+)?"
    r"(?:(?:directed|asked|ordered)\s+)?to\s+"
    r"(?:bring|file|produce|pay|submit|appear|give|get|collect|prepare|serve)\b",
    _I,
)
_RECEIVED = re.compile(r"\b(?:paid|received|gave|collected|kuduth\w*|koduth\w*|diya|diye)\b", _I)
_TO_PAY = re.compile(r"\bto\s+pay\b", _I)  # a duty or a direction, not money received
# TODO(ta, hi): more question words, and those said at the end ("... eppo?", "... kab hai?").
_WH = re.compile(
    r"^(?:what|when|who|whom|whose|which|where|why|how|tell\s+me|show\s+me|list|enna|eppo|"
    r"yaar|evvalavu|kyaa?|kab|kaun|kita?n\w*)\b",
    _I,
)
# "Did Murugan pay?" is a question; "Did cross examination, posted to 3rd" is an update.
_AUX = re.compile(r"^(?:did|does|do|is|are|am|any|can|could|should|shall|will|has|have)\b", _I)
_AUX_SUBJECT = re.compile(
    r"^(?:did|does|do|is|are|am|can|could|should|shall|will|has|have)\s+"
    r"(?:i|we|my|our|the|there|any|anyone|he|she|they|it|you)\b",
    _I,
)
# Something is asked, wherever the words are said. `Cues.question` above reads only the start
# of the line and is a model input (§8.8); this one is for routing alone. A false hit only
# leaves the model to decide, so it can be generous.
_ASKS = re.compile(
    r"^\W*(?:(?:right|so|okay|ok|um|uh|hey|sir|bhai|basically|actually|sunna|ek\s+second)\b\W*)*"
    r"(?:what|when|who|whom|whose|which|where|why|how|tell\s+me|show\s+me|list|did|does|do|is|are"
    r"|am|was|were|any|can|could|should|shall|will|would|has|have)\b"
    r"|\b(?:what\s+(?:date|is|was|about)|which\s+date|when(?:\s+is|'s)|tell\s+me"
    r"|check\s+(?:if|whether)|(?:date|status|hearing)\s+please|please\s+(?:tell|check|say|show)"
    # Hinglish
    r"|kyaa?|kia|kab|kaun|kon|kis|kita?n[aei]\w*|kyu+n|kahaa?n?|kaise|bata\s?(?:o|iye|do)"
    # Tanglish
    r"|ep+(?:o+|a|odhu)|y?enna|yaar\w*|evvalavu|evl?[ao]|enga|eppadi|sol+u(?:nga)?"
    r"|(?:aach|aayiduch|vandh?uch|irukk|aagum|podalaam|pannalaam)aa?)\b",
    _I,
)
_ASKS_NATIVE = re.compile(  # what the Latin view spells differently, and Tamil's "-ஆ"
    "कहाँ|क्यों|बताओ|बताइ|(?:ச்சா|ததா|ருக்கா|குமா|லாமா|ங்களா|டுமா)(?=[\\s.!,]|$)"
)


def _asks(view: AnalysisView) -> bool:
    return (
        "?" in view.original
        or bool(_ASKS.search(view.latin))
        or bool(_ASKS_NATIVE.search(view.original))
    )


def _says_a_date(view: AnalysisView) -> bool:
    anyway = date(2000, 1, 1)  # only whether a date was said, not which
    return any(find_dates(text, anyway) for text in (view.original, view.latin))


def _reports_a_date(view: AnalysisView) -> bool:
    """A date is stated and nothing is asked: "the next date is changed to 1 January"."""
    return _says_a_date(view) and not _asks(view)


# A client being taken on, told as a story with no "new case" in it. For routing only: the
# intent model's "new case" input stays as it was trained.
_INTRODUCES = re.compile(
    r"\b(?:my|our)\s+client(?:'s\s+name)?\s+is\b"
    r"|\b[A-Z][a-z]+\s+is\s+(?:my|our)\s+client\b"  # "Murugan is my client"
    # "My client Sanjay was attacked by…", "my client Kavitha wants to sue…"
    r"|\b(?:my|our)\s+client\s+\w+(?:\s+\w+)?\s+(?:was|has\s+been|wants|came|got)\b"
    r"|\bi(?:'ve|\s+have)\s+taken\s+(?:up\s+)?(?:this|the|a)\s+(?:case|matter)\b"
    r"|\b(?:come|came)\s+to\s+(?:me|my\s+(?:office|chamber))\s+(?:for|with|about|wanting)\b"
    r"|\bmeraa?\s+(?:client|klaaint)\s+hai\b"
    r"|\b(?:en|enga)\s+(?:client|kilaiyant)\b|\b(?:client|kilaiyant)\s+(?:vandhu|vantu)\b",
    _I,
)
# Not "advance" or "fee" alone: a payment says those too.
_OTHER_SIDE_OR_TERMS = re.compile(
    r"\b(?:versus|vs|opposing\s+party|opposite\s+party|other\s+side|khilaa?(?:ph|f)|mela"
    r"|etir\s+tarappu|vipakshii|against(?!\s+the\s+(?:balance|fee|amount|dues))"
    r"|per\s+(?:court\s+)?(?:appearance|hearing)|appearance\s+fee)\b",
    _I,
)


@dataclass(frozen=True)
class Cues:
    question: bool
    outcome: bool
    next_date_words: bool
    duty: bool
    new_case: bool
    intake_word: bool
    money: bool
    received: bool
    amount: bool


def find_cues(view: AnalysisView) -> Cues:
    texts = (view.original, view.latin)

    def has(pattern: re.Pattern[str]) -> bool:
        return any(pattern.search(t) for t in texts)

    lead = view.latin.lstrip(" \"'")
    outcome = has(_OUTCOME)
    question = bool(
        _WH.match(lead) or _AUX_SUBJECT.match(lead) or (_AUX.match(lead) and not outcome)
    )
    return Cues(
        question=question,
        outcome=outcome,
        next_date_words=has(_NEXT_DATE),
        duty=has(_DUTY),
        new_case=has(_NEW_CASE),
        intake_word=has(_INTAKE_WORD),
        money=bool(_MONEY.search(_TO_PAY.sub(" ", view.latin))),
        received=has(_RECEIVED),
        amount=bool(find_amounts(view.latin)),
    )


def rule_candidates(cues: Cues) -> list[Intent]:
    """The temporary rules (D50). One entry: a clear cue. Several: they conflict."""
    if cues.question:  # a leading question word means a question
        return [Intent.question]
    if cues.new_case:  # intake may mention a next date or an advance, not an outcome
        return [Intent.hearing_update, Intent.new_case] if cues.outcome else [Intent.new_case]
    if cues.outcome or cues.next_date_words or cues.duty:  # these outrank money cues
        return [Intent.hearing_update]
    if cues.intake_word:
        return [Intent.new_case]
    if cues.money and cues.amount:  # a payment needs both
        return [Intent.payment]
    return []


def model_input(view: AnalysisView) -> str:
    """The text the intent model reads: the Latin view plus a marker per cue (§8.8)."""
    cues = find_cues(view)
    marks = {
        "xhasamountx": cues.amount,
        "xhasdatex": bool(find_dates(view.latin, date(2000, 1, 1))),
        "xhasphonex": bool(find_phones(view.latin)),
        "xquestionx": cues.question,
        "xnewcasex": cues.new_case or cues.intake_word,
    }
    return " ".join([view.latin, *(m for m, on in marks.items() if on), length_mark(view.latin)])


def length_mark(text: str) -> str:
    """How many words, in five bands: "next date" (a fragment) reads differently from a
    sentence that happens to contain it. Both trained models depend on it (§8.8).
    Letters only: the classifier turns digits into one number token, so "xlen1x" and
    "xlen2x" would be the same feature."""
    n = len(text.split())
    band = (
        "one" if n <= 1 else "two" if n == 2 else "three" if n == 3 else "few" if n <= 6 else "many"
    )
    return f"xlen{band}x"


# --- Decision ---------------------------------------------------------------------------


@dataclass(frozen=True)
class Route:
    intent: Intent  # `unclear` when not decided
    sure: bool
    confidence: float
    source: UnderstandSource
    candidates: tuple[Intent, ...]  # what rules and model suggest; an LLM must agree
    buttons: tuple[Intent, ...]  # the two to offer if it stays unclear
    flags: tuple[str, ...] = ()


def _asks_for_advice(view: AnalysisView) -> bool:
    from lawtion.understand.extract.question import query_type  # it imports this module

    return query_type(view) is QueryType.advice


def buttons_for(
    candidates: Sequence[Intent], *, amount: bool, case_id: UUID | None
) -> tuple[Intent, ...]:
    """Two draft intents to ask between (a question is answered, never offered)."""
    likely = (
        (Intent.hearing_update, Intent.payment)
        if amount or case_id
        else (Intent.hearing_update, Intent.new_case)
    )
    ordered = [*(c for c in candidates if c in DRAFT_INTENTS), *likely]
    return tuple(dict.fromkeys(ordered))[:2]


def _takes_on_a_client(view: AnalysisView, cues: Cues) -> bool:
    """Someone introduced as a client, with the other side or the terms, and nothing of a
    hearing and nothing asked."""
    return bool(
        _INTRODUCES.search(view.latin)
        and _OTHER_SIDE_OR_TERMS.search(view.latin)
        and not (cues.outcome or cues.duty or cues.question or "?" in view.original)
        and not _says_a_date(view)
    )


def route(
    view: AnalysisView,
    *,
    case_id: UUID | None = None,
    model: IntentClassifier | None = None,
    thresholds: Thresholds = Thresholds(),
    ai_available: bool = False,
) -> Route:
    cues = find_cues(view)
    candidates = rule_candidates(cues)
    buttons = buttons_for(candidates, amount=cues.amount, case_id=case_id)
    also_paid = cues.received and cues.amount and candidates == [Intent.hearing_update]
    flags = (PAYMENT_ALSO,) if also_paid else ()

    def decided(intent: Intent, confidence: float, source: UnderstandSource, *extra: str) -> Route:
        own = flags if intent is Intent.hearing_update else ()  # "payment also" is for updates
        return Route(intent, True, confidence, source, (intent,), buttons, tuple([*own, *extra]))

    def unclear(confidence: float, source: UnderstandSource, guesses: Sequence[Intent]) -> Route:
        offer = buttons_for(guesses, amount=cues.amount, case_id=case_id)
        return Route(Intent.unclear, False, confidence, source, tuple(guesses), offer, flags)

    if model is None:
        if len(candidates) == 1:
            return decided(candidates[0], 0.9, UnderstandSource.rules)
        return unclear(0.5 if candidates else 0.0, UnderstandSource.rules, candidates)

    proba = model.predict_proba(model_input(view))
    ranked = sorted(proba, key=lambda label: -proba[label])
    top, p = ranked[0], proba[ranked[0]]
    margin = p - (proba[ranked[1]] if len(ranked) > 1 else 0.0)
    guess = None if top == OTHER else Intent(top)
    sure = p >= thresholds.sure_p and margin >= thresholds.sure_margin
    if guess and candidates == [guess] and sure:
        return decided(guess, p, UnderstandSource.model)
    # The story of a new client wins unless the model is sure it is something else.
    if _takes_on_a_client(view, cues) and not (sure and guess is not Intent.new_case):
        return decided(
            Intent.new_case, p, UnderstandSource.rules, "Read as new case: change if not."
        )
    # A next-date word with nothing else of a hearing (no date, outcome or duty) is no hearing
    # rule: "no case order yet", "wants a protection order". A sure model decides, key or not.
    if (
        guess
        and guess is not Intent.hearing_update
        and sure
        and candidates == [Intent.hearing_update]
        and not (cues.outcome or cues.duty or _says_a_date(view))
    ):
        if guess is Intent.question:
            return decided(guess, p, UnderstandSource.model)
        words = guess.value.replace("_", " ")
        return decided(guess, p, UnderstandSource.model, f"Read as {words}: change if not.")
    # A sure model wins over a lone money rule, key or not, when the words also name the other
    # side or the fee terms ("versus", "opposing party", "per appearance"): the money rule
    # fires on every intake that mentions an advance. Leaving that tie to the AI showed
    # "Which did you mean?" whenever the AI was slow or hesitant. The card says what it was
    # read as, and the engine still gives an overruled reading the AI check (§8.1). A bare
    # "Murugan paid 2,000" names neither, so with a key the AI still decides it.
    if (
        guess is Intent.new_case
        and sure
        and candidates == [Intent.payment]
        and _OTHER_SIDE_OR_TERMS.search(view.latin)
    ):
        return decided(guess, p, UnderstandSource.model, "Read as new case: change if not.")
    if guess and not ai_available:
        # A question goes straight to its answer only with a question cue, a sure model, or
        # advice (always refused): a fragment like "next date" gets the two buttons instead.
        # Advice counts only when no rule points elsewhere: "IA argue panniten, order Friday"
        # is an update, not a request for strategy.
        advice = _asks_for_advice(view) and not candidates
        # A hearing rule is not overruled into a question either: however sure the model, a
        # stated date with nothing asked gets the buttons. With no date, "Selvi next date"
        # is still asking, so the model decides.
        report = Intent.hearing_update in candidates and _reports_a_date(view)
        if candidates == [Intent.question] or (
            guess is Intent.question and (sure or advice) and not report
        ):
            return decided(Intent.question, p, UnderstandSource.model)
        # A sure model also wins over one money or intake rule: the money rule fires on every
        # intake that mentions an advance, and asking then costs the lawyer a tap for nothing.
        # The card still says what it was read as. A hearing rule (outcome, date, duty such
        # as "directed to pay 2,000") is never overruled, and two rules in conflict still ask.
        agrees = p >= thresholds.accept_p and candidates in ([], [guess])
        overrules = sure and candidates in ([Intent.payment], [Intent.new_case])
        if guess is not Intent.question and (agrees or overrules):
            words = guess.value.replace("_", " ")
            return decided(guess, p, UnderstandSource.model, f"Read as {words}: change if not.")
    guesses = [*candidates]
    if guess and guess not in guesses:
        guesses.append(guess)
    return unclear(p, UnderstandSource.model, guesses)
