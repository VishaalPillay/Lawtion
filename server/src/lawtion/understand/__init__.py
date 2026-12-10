"""The understanding engine behind the one mic (docs/ARCHITECTURE.md §8.7).

One module per stage: `context` -> `normalise` -> `route` -> `extract/` -> `match` ->
`llm` (only when unsure, key + consent) -> `answer`, run by `engine`. Stateless: nothing in
this package writes to the database, and nothing here logs words or names.
"""
