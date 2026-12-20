"""Command line interface: ``joinviz optimize``, ``joinviz bench``, ``joinviz compare-pg``."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from joinviz import __version__, algos
from joinviz.cost import COST_MODELS, make_cost_model
from joinviz.graph import QueryGraph
from joinviz.parser import Stats, UnsupportedQueryError, parse


def load_graph(path: str, stats_path: str | None) -> QueryGraph:
    """Load a query graph from a ``.sql`` file (plus optional stats) or a graph ``.yaml``."""
    p = Path(path)
    if p.suffix.lower() in (".yaml", ".yml"):
        if stats_path:
            raise ValueError("--stats only applies to SQL input; a graph YAML has its own stats")
        return QueryGraph.from_yaml(p)
    stats = Stats.from_yaml(stats_path) if stats_path else Stats()
    return parse(p.read_text(encoding="utf-8"), stats)


def format_graph(graph: QueryGraph) -> str:
    lines = [f"Query graph: {graph.n} relations, {len(graph.edges)} join edges"]
    for r in graph.relations:
        table = f" ({r.table})" if r.table and r.table != r.name else ""
        filt = f", filter selectivity {r.selectivity:.3g}" if r.selectivity != 1.0 else ""
        lines.append(f"  {r.name}{table}: {r.cardinality:.4g} rows{filt}")
    for e in graph.edges:
        a, b = graph.relations[e.left].name, graph.relations[e.right].name
        lines.append(f"  {a} -- {b}: selectivity {e.selectivity:.3g}")
    return "\n".join(lines)


def format_results(graph: QueryGraph, results: list[algos.OptimizeResult]) -> str:
    ref = algos.reference_cost(results)
    header = f"{'algorithm':<14}{'cost':>14}{'vs best':>10}{'plans':>10}{'time (ms)':>12}"
    lines = [header, "-" * len(header)]
    for r in results:
        rel = r.plan.cost / ref if ref > 0 else 1.0
        lines.append(
            f"{r.algorithm:<14}{r.plan.cost:>14.6g}{rel:>10.3f}"
            f"{r.plans_considered:>10}{r.elapsed_seconds * 1000:>12.3f}"
        )
    for r in results:
        lines.append("")
        lines.append(f"== {r.algorithm}: {r.plan.to_string(graph)}")
        lines.append(r.plan.pretty(graph))
    return "\n".join(lines)


def cmd_optimize(args: argparse.Namespace) -> int:
    graph = load_graph(args.query, args.stats)
    cost_model = make_cost_model(args.cost_model, graph)
    names = args.algo or algos.default_algorithms(graph)
    skipped = [a for a in algos.available() if a not in names and not args.algo]
    results = algos.run_many(names, graph, cost_model)
    if args.format == "json":
        ref = algos.reference_cost(results)
        out = {
            "graph": graph.to_dict(),
            "cost_model": cost_model.name,
            "results": [
                {
                    "algorithm": r.algorithm,
                    "cost": r.plan.cost,
                    "relative_cost": r.plan.cost / ref if ref > 0 else 1.0,
                    "plans_considered": r.plans_considered,
                    "pairs_tested": r.pairs_tested,
                    "elapsed_seconds": r.elapsed_seconds,
                    "plan": r.plan.to_dict(graph),
                }
                for r in results
            ],
        }
        print(json.dumps(out, indent=2))
    elif args.format == "dot":
        for r in results:
            print(r.plan.to_dot(graph, title=f"{r.algorithm}: cost {r.plan.cost:.4g}"))
    else:
        print(format_graph(graph))
        print()
        print(f"Cost model: {cost_model.name}")
        if skipped:
            print(f"Skipped (too many relations): {', '.join(skipped)}")
        print(format_results(graph, results))
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="joinviz", description="Join ordering visualizer and benchmark."
    )
    parser.add_argument("--version", action="version", version=f"joinviz {__version__}")
    sub = parser.add_subparsers(dest="command")

    p = sub.add_parser("optimize", help="optimize one query and print the join orders")
    p.add_argument("query", help="a .sql file, or a query graph .yaml")
    p.add_argument("--stats", help="YAML file with cardinalities and selectivities")
    p.add_argument(
        "--algo",
        action="append",
        choices=algos.available(),
        help="algorithm to run (repeatable; default: all that fit the query size)",
    )
    p.add_argument("--cost-model", default="c_out", choices=sorted(COST_MODELS))
    p.add_argument("--format", default="text", choices=["text", "json", "dot"])
    p.set_defaults(func=cmd_optimize)

    _add_bench_parser(sub)
    _add_pg_parser(sub)
    return parser


def _add_bench_parser(sub: argparse._SubParsersAction) -> None:
    try:
        from joinviz import bench
    except ImportError:  # pragma: no cover - bench is part of the package
        return
    bench.add_parser(sub)


def _add_pg_parser(sub: argparse._SubParsersAction) -> None:
    try:
        from joinviz import pg
    except ImportError:
        return
    pg.add_parser(sub)


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    if not getattr(args, "func", None):
        parser.print_help()
        return 0
    try:
        return int(args.func(args))
    except (UnsupportedQueryError, ValueError, FileNotFoundError, RuntimeError) as e:
        print(f"error: {e}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
