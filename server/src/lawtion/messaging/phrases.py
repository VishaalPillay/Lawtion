# ruff: noqa: E501  (phrase tables read better unwrapped)
"""Zero-key translations for the client tasks lawyers mention most.

A task is "<verb> <object(s)>". Both parts must be known for the line to be translated;
otherwise it stays in English and the message is flagged so the lawyer checks it (or a
Sarvam key translates it). Wording reviewed for plain, polite client-facing language;
a native speaker should still read the templates before the demo.
"""

import re

from lawtion.domain.schemas import Language

# English object phrase -> (Tamil, Hindi). Longest phrases are tried first.
OBJECTS: dict[str, tuple[str, str]] = {
    "sale deed": ("கிரையப் பத்திரம்", "बिक्री विलेख"),
    "title deed": ("உரிமைப் பத்திரம்", "स्वामित्व विलेख"),
    "deed": ("பத்திரம்", "विलेख"),
    "rent receipts": ("வாடகை ரசீதுகள்", "किराया रसीदें"),
    "rent receipt": ("வாடகை ரசீது", "किराया रसीद"),
    "property tax receipt": ("சொத்து வரி ரசீது", "संपत्ति कर रसीद"),
    "property tax receipts": ("சொத்து வரி ரசீதுகள்", "संपत्ति कर रसीदें"),
    "receipts": ("ரசீதுகள்", "रसीदें"),
    "receipt": ("ரசீது", "रसीद"),
    "aadhaar copy": ("ஆதார் நகல்", "आधार की प्रति"),
    "aadhaar card": ("ஆதார் அட்டை", "आधार कार्ड"),
    "aadhaar": ("ஆதார் அட்டை", "आधार कार्ड"),
    "id proof": ("அடையாளச் சான்று", "पहचान पत्र"),
    "address proof": ("முகவரிச் சான்று", "पते का प्रमाण"),
    "salary slips": ("சம்பளச் சீட்டுகள்", "वेतन पर्चियाँ"),
    "pay slips": ("சம்பளச் சீட்டுகள்", "वेतन पर्चियाँ"),
    "bank passbook": ("வங்கி பாஸ்புக்", "बैंक पासबुक"),
    "bank statement": ("வங்கி அறிக்கை", "बैंक स्टेटमेंट"),
    "passbook": ("பாஸ்புக்", "पासबुक"),
    "documents": ("ஆவணங்கள்", "दस्तावेज़"),
    "photographs": ("புகைப்படங்கள்", "फ़ोटो"),
    "photos": ("புகைப்படங்கள்", "फ़ोटो"),
    "agreement": ("ஒப்பந்தம்", "अनुबंध"),
    "rental agreement": ("வாடகை ஒப்பந்தம்", "किराया अनुबंध"),
    "bills": ("பில்கள்", "बिल"),
    "medical records": ("மருத்துவ ஆவணங்கள்", "मेडिकल रिकॉर्ड"),
    "marriage certificate": ("திருமணச் சான்றிதழ்", "विवाह प्रमाण पत्र"),
    "income certificate": ("வருமானச் சான்றிதழ்", "आय प्रमाण पत्र"),
    "court fee": ("நீதிமன்றக் கட்டணம்", "कोर्ट फ़ीस"),
    "fees": ("கட்டணம்", "फ़ीस"),
    "witness": ("சாட்சி", "गवाह"),
    "witnesses": ("சாட்சிகள்", "गवाहों"),
    "vakalat": ("வக்காலத்து", "वकालतनामा"),
}

MODIFIERS: dict[str, tuple[str, str]] = {
    "original": ("அசல்", "मूल"),
    "xerox": ("நகல்", "फ़ोटोकॉपी"),
    "copy of": ("நகல்", "की प्रति"),
    "certified copy of": ("சான்றளிக்கப்பட்ட நகல்", "की प्रमाणित प्रति"),
}

AND = {Language.ta: " மற்றும் ", Language.hi: " और "}

# verb pattern -> (Tamil template, Hindi template); {obj} is the translated object.
VERBS: list[tuple[str, tuple[str, str]]] = [
    (r"(?:bring|carry|get|hand\s+over|provide|give|submit|send)", ("{obj} கொண்டு வரவும்.", "{obj} लेकर आएँ।")),
    (r"pay", ("{obj} செலுத்தவும்.", "{obj} का भुगतान करें।")),
    (r"sign", ("{obj} கையெழுத்திடவும்.", "{obj} पर हस्ताक्षर करें।")),
    (r"keep\s+ready", ("{obj} தயாராக வைத்திருக்கவும்.", "{obj} तैयार रखें।")),
    (
        r"(?:attend|be\s+present|appear|come)(?:\s+(?:in\s+person|personally))?\s+with",
        ("{obj} உடன் நேரில் ஆஜராகவும்.", "{obj} के साथ व्यक्तिगत रूप से उपस्थित रहें।"),
    ),
]  # fmt: skip

# Whole-task phrases with no object.
FIXED: list[tuple[str, tuple[str, str]]] = [
    (
        r"(?:attend|be\s+present|appear|come)(?:\s+(?:in\s+person|personally))?"
        r"(?:\s+(?:at|for)\s+(?:the\s+)?(?:next\s+)?(?:hearing|court))?",
        ("அடுத்த விசாரணையில் நேரில் ஆஜராகவும்.", "अगली सुनवाई में व्यक्तिगत रूप से उपस्थित रहें।"),
    ),
    (
        r"attend\s+(?:the\s+)?counsell?ing(?:\s+session)?",
        ("ஆலோசனை அமர்வில் கலந்துகொள்ளவும்.", "काउंसलिंग सत्र में भाग लें।"),
    ),
    (
        r"attend\s+(?:the\s+)?mediation(?:\s+session)?",
        ("சமரச அமர்வில் கலந்துகொள்ளவும்.", "मध्यस्थता सत्र में भाग लें।"),
    ),
    (
        r"call\s+me|contact\s+me|meet\s+me",
        ("என்னைத் தொடர்பு கொள்ளவும்.", "मुझसे संपर्क करें।"),
    ),
]

_DET = re.compile(r"^(?:the|his|her|their|your|all|a|an|both)\s+", re.IGNORECASE)


def _idx(lang: Language) -> int:
    return 0 if lang is Language.ta else 1


def translate_object(phrase: str, lang: Language) -> str | None:
    parts = [p.strip() for p in re.split(r",\s*|\s+and\s+", phrase) if p.strip()]
    out: list[str] = []
    for part in parts:
        p = part.lower()
        while _DET.match(p):
            p = _DET.sub("", p)
        mods: list[str] = []
        for mod in sorted(MODIFIERS, key=len, reverse=True):
            if p.startswith(mod + " "):
                mods.append(MODIFIERS[mod][_idx(lang)])
                p = _DET.sub("", p[len(mod) + 1 :])
        # "original copy of the deed" -> mods handled above; remaining must be a known object
        if p not in OBJECTS:
            return None
        noun = OBJECTS[p][_idx(lang)]
        if lang is Language.hi and any("की" in m for m in mods):
            out.append(f"{noun} {' '.join(mods)}")  # "आधार की प्रति" word order
        else:
            out.append(" ".join([*mods, noun]))
    return AND[lang].join(out) if out else None


def translate_task(description: str, lang: Language) -> str | None:
    """Tamil/Hindi for a known client task, else None (caller keeps English + flags it)."""
    if lang is Language.en:
        return description.rstrip(".") + "."
    d = " ".join(description.strip().rstrip(".").split())
    for pat, forms in FIXED:
        if re.fullmatch(pat, d, re.IGNORECASE):
            return forms[_idx(lang)]
    for pat, forms in VERBS:
        m = re.fullmatch(rf"{pat}\s+(?P<obj>.+)", d, re.IGNORECASE)
        if m:
            obj = translate_object(m.group("obj"), lang)
            if obj:
                return forms[_idx(lang)].format(obj=obj)
    return None


# Hearing purposes (the confirm card's chips + what the rule extractor produces).
# The first seven match web/src/features/messages/compose.ts so the preview and the
# server message say the same thing.
PURPOSES: dict[str, tuple[str, str]] = {
    "evidence": ("சாட்சியம்", "गवाही"),
    "arguments": ("வாதம்", "बहस"),
    "counter": ("பதில் மனு", "जवाब"),
    "cross-examination": ("குறுக்கு விசாரணை", "जिरह"),
    "orders": ("உத்தரவு", "आदेश"),
    "judgment": ("தீர்ப்பு", "फ़ैसला"),
    "hearing": ("விசாரணை", "सुनवाई"),
    "enquiry": ("விசாரணை", "जांच"),
    "trial": ("விசாரணை (டிரையல்)", "ट्रायल"),
    "steps": ("நடவடிக்கைகள்", "आगे की कार्यवाही"),
    "compliance": ("உத்தரவு நிறைவேற்றம்", "आदेश का पालन"),
    "reply": ("பதில்", "जवाब"),
    "written statement": ("எழுத்துமூல வாக்குமூலம்", "लिखित बयान"),
    "objections": ("ஆட்சேபனைகள்", "आपत्तियाँ"),
    "mediation": ("சமரசம்", "मध्यस्थता"),
    "counselling report": ("ஆலோசனை அறிக்கை", "काउंसलिंग रिपोर्ट"),
    "framing of issues": ("பிரச்சினைகள் வரையறை", "मुद्दे तय करना"),
}


def translate_purpose(purpose: str, lang: Language) -> str | None:
    key = " ".join(
        purpose.strip()
        .rstrip(".")
        .lower()
        .replace("cross examination", "cross-examination")
        .split()
    )
    if key in PURPOSES:
        return PURPOSES[key][_idx(lang)]
    m = re.fullmatch(r"(?P<what>.+?)\s+by\s+(?:the\s+)?opposite\s+party", key)
    if m and m.group("what") in PURPOSES:
        side = "எதிர் தரப்பின் " if lang is Language.ta else "विपक्ष का "
        return side + PURPOSES[m.group("what")][_idx(lang)]
    return None
