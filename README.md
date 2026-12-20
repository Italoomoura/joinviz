# joinviz

Join ordering visualizer and benchmark. Work in progress; see `SPEC.md` for the plan.

## Status

- [x] Query graph, join trees, `C_out` cost model, synthetic query generator
- [x] Algorithms: brute force (ground truth), left-deep DP, DPsize, GOO
- [x] DPccp (csg-cmp-pair enumeration) with pair-count tests
- [x] SQL parser and CLI
- [x] Benchmark runner: `joinviz bench` writes `results/bench.csv` and `results/figures/`
- [x] PostgreSQL comparison: `docker compose up -d` then `joinviz compare-pg examples/synthetic.sql --time`
- [x] Streamlit app: `streamlit run app/streamlit_app.py` (needs `pip install -e ".[app]"`)

## Quick start

```bash
pip install -e .
joinviz optimize examples/chain.sql --stats examples/chain.yaml
joinviz optimize examples/movies.sql --stats examples/movies.yaml --format json
```

## Development

```bash
python -m venv .venv
. .venv/bin/activate        # Windows: .venv\Scripts\activate
pip install -e ".[dev]"
ruff check . && pytest
```

## License

MIT, see `LICENSE`.
