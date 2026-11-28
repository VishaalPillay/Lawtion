"""Transcript -> HearingDraft.

Pipeline (see docs/ARCHITECTURE.md section 3):
  rules (always) -> llm (if key) -> merge (field by field) -> grounding check.
Rules must work alone: that is the zero-key demo path.
"""
