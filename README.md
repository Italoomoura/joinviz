# joinviz

Join ordering visualizer and benchmark. Work in progress; see `SPEC.md` for the plan.

## Development

```bash
python -m venv .venv
. .venv/bin/activate        # Windows: .venv\Scripts\activate
pip install -e ".[dev]"
ruff check . && pytest
```

## License

MIT, see `LICENSE`.
