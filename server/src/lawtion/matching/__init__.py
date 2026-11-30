"""Case matching.

Normalised case numbers + fuzzy party names (rapidfuzz). Never auto-attach when several
cases could match: the confirm card then shows a "Which case?" picker.

This module never touches the database. The API layer (workstream C) loads the
workspace's cases and passes them in as `CaseRecord`s.
"""

from lawtion.matching.cases import (
    CaseRecord,
    CaseReference,
    find_case_reference,
    match_case,
    names_hint,
    normalise_case_number,
)

__all__ = [
    "CaseRecord",
    "CaseReference",
    "find_case_reference",
    "match_case",
    "names_hint",
    "normalise_case_number",
]
