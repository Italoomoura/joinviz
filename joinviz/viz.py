"""Charts and tables for the Streamlit app (requires the ``app`` extra: altair, pandas)."""

from __future__ import annotations

import math
import statistics
from typing import TYPE_CHECKING

import altair as alt
import pandas as pd

from joinviz import algos
from joinviz.bench import STYLE, Row
from joinviz.cost import CostModel
from joinviz.graph import QueryGraph

if TYPE_CHECKING:
    from joinviz.algos import OptimizeResult

TEXT_2 = "#666666"
NODE = "#257de0"
EDGE = "#b3b3b3"


def circle_layout(graph: QueryGraph) -> dict[int, tuple[float, float]]:
    """Relations on a circle; a single hub (degree n-1, n > 3) goes in the middle."""
    n = graph.n
    if n == 1:
        return {0: (0.0, 0.0)}
    degrees = [bin(graph.adjacency(i)).count("1") for i in range(n)]
    hubs = [i for i in range(n) if degrees[i] == n - 1]
    center = hubs[0] if len(hubs) == 1 and n > 3 else None
    ring = [i for i in range(n) if i != center]
    pos = {}
    for k, i in enumerate(ring):
        angle = math.pi / 2 - 2 * math.pi * k / len(ring)
        pos[i] = (math.cos(angle), math.sin(angle))
    if center is not None:
        pos[center] = (0.0, 0.0)
    return pos


def query_graph_chart(graph: QueryGraph, cost_model: CostModel) -> alt.LayerChart:
    """Interactive drawing of the query graph: hover nodes and edges for details."""
    pos = circle_layout(graph)
    nodes = pd.DataFrame(
        [
            {
                "x": pos[i][0],
                "y": pos[i][1],
                "relation": r.name,
                "table": r.table or r.name,
                "rows": r.cardinality,
                "filter selectivity": r.selectivity,
                "rows after filters": cost_model.cardinality(1 << i),
                "filters": "; ".join(r.filters) or "none",
            }
            for i, r in enumerate(graph.relations)
        ]
    )
    edge_rows = []
    for e in graph.edges:
        (x1, y1), (x2, y2) = pos[e.left], pos[e.right]
        a, b = graph.relations[e.left].name, graph.relations[e.right].name
        info = {
            "edge": f"{a} -- {b}",
            "selectivity": e.selectivity,
            "label": f"{e.selectivity:.2g}",
            "predicates": "; ".join(e.predicates) or "-",
            "join rows (2 relations)": cost_model.cardinality(e.mask),
        }
        edge_rows.append(
            {**info, "x": x1, "y": y1, "x2": x2, "y2": y2, "mx": (x1 + x2) / 2, "my": (y1 + y2) / 2}
        )
    edges = pd.DataFrame(edge_rows)
    axis = alt.Axis(labels=False, ticks=False, grid=False, domain=False, title=None)
    scale = alt.Scale(domain=[-1.35, 1.35])
    x = alt.X("x:Q", axis=axis, scale=scale)
    y = alt.Y("y:Q", axis=axis, scale=scale)
    layers = []
    if not edges.empty:
        edge_tooltip = [
            "edge",
            alt.Tooltip("selectivity:Q", format=".3g"),
            "predicates",
            alt.Tooltip("join rows (2 relations):Q", format=",.4g"),
        ]
        layers.append(
            alt.Chart(edges)
            .mark_rule(strokeWidth=2, color=EDGE)
            .encode(x=x, y=y, x2="x2:Q", y2="y2:Q", tooltip=edge_tooltip)
        )
        layers.append(
            alt.Chart(edges)
            .mark_text(fontSize=11, color=TEXT_2, dy=-7)
            .encode(
                x=alt.X("mx:Q", axis=axis, scale=scale),
                y=alt.Y("my:Q", axis=axis, scale=scale),
                text="label:N",
                tooltip=edge_tooltip,
            )
        )
    node_tooltip = [
        "relation",
        "table",
        alt.Tooltip("rows:Q", format=",.0f"),
        alt.Tooltip("filter selectivity:Q", format=".3g"),
        alt.Tooltip("rows after filters:Q", format=",.4g"),
        "filters",
    ]
    layers.append(
        alt.Chart(nodes)
        .mark_circle(size=900, color=NODE, opacity=1, stroke="white", strokeWidth=2)
        .encode(x=x, y=y, tooltip=node_tooltip)
    )
    layers.append(
        alt.Chart(nodes)
        .mark_text(fontSize=12, color="white", fontWeight="bold")
        .encode(x=x, y=y, text="relation:N", tooltip=node_tooltip)
    )
    return alt.layer(*layers).properties(height=380).configure_view(stroke=None).interactive()


def results_frame(results: list[OptimizeResult]) -> pd.DataFrame:
    ref = algos.reference_cost(results)
    return pd.DataFrame(
        [
            {
                "algorithm": r.algorithm,
                "cost (C_out)": r.plan.cost,
                "relative to best": r.plan.cost / ref if ref > 0 else 1.0,
                "plans considered": r.plans_considered,
                "pairs tested": r.pairs_tested,
                "time (ms)": r.elapsed_seconds * 1000,
                "tree shape": "left-deep" if r.plan.is_left_deep() else "bushy",
            }
            for r in results
        ]
    )


def bench_frame(rows: list[Row]) -> pd.DataFrame:
    """Aggregate benchmark rows per (algorithm, n)."""
    df = pd.DataFrame([r.__dict__ for r in rows])
    if df.empty:
        return df
    grouped = df.groupby(["algorithm", "n"])
    out = grouped.agg(
        median_ms=("elapsed_seconds", lambda s: statistics.median(s) * 1000),
        mean_relative_cost=("relative_cost", "mean"),
        max_relative_cost=("relative_cost", "max"),
        plans_considered=("plans_considered", "median"),
    ).reset_index()
    return out


def _color_scale(names: list[str]) -> alt.Scale:
    ordered = [a for a in STYLE if a in names]
    return alt.Scale(domain=ordered, range=[STYLE[a][0] for a in ordered])


def bench_time_chart(frame: pd.DataFrame) -> alt.Chart:
    names = sorted(frame["algorithm"].unique())
    return (
        alt.Chart(frame)
        .mark_line(point=alt.OverlayMarkDef(size=60, filled=True), strokeWidth=2)
        .encode(
            x=alt.X("n:Q", title="relations (n)", axis=alt.Axis(tickMinStep=1)),
            y=alt.Y("median_ms:Q", title="time (ms, log scale)", scale=alt.Scale(type="log")),
            color=alt.Color(
                "algorithm:N", scale=_color_scale(names), legend=alt.Legend(orient="bottom")
            ),
            shape=alt.Shape("algorithm:N", legend=None),
            tooltip=["algorithm", "n", alt.Tooltip("median_ms:Q", format=".3f")],
        )
        .properties(height=320, title="Optimization time (median over seeds)")
    )


def bench_cost_chart(frame: pd.DataFrame) -> alt.Chart:
    data = frame[~frame["algorithm"].isin([*algos.EXACT, "astar"])]
    names = sorted(data["algorithm"].unique())
    base = alt.Chart(data).encode(
        x=alt.X("n:Q", title="relations (n)", axis=alt.Axis(tickMinStep=1)),
        color=alt.Color(
            "algorithm:N", scale=_color_scale(names), legend=alt.Legend(orient="bottom")
        ),
    )
    band = base.mark_area(opacity=0.12).encode(
        y=alt.Y("mean_relative_cost:Q", title="cost / optimal cost", scale=alt.Scale(type="log")),
        y2="max_relative_cost:Q",
    )
    lines = base.mark_line(point=alt.OverlayMarkDef(size=60, filled=True), strokeWidth=2).encode(
        y="mean_relative_cost:Q",
        shape=alt.Shape("algorithm:N", legend=None),
        tooltip=[
            "algorithm",
            "n",
            alt.Tooltip("mean_relative_cost:Q", format=".3f"),
            alt.Tooltip("max_relative_cost:Q", format=".3f"),
        ],
    )
    rule = (
        alt.Chart(pd.DataFrame({"y": [1.0]}))
        .mark_rule(strokeDash=[6, 4], strokeWidth=1.5, color=TEXT_2)
        .encode(y="y:Q")
    )
    return (rule + band + lines).properties(
        height=320, title="Plan cost relative to the optimum (line: mean, band: up to max)"
    )
