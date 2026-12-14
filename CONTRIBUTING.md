# Contributing

Daily Health News is a configurable fork of
[CondenseIt](https://github.com/wildlifechorus/condenseit). Contributions to the
news workflow, documentation, and topic packs are welcome.

## Before opening a pull request

- Keep changes focused and add tests for changed behavior.
- Do not commit `.env`, API credentials, database files, downloaded news,
  generated briefings, logs, or backups.
- Keep source and filtering rules in a topic pack when possible. The health
  example lives in `config/topic-packs/health/`.
- Distinguish verified source facts from generated summaries. Health content
  must not be presented as individual medical advice.

## Local checks

Use Python 3.11+ and Node.js 20+:

```bash
python -m pip install -e ".[dev]"
ruff check src tests
pytest tests/
cd frontend
npm ci
npm run build
```

For a full local run, copy `.env.example` to `.env`, supply your own credentials,
and use `docker compose up -d --build`.

Report security-sensitive issues privately as described in `SECURITY.md`.
## English-only content

Use English for all documentation, explanations, annotations, code comments,
interface copy, commit messages, and pull-request text. Do not add literal Han
characters or CJK punctuation to tracked files. Preserve required external
identities, schema names, and linguistic fixtures with ASCII Unicode escapes.
Run `python scripts/check_english_only.py` before committing. CI runs the same
check. Keep runtime news data and credentials local.
