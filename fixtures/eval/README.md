# Eval fixtures

One YAML file per spoken hearing update. `uv run --directory server lawtion-eval` scores the
extraction pipeline on: next date, outcome, task owner (the PDF's section 13 metrics).

- `transcript`: exactly what was said (or what STT produced)
- `today`: the date the update was spoken (drives year inference)
- `expected`: the correct fields
- optional `<name>.wav`: the recording, for comparing STT providers

Target: 20+ fixtures covering Indian English accents, Tamil/Tanglish, corridor noise,
dates without years, and every outcome type. All names and facts must be fictional.

## Keys inside `expected`

Scored by `lawtion-eval` today: `outcome`, `next_date` (`null` = must stay empty), `tasks[].owner`.

Recorded for later scoring and for reviewers: `case_title`, `case_number`, `next_date_status`
(`ok` | `inferred` | `missing`; any date without a spoken year is `inferred`), `next_purpose`,
`directions`, `tasks[].description`.

Top-level `tags` lists what a fixture covers, for example `relative-date`, `tanglish` or
`distractor-date`. Run `grep -h tags fixtures/eval/*.yaml` to see the coverage.
