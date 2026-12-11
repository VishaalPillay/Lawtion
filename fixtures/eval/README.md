# Eval fixtures

| Set | Files | Run (from `server/`) | What is scored |
|---|---|---|---|
| `hearing` (default, in CI) | `*.yaml` here | `uv run lawtion-eval` | The pipeline behind `/api/drafts/extract` |
| `intent` | `intent/*.jsonl` | `uv run lawtion-eval --set intent` | Which card the one mic picks |
| `intake` | `intake/*.jsonl` | `uv run lawtion-eval --set intake` | New-case fields |
| `payment` | `payment/*.jsonl` | `uv run lawtion-eval --set payment` | Payment fields |
| `question` | `question/*.jsonl` | `uv run lawtion-eval --set question` | Query type, name, day; advice refused |

Every report is split by input language. `--ai` runs the set twice, without and with the
configured LLM, and lists what the AI fixed and broke. Only `hearing` has gates today; the
targets for the others are in ARCHITECTURE §19. All names, facts and phone numbers must be
fictional, and never from a real transcript.

## The one mic's sets (`intent`, `intake`, `payment`, `question`)

One JSON object per line; blank lines and lines starting with `#` are skipped. A misspelt key
or a repeated `id` stops the run.

| Key | Meaning |
|---|---|
| `id` | Unique in the set; named in the failures |
| `lang` | `en`, `hi`, `ta`, `ta_en` or `hi_en` |
| `text` | What was said, in the script the speech engine would write |
| `today` | Optional; default `2026-12-10`, a Thursday |
| `intent` | `intent` set only: `new_case`, `hearing_update`, `payment`, `question` or `unclear` |
| `expected` | The other three sets, below |

- **intake:** `client_name`, `petitioner`, `respondent`, `client_phone` (`+91…`), `case_type`,
  `our_side`, `client_language`, `court_name`, `case_number`, `category` (the matter),
  `next_date`, `appearance_fee`, `total_fee`, `advance` (the amount named), `advance_status`
  (`paid`, `not_paid` or `not_said`; list it whenever an advance is named)
- **payment:** `client_name`, `amount`, `method`, `occurred_on`
- **question:** `query_type` (required), `name`, `day`

Money is in **rupees**. A name may be a list when more than one reading is right
(`["செல்வி", "செல்வியின்"]`).

**List everything that was said.** For names, parties, phone numbers, case numbers, amounts,
dates and whether an advance was paid, a value the app fills that the line doesn't list counts
against "nothing invented". `court_name` and `category` are checked only where listed.

The Tamil and Hindi lines need a native speaker's check.

## The hearing set

One YAML file per spoken hearing update. `uv run --directory server lawtion-eval` scores the
extraction pipeline on: next date, outcome, task owner (the PDF's section 13 metrics).

- `transcript`: exactly what was said (or what STT produced)
- `today`: the date the update was spoken (drives year inference)
- `expected`: the correct fields
- optional `<name>.wav`: the recording, for comparing STT providers
- `lang`: only where the mic's language differs from `input_language` (`ta_en`, `hi_en`)

Target: 20+ fixtures covering Indian English accents, Tamil/Tanglish, corridor noise,
dates without years, and every outcome type. All names and facts must be fictional.

## Keys inside `expected`

Scored by `lawtion-eval` today: `outcome`, `next_date` (`null` = must stay empty), `tasks[].owner`.

Recorded for later scoring and for reviewers: `case_title`, `case_number`, `next_date_status`
(`ok` | `inferred` | `missing`; any date without a spoken year is `inferred`), `next_purpose`,
`directions`, `tasks[].description`.

Top-level `tags` lists what a fixture covers, for example `relative-date`, `tanglish` or
`distractor-date`. Run `grep -h tags fixtures/eval/*.yaml` to see the coverage.
