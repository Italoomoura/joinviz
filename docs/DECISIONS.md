# Design decisions

A running log of choices not fixed by `SPEC.md`. Each entry: what was decided and why, in two or three lines.

## Milestone 1: skeleton

- **Build backend: setuptools.** Standard, no extra tooling needed; the package is pure Python.
- **Dependency groups.** Core deps (`sqlglot`, `PyYAML`, `matplotlib`) cover the library, CLI and benchmark plots. Streamlit (`[app]`), psycopg (`[pg]`) and test/lint tools (`[dev]`) are optional extras so a plain install stays small.
- **Exact pins (`==`).** The spec asks for pinned versions; exact pins make benchmark figures and CI reproducible. Versions are the latest available when the project was started.
- **CI matrix: Python 3.11 and 3.13**, the oldest supported and the newest tested locally. CI runs `ruff check`, `ruff format --check` and `pytest`.
- **License holder "joinviz authors".** Neutral placeholder; replace with your name if preferred.
