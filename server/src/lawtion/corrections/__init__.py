"""Voice corrections (P1): "change the date to 15 January", "outcome is disposed", ...

`await correct(draft, utterance, today=..., llm=..., ai_consent=...)`: rule grammar first
(`grammar.py`), the LLM only when the rules didn't understand (`ai.py`, checked against
what the lawyer said). The result is a new draft plus the fields that changed, never a save.
"""

from lawtion.corrections.ai import correct
from lawtion.corrections.grammar import CorrectionResult, apply_correction

__all__ = ["CorrectionResult", "apply_correction", "correct"]
