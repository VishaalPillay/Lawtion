"""Voice corrections (P1): "change the date to 15 January", "outcome is disposed", ...

Rule grammar first (this module). If nothing is understood, the caller may try the LLM;
either way the result is a new draft plus the list of fields that changed, never a save.
"""

from lawtion.corrections.grammar import CorrectionResult, apply_correction

__all__ = ["CorrectionResult", "apply_correction"]
