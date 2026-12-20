# joinviz

Join ordering visualizer and benchmark. Work in progress; see `SPEC.md` for the plan.

## Status

- [x] Query graph, join trees, `C_out` cost model, synthetic query generator
- [x] Algorithms: brute force (ground truth), left-deep DP, DPsize, GOO
- [x] DPccp (csg-cmp-pair enumeration) with pair-count tests

## Development

```bash
python -m venv .venv
. .venv/bin/activate        # Windows: .venv\Scripts\activate
pip install -e ".[dev]"
ruff check . && pytest
```

## License

MIT, see `LICENSE`.
