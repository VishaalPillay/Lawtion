# Eval fixtures

One YAML file per spoken hearing update. `uv run --directory server lawtion-eval` scores the
extraction pipeline on: next date, outcome, task owner (the PDF's section 13 metrics).

- `transcript`: exactly what was said (or what STT produced)
- `today`: the date the update was spoken (drives year inference)
- `expected`: the correct fields
- optional `<name>.wav`: the recording, for comparing STT providers

Target: 20+ fixtures covering Indian English accents, Tamil/Tanglish, corridor noise,
dates without years, and every outcome type. All names and facts must be fictional.
