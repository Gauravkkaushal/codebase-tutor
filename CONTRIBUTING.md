# Contributing to Codebase Tutor

Thanks for helping. Bug reports with a small repository that reproduces the problem are the most useful thing you can send.

## Setup

```bash
git clone https://github.com/Gauravkkaushal/codebase-tutor.git
cd codebase-tutor
python -m venv .venv && source .venv/bin/activate   # Windows: .venv\Scripts\activate
pip install -r requirements-dev.txt
pytest -q
```

Try the engine on any repository:

```bash
python scripts/ct.py -C /path/to/repo scan
python scripts/ct.py -C /path/to/repo overview --text
python scripts/ct.py -C /path/to/repo report --lang en
```

## Before you open a PR

```bash
ruff check .
pytest -q
```

CI additionally runs Windows and macOS, Python 3.9 and 3.13, the oldest supported Tree-sitter, no Tree-sitter at all, a real-browser report test and an `npm pack` check.

## Ground rules

- **Evidence first.** Every fact the engine reports must point at exact, hash-checked source lines and carry a verification level. If a resolution is a guess, label it `structurally inferred` or leave it unresolved.
- **No code execution without `--yes`.** New commands that run repository code must require explicit approval and say what will run.
- **Stdlib fallback.** Python analysis must keep working without Tree-sitter installed.
- **Schema changes** add a step to `MIGRATIONS` in `scripts/codebase_tutor/store.py` (append-only, safe to replay) and bump `SCHEMA_VERSION`; add a test in `tests/test_store.py`.
- **New language or framework** support comes with a fixture repository under `tests/fixtures/` and tests for symbols, calls and routes.
- **Commits** use the imperative mood ("Resolve Flask blueprint prefixes") with a body that explains why.
