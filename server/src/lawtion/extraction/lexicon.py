# ruff: noqa: E501  (regex word lists read better unwrapped)
"""Word lists for the rule extractor: court phrases, outcomes, owners, months, numbers.

Everything the rules know about Indian district-court speech lives here, so improving
recall is mostly a matter of adding phrases (then proving it with `uv run lawtion-eval`).
Covers Indian English, Tanglish / Hinglish in Latin script, and Tamil script.
"""

from lawtion.domain.schemas import Outcome, TaskOwner

# --- Months -------------------------------------------------------------------------------

MONTHS: dict[str, int] = {
    "january": 1, "jan": 1, "february": 2, "feb": 2, "march": 3, "mar": 3,
    "april": 4, "apr": 4, "may": 5, "june": 6, "jun": 6, "july": 7, "jul": 7,
    "august": 8, "aug": 8, "september": 9, "sept": 9, "sep": 9, "october": 10, "oct": 10,
    "november": 11, "nov": 11, "december": 12, "dec": 12,
    # Tamil script
    "ஜனவரி": 1, "பிப்ரவரி": 2, "மார்ச்": 3, "ஏப்ரல்": 4, "மே": 5, "ஜூன்": 6,
    "ஜூலை": 7, "ஆகஸ்ட்": 8, "செப்டம்பர்": 9, "அக்டோபர்": 10, "நவம்பர்": 11, "டிசம்பர்": 12,
    # Hindi (Devanagari)
    "जनवरी": 1, "फरवरी": 2, "फ़रवरी": 2, "मार्च": 3, "अप्रैल": 4, "मई": 5, "जून": 6,
    "जुलाई": 7, "अगस्त": 8, "सितंबर": 9, "सितम्बर": 9, "अक्टूबर": 10, "नवंबर": 11,
    "नवम्बर": 11, "दिसंबर": 12, "दिसम्बर": 12,
}  # fmt: skip

# What the trained models read as a month or weekday placeholder (`classifier.py`). Frozen
# to the lists they were trained with: growing them changes every model's features, so do it
# only together with a retrain of all four models.
MODEL_MONTHS: tuple[str, ...] = tuple(MONTHS)
MODEL_WEEKDAYS: tuple[str, ...] = ("monday", "tuesday", "wednesday", "thursday", "friday",
                                   "saturday", "sunday")  # fmt: skip

MONTHS |= {
    # The Latin analysis view of the two scripts (what `analysis_view` writes) and common
    # typed spellings. Not "me" / "mai" for May: they are ordinary words ("me", "I/in").
    "janavari": 1, "janavarii": 1, "janvari": 1, "pipravari": 2, "pibravari": 2,
    "pharavarii": 2, "faravarii": 2, "farvari": 2, "maars": 3, "maarch": 3, "epral": 4,
    "aprail": 4, "maii": 5, "juun": 6, "joon": 6, "juulai": 7, "julaai": 7, "julaaii": 7,
    "julai": 7, "aakast": 8, "agast": 8, "aagast": 8, "septampar": 9, "sitanbar": 9,
    "sitambar": 9, "aktopar": 10, "aktuubar": 10, "aktubar": 10, "navampar": 11,
    "navanbar": 11, "navambar": 11, "tisampar": 12, "disanbar": 12, "disambar": 12,
}  # fmt: skip

# Full names only: "sat", "sun", "mon" are ordinary words too often.
# Tamil weekdays count only with kizhamai ("day"): each bare name is also an everyday word
# (Thingal: moon or month; Sevvaai: Mars; Puthan: Mercury; Viyaazhan: Jupiter; Velli: silver;
# Sani: Saturn; Nyaayiru: sun).
_TA_DAYS = {
    0: ["திங்கட்கிழமை", "திங்கள்கிழமை", "tingkatkizhamai", "thingatkizhamai", "tingkalkizhamai",
        "tingkal kizhamai", "thingal kizhamai"],
    1: ["செவ்வாய்க்கிழமை", "sevvaaykkizhamai", "sevvaay kizhamai", "sevvaai kizhamai"],
    2: ["புதன்கிழமை", "putankizhamai", "putan kizhamai", "puthan kizhamai", "budhan kizhamai"],
    3: ["வியாழக்கிழமை", "viyaazhakkizhamai", "viyaazhan kizhamai", "viyazhan kizhamai",
        "vyazhan kizhamai"],
    4: ["வெள்ளிக்கிழமை", "vellikkizhamai", "velli kizhamai"],
    5: ["சனிக்கிழமை", "sanikkizhamai", "sani kizhamai"],
    6: ["ஞாயிற்றுக்கிழமை", "nyaayirrukkizhamai", "nyaayiru kizhamai", "gnayiru kizhamai"],
}  # fmt: skip
_HI_DAYS = {
    0: ["सोमवार", "somavaar", "somvaar", "somvar"],
    1: ["मंगलवार", "mangalavaar", "mangalvaar", "mangalvar"],
    2: ["बुधवार", "budhavaar", "budhvaar", "budhvar"],
    3: ["गुरुवार", "बृहस्पतिवार", "guruvaar", "guruvar", "brihaspativaar"],
    4: ["शुक्रवार", "shukravaar", "shukravar"],
    5: ["शनिवार", "shanivaar", "shanivar"],
    6: ["रविवार", "इतवार", "ravivaar", "ravivar", "itavaar", "itvaar"],
}  # fmt: skip

WEEKDAYS: dict[str, int] = {
    "monday": 0, "tuesday": 1, "wednesday": 2, "thursday": 3, "friday": 4, "saturday": 5,
    "sunday": 6,
    **{w: d for table in (_TA_DAYS, _HI_DAYS) for d, ws in table.items() for w in ws},
    # the Latin view sometimes keeps the final vowel ("सोमवार," -> "somavaara,")
    **{w + "a": d for d, ws in _HI_DAYS.items() for w in ws if w.endswith("vaar")},
}  # fmt: skip

_ORDINAL_WORDS = [
    "first", "second", "third", "fourth", "fifth", "sixth", "seventh", "eighth", "ninth",
    "tenth", "eleventh", "twelfth", "thirteenth", "fourteenth", "fifteenth", "sixteenth",
    "seventeenth", "eighteenth", "nineteenth", "twentieth",
]  # fmt: skip
_UNITS = ["one", "two", "three", "four", "five", "six", "seven", "eight", "nine"]

ORDINALS: dict[str, int] = {w: i + 1 for i, w in enumerate(_ORDINAL_WORDS)}
for _i, _w in enumerate(_ORDINAL_WORDS[:9], start=1):
    ORDINALS[f"twenty {_w}"] = 20 + _i
    ORDINALS[f"twenty-{_w}"] = 20 + _i
ORDINALS.update({"thirtieth": 30, "thirty first": 31, "thirty-first": 31})

NUMBER_WORDS: dict[str, int] = {w: i for i, w in enumerate(_UNITS, start=1)}
NUMBER_WORDS.update(
    {"a": 1, "an": 1, "ten": 10, "eleven": 11, "twelve": 12, "fifteen": 15, "twenty": 20,
     "couple of": 2, "few": 3}
)  # fmt: skip

# --- Where the next date is announced ---------------------------------------------------
# A date right after one of these is almost certainly the next hearing date.

NEXT_DATE_CUES = [
    r"adjourned\s+(?:to|till|until|for|on)",
    r"adjourn(?:ed)?\s+(?:the\s+matter\s+)?to",
    r"posted\s+(?:to|on|for|till)",
    r"re-?posted\s+to",
    r"stood\s+over\s+(?:to|till)",
    r"call(?:ed)?\s+on",
    r"listed\s+(?:on|for)",
    r"taken\s+up\s+on",
    r"next\s+(?:date|hearing|posting)(?:\s+(?:is|was|on|fixed\s+(?:on|for)|given))?",
    r"(?:they|court|judge)\s+gave\s+(?:the\s+)?next\s+date",
    r"orders\s+on",
    r"judgment\s+on",
    r"(?:fixed|scheduled)\s+(?:on|for)",
    r"continued\s+(?:on|to)",
    r"to\s+be\s+continued",
    r"come\s+up\s+on",
    r"agli\s+(?:tareekh|tarikh|date|peshi)",
    r"(?:date|tareekh)\s+(?:kudutha|kuduthaanga|koduthaanga|di|mili|lagi)",
    r"next\s+date",
    # Everyday phrasing heard in live tests: "pushed to 12th", "shifted to next Friday".
    r"(?:pushed|shifted|moved|deferred|postponed|put\s+off)\s+(?:to|till|until)",
    r"(?:matter|case)\s+(?:is\s+)?now\s+(?:on|for)",
    r"(?:come|comes|coming)\s+back\s+on",
    r"went\s+over\s+to",
    r"(?:judgment|judgement|orders?)\s+(?:day|date)\s+(?:is|on)",
    r"\borders?",
    r"\bcontinues(?:\s+on)?",
    r"\b(?:vaa?[iy]th?a|vaidha)\b",
    r"வாய்தா",
]

PAST_CUES = [
    r"last\s+(?:hearing|date|posting|time)",
    r"previous(?:ly)?",
    r"earlier",
    r"was\s+on",
    r"filed\s+on",
    r"since",
    r"ago",
]

# --- Outcomes (checked in this priority order) ------------------------------------------

OUTCOME_PATTERNS: list[tuple[Outcome, list[str]]] = [
    (
        Outcome.disposed,
        [
            r"disposed(?:\s+of)?",
            r"dismissed",
            r"decreed",
            r"settled\s+(?:in|before|out)",
            r"compromised\s+and\s+closed",
            r"(?:case|matter|petition)\s+(?:is\s+)?(?:closed|withdrawn|allowed)",
            r"withdrawn",
            r"acquitted",
            r"convicted",
            r"final\s+(?:judgment|order)\s+(?:passed|delivered|pronounced)",
            r"முடிக்கப்பட்ட",
            r"தள்ளுபடி",
        ],
    ),
    (
        Outcome.order_reserved,
        [
            r"reserved\s+(?:the\s+matter\s+|the\s+case\s+|it\s+)?for\s+(?:orders|judgment)",
            r"(?:orders?|judgment)\s+(?:is\s+|are\s+)?reserved",
            r"reserved\s+orders",
            r"orders\s+on\b",
            r"judgment\s+on\b",
            r"posted\s+for\s+(?:orders|judgment)",
            r"order\s+reserve",
            r"தீர்ப்புக்காக",
        ],
    ),
    (
        Outcome.heard,
        [
            r"part[\s-]?heard",
            r"heard\s+in\s+(?:a\s+)?part",  # "heard in (a) part today"
            r"partly\s+heard",
            r"(?:evidence|arguments?|matter|case|petition)\s+(?:was\s+|were\s+|is\s+)?heard",
            r"heard\s+(?:today|in\s+full|at\s+length|both\s+sides)",
            r"cross[\s-]?examination\s+(?:of\s+\w+\s+)?(?:is\s+|was\s+)?(?:completed|done|over)",
            r"chief\s+examination\s+(?:completed|done|over)",
            r"(?:evidence|deposition)\s+(?:of\s+\w+\s+)?(?:was\s+)?(?:recorded|completed)",
            # A witness examined today: "PW3 was examined", "DW1 cross-examined", "witness
            # examined in chief". The next date that follows is a continuation, not a pass-over.
            r"(?:[PDC]W\s?-?\d+|witness(?:es)?)\s+(?:was\s+|were\s+|is\s+)?"
            r"(?:examined|cross[\s-]?examined|re-?examined)",
            r"examined\s+in\s+chief",
            r"விசாரிக்கப்பட்ட",
        ],
    ),
    (
        Outcome.adjourned,
        [
            r"adjourn\w*",
            r"posted\s+(?:to|on|for|till)",
            r"stood\s+over",
            r"call(?:ed)?\s+on",
            r"listed\s+(?:on|for)",
            r"next\s+(?:date|hearing|posting)",
            r"(?:agli\s+)?tare?e?kh",
            r"agli\s+(?:date|peshi)",
            r"pott?(?:aanga|irukaanga|irukku|aachu)",
            r"sine\s+die",
            # No hearing happened: "judge was on leave, it went over", "bench didn't sit".
            r"went\s+over",
            r"(?:judge|presiding\s+officer|po)\s+(?:was\s+|is\s+)?on\s+leave",
            r"(?:court|bench|judge)\s+(?:didn'?t|did\s+not)\s+sit",
            r"not\s+taken\s+up",
            r"ஒத்திவைக்க\w*",
            r"ஒத்தி\s*வை\w*",
            r"வாய்தா",
        ],
    ),
]

# --- Purposes ---------------------------------------------------------------------------
# "posted to <date> for <purpose>". Phrases after "for" that are reasons, not purposes:
NOT_A_PURPOSE = [
    r"want\s+of\s+time",
    r"the\s+same",
    r"that",
    r"now",
    r"some\s+reason",
    r"(?:a\s+)?(?:week|month|day|fortnight)s?",
    r"\w+\s+(?:weeks?|days?|months?)",
]

# Canonical purpose names for the confirm card, keyed by a pattern on the "for ..." phrase.
PURPOSE_CANON: list[tuple[str, str]] = [
    (r"orders?", "Orders"),
    (r"judgment", "Judgment"),
    (r"arguments?", "Arguments"),
    (r"enquiry|inquiry", "Enquiry"),
    (r"steps", "Steps"),
    (r"compliance", "Compliance"),
    (r"trial", "Trial"),
    (r"framing\s+(?:of\s+)?(?:issues|charges?)", "Framing of issues"),
    (r"(?:filing\s+(?:of\s+)?)?(?:the\s+)?counter", "Counter"),
    (r"(?:filing\s+(?:of\s+)?)?(?:the\s+)?(?:written\s+statement|w\.?s\.?)", "Written statement"),
    (r"(?:filing\s+(?:of\s+)?)?(?:the\s+)?(?:objections?)", "Objections"),
    (r"(?:filing\s+(?:of\s+)?)?(?:the\s+)?reply", "Reply"),
    (r"appearance", "Appearance"),
    (r"mediation", "Mediation"),
    (r"hearing", "Hearing"),
]

# --- Task owners ------------------------------------------------------------------------
# A task is "<subject> <modal> <action>". The subject decides the owner.

MODALS = (
    r"(?:has\s+to|have\s+to|had\s+to|needs?\s+to|must|should|shall|will|'ll|is\s+to|are\s+to"
    r"|got\s+to|is\s+supposed\s+to|are\s+supposed\s+to|is\s+required\s+to|are\s+required\s+to"
    r"|to\s+be\s+asked\s+to|is\s+going\s+to|am\s+going\s+to)"
)

NEGATIONS = r"\b(?:not|never|no\s+need|don'?t|doesn'?t|didn'?t|need\s+not|needn'?t|nothing)\b"

OWNER_SUBJECTS: list[tuple[TaskOwner, str]] = [
    (
        TaskOwner.opposite_party,
        r"\b(?:opposite\s+(?:party|side|counsel)|other\s+side|respondents?|defendants?|"
        r"opponents?|accused|their\s+(?:side|counsel|advocate)|they|counter\s+side)\b",
    ),
    (
        TaskOwner.client,
        r"\b(?:(?:my|our|the)\s+)?(?:client|party|petitioner|plaintiff|complainant|"
        r"he|she|husband|wife)\b",
    ),
    (TaskOwner.lawyer, r"\b(?:i|we|our\s+side|me|myself|junior)\b"),
]

# Tamil / Tanglish / Hinglish task cues: (owner, pattern over the clause, description).
# `{obj}` in the description is the pattern's `obj` group; None keeps the clause as said.
CODEMIX_TASKS: list[tuple[TaskOwner, str, str | None]] = [
    (TaskOwner.client, r"client\s+(?:kitta|kita|ku|kku)\s+(?P<obj>.+?)\s+kondu\s+vara(?:\s+\w+)?$", "Bring {obj}"),
    (TaskOwner.client, r"client\s+(?:kitta|kita|ku|kku)\b.*\b(?:sollanum|varanum|vara\s+sollu)", None),
    # "Client rent receipts kondu varanum", as Whisper writes it: "Kudunthu Varunam".
    (TaskOwner.client, r"client\s+(?P<obj>[A-Za-z][A-Za-z\s]+?)[\s,]+(?:kondu|kond|kondhu|kudun?thu|kodun?thu)\s*(?:var|vaa)\w*", "Bring {obj}"),
    (TaskOwner.client, r"client\s+(?:ko|se)\s+(?P<obj>.+?)\s+(?:lana|laana|le\s+aana)\s+(?:hai|hoga|padega)", "Bring {obj}"),
    (TaskOwner.client, r"client\s+(?:ko|se)\s+(?P<obj>.+?)\s+(?:dena|jama\s+karna)\s+(?:hai|hoga|padega)", "Submit {obj}"),
    (TaskOwner.client, r"client\s+(?:ko|se)\b.*\b(?:aana|karna)\s+(?:hai|hoga|padega)", None),
    (TaskOwner.client, r"(?:கட்சிக்காரர்|வாடிக்கையாளர்|மனுதாரர்)\S*.*வேண்டும்", None),
    (TaskOwner.opposite_party, r"(?:எதிர்\s*தரப்பு|எதிர்மனுதாரர்)\S*.*வேண்டும்", None),
    (TaskOwner.lawyer, r"நான்\S*.*வேண்டும்", None),
    (TaskOwner.lawyer, r"\bnaan\b.*\b(?:pannanum|seyyanum|file\s+pannanum)", None),
    (TaskOwner.lawyer, r"\bmujhe\b.*\b(?:hai|hoga|padega)", None),
]  # fmt: skip

# Voice notes often drop the subject: "Ask client to bring the deed", "File memo tomorrow".
# A clause starting with one of these verbs is the lawyer's own task. ("Call on" is a posting.)
IMPERATIVE_VERBS = (
    r"(?:ask|tell|remind|inform|collect|prepare|draft|file|send|apply|check|get|obtain|serve|"
    r"pay|issue|take|verify|update|arrange|book|submit|follow\s+up|keep|bring|meet|email|"
    r"whatsapp|message)"
)

# Trailing time phrases dropped from task descriptions ("bring X next time" -> "Bring X").
TASK_TAIL_NOISE = (
    r"(?:\s+(?:next\s+time|by\s+then|before\s+that|before\s+the\s+next\s+(?:hearing|date)|"
    r"for\s+the\s+next\s+hearing|tomorrow|today|immediately|asap|also))+\s*$"
)

# Directions: "the court directed the respondent to file ...".
DIRECTION_PATTERNS = [
    r"(?:court|judge|bench|magistrate|tribunal)\s+(?:has\s+)?(?:directed|ordered|instructed|"
    r"asked)\s+(?P<text>(?:the\s+)?[\w\s]{2,40}?\s+to\s+[^.;]+)",
    r"with\s+a\s+direction\s+to\s+(?P<text>(?:the\s+)?[\w\s]{2,40}?\s+to\s+[^.;]+)",
    r"(?:directed|ordered)\s+that\s+(?P<text>[^.;]+)",
    # Passive: "Respondent was directed to pay costs ..."
    r"(?P<text>(?:the\s+)?(?:respondents?|petitioners?|defendants?|plaintiffs?|accused|"
    r"opposite\s+party|client|parties|both\s+(?:sides|parties))\s+(?:was|were|is|are|has\s+been|"
    r"have\s+been)\s+(?:directed|ordered|asked)\s+to\s+[^.;]+)",
]
