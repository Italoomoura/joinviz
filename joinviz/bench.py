"""Benchmark runner: synthetic query graphs, all algorithms, CSV and plots.

``joinviz bench`` with no arguments reproduces the committed results in
``results/`` (fixed seeds). Costs, relative costs and plan counts are exactly
reproducible; optimization times depend on the machine.

For every (topology, n, seed) the graph comes from :func:`joinviz.synth.generate`
and the reference optimum from DPccp. Each algorithm is timed ``repeats`` times
and the median time is reported.
"""

from __future__ import annotations

import argparse
import csv
import statistics
import time
from collections import defaultdict
from collections.abc import Iterable
from dataclasses import asdict, dataclass
from pathlib import Path

from joinviz import algos
from joinviz.cost import COut
from joinviz.synth import generate

DEFAULT_TOPOLOGIES = ("chain", "cycle", "star", "clique")
#: Largest n per topology in the default run. DPsize on stars and DPccp on
#: cliques grow so fast beyond these sizes that one run takes minutes.
DEFAULT_N_MAX = {"chain": 16, "cycle": 16, "star": 14, "clique": 12, "random": 12}
DEFAULT_N_MIN = 3
DEFAULT_SEEDS = 5
DEFAULT_REPEATS = 3
#: Brute force is only run up to this size (it is ground truth, not a contender).
BRUTE_FORCE_N_MAX = 7

# Fixed color and marker per algorithm (categorical slots of the reference
# palette, in a fixed order; markers are the secondary encoding).
STYLE = {
    "dpccp": ("#257de0", "o"),
    "dpsize": ("#f47230", "s"),
    "goo": ("#00b894", "^"),
    "dp_left_deep": ("#f2a600", "D"),
    "brute_force": ("#ee7fac", "v"),
    "astar": ("#6a4ce2", "P"),
}
TEXT = "#191919"
TEXT_2 = "#666666"
GRID = "#e6e6e6"


@dataclass(frozen=True)
class Row:
    topology: str
    n: int
    seed: int
    algorithm: str
    cost: float
    optimal_cost: float
    relative_cost: float
    plans_considered: int
    pairs_tested: int
    elapsed_seconds: float


def run_benchmark(
    topologies: Iterable[str] = DEFAULT_TOPOLOGIES,
    n_min: int = DEFAULT_N_MIN,
    n_max: int | dict[str, int] | None = None,
    seeds: int = DEFAULT_SEEDS,
    algorithms: Iterable[str] | None = None,
    repeats: int = DEFAULT_REPEATS,
    progress: bool = False,
) -> list[Row]:
    names = list(algorithms) if algorithms else [a for a in algos.available()]
    rows: list[Row] = []
    for topology in topologies:
        if n_max is None:
            top = DEFAULT_N_MAX.get(topology, 12)
        elif isinstance(n_max, dict):
            top = n_max[topology]
        else:
            top = n_max
        for n in range(n_min, top + 1):
            start = time.perf_counter()
            for seed in range(seeds):
                graph = generate(topology, n, seed=seed)
                optimum = algos.get("dpccp")(graph, COut(graph)).cost
                for name in names:
                    if name == "brute_force" and n > BRUTE_FORCE_N_MAX:
                        continue
                    results = [algos.run(name, graph, COut(graph)) for _ in range(repeats)]
                    r = results[0]
                    rows.append(
                        Row(
                            topology=topology,
                            n=n,
                            seed=seed,
                            algorithm=name,
                            cost=r.plan.cost,
                            optimal_cost=optimum,
                            relative_cost=r.plan.cost / optimum if optimum > 0 else 1.0,
                            plans_considered=r.plans_considered,
                            pairs_tested=r.pairs_tested,
                            elapsed_seconds=statistics.median(x.elapsed_seconds for x in results),
                        )
                    )
            if progress:
                print(f"  {topology:<7} n={n:<3} {time.perf_counter() - start:7.2f}s", flush=True)
    return rows


def write_csv(rows: list[Row], path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=list(Row.__dataclass_fields__))
        writer.writeheader()
        for row in rows:
            d = asdict(row)
            d["elapsed_seconds"] = f"{row.elapsed_seconds:.6g}"
            d["relative_cost"] = f"{row.relative_cost:.10g}"
            writer.writerow(d)


def read_csv(path: Path) -> list[Row]:
    with open(path, encoding="utf-8") as f:
        return [
            Row(
                topology=d["topology"],
                n=int(d["n"]),
                seed=int(d["seed"]),
                algorithm=d["algorithm"],
                cost=float(d["cost"]),
                optimal_cost=float(d["optimal_cost"]),
                relative_cost=float(d["relative_cost"]),
                plans_considered=int(d["plans_considered"]),
                pairs_tested=int(d["pairs_tested"]),
                elapsed_seconds=float(d["elapsed_seconds"]),
            )
            for d in csv.DictReader(f)
        ]


def aggregate(rows: list[Row], value: str) -> dict[tuple[str, str], dict[int, list[float]]]:
    """(topology, algorithm) -> n -> list of values over seeds."""
    out: dict[tuple[str, str], dict[int, list[float]]] = defaultdict(lambda: defaultdict(list))
    for r in rows:
        out[(r.topology, r.algorithm)][r.n].append(float(getattr(r, value)))
    return out


def summary_table(rows: list[Row]) -> list[dict[str, object]]:
    """Per topology and algorithm at the largest n: median time, mean and max relative cost."""
    agg_t = aggregate(rows, "elapsed_seconds")
    agg_c = aggregate(rows, "relative_cost")
    out = []
    for (topology, algo), by_n in sorted(agg_t.items()):
        n = max(by_n)
        costs = agg_c[(topology, algo)][n]
        out.append(
            {
                "topology": topology,
                "algorithm": algo,
                "n": n,
                "median_ms": statistics.median(by_n[n]) * 1000,
                "mean_relative_cost": statistics.fmean(costs),
                "max_relative_cost": max(costs),
            }
        )
    return out


# ------------------------------------------------------------------ plotting
def _style_axes(ax) -> None:  # type: ignore[no-untyped-def]
    ax.grid(True, color=GRID, linewidth=1, linestyle="-")
    ax.set_axisbelow(True)
    for side in ("top", "right"):
        ax.spines[side].set_visible(False)
    for side in ("left", "bottom"):
        ax.spines[side].set_color(GRID)
    ax.tick_params(colors=TEXT_2, labelsize=9)
    ax.xaxis.label.set_color(TEXT_2)
    ax.yaxis.label.set_color(TEXT_2)
    ax.title.set_color(TEXT)


def _ordered(algorithms: Iterable[str]) -> list[str]:
    return sorted(set(algorithms), key=lambda a: list(STYLE).index(a) if a in STYLE else 99)


def plot_results(rows: list[Row], out_dir: Path) -> list[Path]:
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from matplotlib.ticker import NullFormatter, ScalarFormatter

    out_dir.mkdir(parents=True, exist_ok=True)
    topologies = list(dict.fromkeys(r.topology for r in rows))
    paths = []

    def grid(title: str):  # type: ignore[no-untyped-def]
        cols = 2 if len(topologies) > 1 else 1
        rows_ = (len(topologies) + cols - 1) // cols
        fig, axes = plt.subplots(rows_, cols, figsize=(10, 3.6 * rows_), squeeze=False)
        fig.suptitle(title, color=TEXT, fontsize=13, x=0.01, ha="left")
        for ax in axes.flat[len(topologies) :]:
            ax.set_visible(False)
        return fig, list(axes.flat)

    def finish(fig, axes, path: Path) -> None:  # type: ignore[no-untyped-def]
        handles, labels = [], []
        for ax in axes:
            for h, label in zip(*ax.get_legend_handles_labels(), strict=True):
                if label not in labels:
                    handles.append(h)
                    labels.append(label)
        fig.legend(
            handles,
            labels,
            loc="lower center",
            ncol=len(labels),
            frameon=False,
            fontsize=9,
            labelcolor=TEXT,
        )
        fig.tight_layout(rect=(0, 0.05, 1, 0.95))
        fig.savefig(path, dpi=150, facecolor="white")
        plt.close(fig)
        paths.append(path)

    def line(ax, algo: str, by_n: dict[int, list[float]], fn) -> None:  # type: ignore[no-untyped-def]
        color, marker = STYLE.get(algo, ("#666666", "o"))
        ns = sorted(by_n)
        ax.plot(
            ns,
            [fn(by_n[n]) for n in ns],
            color=color,
            marker=marker,
            markersize=5,
            linewidth=2,
            solid_capstyle="round",
            markeredgecolor="white",
            markeredgewidth=1,
            label=algo,
        )

    # 1. optimization time
    agg = aggregate(rows, "elapsed_seconds")
    fig, axes = grid("Optimization time vs number of relations (median over seeds)")
    for ax, topology in zip(axes, topologies, strict=False):
        for algo in _ordered(a for (t, a) in agg if t == topology):
            line(
                ax,
                algo,
                {n: [v * 1000 for v in vs] for n, vs in agg[(topology, algo)].items()},
                statistics.median,
            )
        ax.set_yscale("log")
        ax.set_title(topology, loc="left", fontsize=11)
        ax.set_xlabel("relations (n)")
        ax.set_ylabel("time (ms, log scale)")
        _style_axes(ax)
    finish(fig, axes, out_dir / "time_vs_n.png")

    # 2. plan quality of the non-exact algorithms
    agg = aggregate(rows, "relative_cost")
    fig, axes = grid("Plan cost relative to the optimum (line: mean over seeds, band: min to max)")
    for ax, topology in zip(axes, topologies, strict=False):
        for algo in _ordered(a for (t, a) in agg if t == topology):
            if algo in algos.EXACT or algo == "astar":  # astar equals dp_left_deep
                continue
            by_n = agg[(topology, algo)]
            ns = sorted(by_n)
            color, _ = STYLE.get(algo, ("#666666", "o"))
            ax.fill_between(
                ns,
                [min(by_n[n]) for n in ns],
                [max(by_n[n]) for n in ns],
                color=color,
                alpha=0.12,
                linewidth=0,
            )
            line(ax, algo, by_n, statistics.fmean)
        ax.axhline(1.0, color=TEXT_2, linewidth=1.5, linestyle=(0, (6, 4)), zorder=1)
        ax.annotate(
            "optimum = 1",
            xy=(0, 1),
            xycoords=("axes fraction", "data"),
            xytext=(4, -11),
            textcoords="offset points",
            ha="left",
            color=TEXT_2,
            fontsize=8,
        )
        values = [
            v
            for (t, a), by_n in agg.items()
            if t == topology and a not in algos.EXACT
            for vs in by_n.values()
            for v in vs
        ]
        ax.set_yscale("log")
        ax.set_ylim(0.85, max(2.0, max(values, default=1.0) * 1.3))
        ax.yaxis.set_major_formatter(ScalarFormatter())
        ax.yaxis.set_minor_formatter(NullFormatter())
        ax.set_title(topology, loc="left", fontsize=11)
        ax.set_xlabel("relations (n)")
        ax.set_ylabel("cost / optimal cost (log)")
        _style_axes(ax)
    finish(fig, axes, out_dir / "relative_cost_vs_n.png")

    # 3. enumeration work of the two exact DPs
    agg = aggregate(rows, "pairs_tested")
    fig, axes = grid("Pairs of sub-plans tested: DPsize vs DPccp (seed-independent)")
    for ax, topology in zip(axes, topologies, strict=False):
        for algo in ("dpccp", "dpsize"):
            if (topology, algo) in agg:
                line(ax, algo, agg[(topology, algo)], statistics.median)
        ax.set_yscale("log")
        ax.set_title(topology, loc="left", fontsize=11)
        ax.set_xlabel("relations (n)")
        ax.set_ylabel("pairs tested (log)")
        _style_axes(ax)
    finish(fig, axes, out_dir / "pairs_tested_vs_n.png")
    return paths


# ---------------------------------------------------------------------- CLI
def add_parser(sub: argparse._SubParsersAction) -> None:
    p = sub.add_parser(
        "bench",
        help="benchmark algorithms on synthetic query graphs",
        description="With no options, reproduces the committed results in results/.",
    )
    p.add_argument(
        "--topology",
        action="append",
        choices=["chain", "cycle", "star", "clique", "random"],
        help="repeatable; default: chain, cycle, star, clique",
    )
    p.add_argument("--n-min", type=int, default=DEFAULT_N_MIN)
    p.add_argument("--n-max", type=int, default=None, help=f"default per topology: {DEFAULT_N_MAX}")
    p.add_argument("--seeds", type=int, default=DEFAULT_SEEDS)
    p.add_argument("--repeats", type=int, default=DEFAULT_REPEATS)
    p.add_argument("--algo", action="append", choices=algos.available())
    p.add_argument("--out", default="results", help="output directory (default: results)")
    p.add_argument(
        "--plot-only", action="store_true", help="redraw the figures from an existing bench.csv"
    )
    p.set_defaults(func=cmd_bench)


def cmd_bench(args: argparse.Namespace) -> int:
    out = Path(args.out)
    csv_path = out / "bench.csv"
    if args.plot_only:
        rows = read_csv(csv_path)
    else:
        rows = run_benchmark(
            topologies=args.topology or DEFAULT_TOPOLOGIES,
            n_min=args.n_min,
            n_max=args.n_max,
            seeds=args.seeds,
            algorithms=args.algo,
            repeats=args.repeats,
            progress=True,
        )
        write_csv(rows, csv_path)
        print(f"wrote {csv_path} ({len(rows)} rows)")
    for path in plot_results(rows, out / "figures"):
        print(f"wrote {path}")
    print()
    print(
        f"{'topology':<9}{'algorithm':<14}{'n':>4}{'median ms':>12}{'mean rel':>10}{'max rel':>10}"
    )
    for s in summary_table(rows):
        print(
            f"{s['topology']:<9}{s['algorithm']:<14}{s['n']:>4}{s['median_ms']:>12.3f}"
            f"{s['mean_relative_cost']:>10.3f}{s['max_relative_cost']:>10.3f}"
        )
    return 0
