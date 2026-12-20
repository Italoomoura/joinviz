"""joinviz Streamlit app. Run with: streamlit run app/streamlit_app.py

Works without a database. If a PostgreSQL connection string is set in the
JOINVIZ_PG_DSN environment variable, the Comparison view also shows the plan
PostgreSQL chooses.
"""

from __future__ import annotations

import hashlib
import os
from pathlib import Path

import pandas as pd
import streamlit as st

from joinviz import algos, bench, viz
from joinviz.cost import COut
from joinviz.graph import JoinEdge, QueryGraph, Relation
from joinviz.parser import Stats, UnsupportedQueryError, parse_sql

EXAMPLES_DIR = Path(__file__).resolve().parent.parent / "examples"
EXAMPLES = {
    "Chain of 5 tables": "chain",
    "Movies (IMDB-style, 7 tables)": "movies",
    "Sales star schema (5 tables)": "sales_star",
    "Synthetic 6-table cycle (Docker dataset)": "synthetic",
}

HOW_TO_READ = """
**How to read this.** A query that joins several tables can join them in many orders,
and the number of orders grows explosively with the number of tables. Each order produces
different intermediate results, so a bad order can be orders of magnitude slower than a good
one. The *query graph* shows tables as nodes and join predicates as edges, labelled with
their selectivity (the fraction of row pairs that survive the join). Each algorithm proposes
a *join tree*: leaves are tables, inner nodes are joins, and the cost here (C_out) is the
total number of rows produced by all joins. Exact algorithms (DPsize, DPccp, brute force)
find the cheapest tree under this model; greedy GOO and left-deep DP are faster or more
restricted and may be worse.
"""


def main() -> None:
    st.set_page_config(page_title="joinviz: join ordering visualizer", layout="wide")
    st.title("joinviz")
    st.caption("Join ordering visualizer and benchmark")
    with st.expander("How to read this", expanded=True):
        st.markdown(HOW_TO_READ)
    tab_opt, tab_bench = st.tabs(["Optimize a query", "Benchmark"])
    with tab_opt:
        optimize_view()
    with tab_bench:
        benchmark_view()


# ------------------------------------------------------------------ optimize
def load_example(key: str) -> tuple[str, Stats]:
    sql = (EXAMPLES_DIR / f"{key}.sql").read_text(encoding="utf-8")
    stats = Stats.from_yaml(EXAMPLES_DIR / f"{key}.yaml")
    return sql, stats


def optimize_view() -> None:
    st.subheader("1. Input")
    choice = st.selectbox("Example query", [*EXAMPLES, "Write my own"], key="example")
    if choice in EXAMPLES:
        default_sql, stats = load_example(EXAMPLES[choice])
    else:
        default_sql, stats = "SELECT *\nFROM a\nJOIN b ON a.id = b.a_id\n", Stats()
    sql = st.text_area(
        "SQL (inner equi-joins only)", value=default_sql, height=220, key=f"sql-{choice}"
    )
    try:
        parsed = parse_sql(sql)
        graph = parsed.to_graph(stats)
    except UnsupportedQueryError as e:
        st.error(f"Cannot use this query: {e}")
        return

    graph = edit_statistics(graph, key=hashlib.sha1(f"{choice}|{sql}".encode()).hexdigest())
    if graph is None:
        return
    if not graph.is_connected_graph():
        st.error(
            "The query graph is not connected: every table must be reachable through "
            "join predicates (joinviz does not build cross products)."
        )
        return

    defaults = algos.default_algorithms(graph)
    names = st.multiselect(
        "Algorithms",
        list(algos.available()),
        default=defaults,
        help="Brute force is limited to small queries.",
    )
    too_big = [a for a in names if graph.n > algos.MAX_RELATIONS.get(a, 10**9)]
    if too_big:
        st.warning(f"Skipping {', '.join(too_big)}: too many relations.")
        names = [a for a in names if a not in too_big]
    cost_model = COut(graph)

    st.subheader("2. Query graph")
    st.caption("Hover a table or an edge for details; drag to pan, scroll to zoom.")
    st.altair_chart(viz.query_graph_chart(graph, cost_model), use_container_width=True)

    if not names:
        st.info("Select at least one algorithm.")
        return
    results = algos.run_many(names, graph, cost_model)

    st.subheader("3. Comparison")
    frame = viz.results_frame(results)
    st.dataframe(
        frame,
        hide_index=True,
        use_container_width=True,
        column_config={
            "cost (C_out)": st.column_config.NumberColumn(format="%.4g"),
            "relative to best": st.column_config.NumberColumn(format="%.3f"),
            "time (ms)": st.column_config.NumberColumn(format="%.3f"),
        },
    )
    st.caption(
        "Relative cost is measured against the optimum when an exact algorithm ran. "
        "Times are single runs in this browser session's server and vary."
    )
    postgres_view(sql, graph, cost_model)

    st.subheader("4. Plans")
    cols = st.columns(min(len(results), 3))
    for k, r in enumerate(results):
        with cols[k % len(cols)]:
            st.markdown(
                f"**{r.algorithm}**  \ncost {r.plan.cost:.4g} · "
                f"{r.plans_considered} plans · {r.elapsed_seconds * 1000:.2f} ms"
            )
            st.graphviz_chart(r.plan.to_dot(graph))
            with st.expander("Text form"):
                st.code(r.plan.pretty(graph), language=None)


def edit_statistics(graph: QueryGraph, key: str) -> QueryGraph | None:
    """Editable tables of cardinalities and selectivities; returns the edited graph."""
    rel_df = pd.DataFrame(
        [
            {
                "relation": r.name,
                "table": r.table or r.name,
                "rows": r.cardinality,
                "filter selectivity": r.selectivity,
            }
            for r in graph.relations
        ]
    )
    edge_df = pd.DataFrame(
        [
            {
                "left": graph.relations[e.left].name,
                "right": graph.relations[e.right].name,
                "selectivity": e.selectivity,
                "predicates": "; ".join(e.predicates),
            }
            for e in graph.edges
        ],
        columns=["left", "right", "selectivity", "predicates"],
    )
    c1, c2 = st.columns(2)
    with c1:
        st.markdown("Cardinalities (edit the numbers)")
        rel_edit = st.data_editor(
            rel_df,
            key=f"rels-{key}",
            hide_index=True,
            disabled=["relation", "table"],
            use_container_width=True,
            column_config={
                "rows": st.column_config.NumberColumn(min_value=0.0, format="%.0f"),
                "filter selectivity": st.column_config.NumberColumn(
                    min_value=1e-12, max_value=1.0, format="%.3g"
                ),
            },
        )
    with c2:
        st.markdown("Join selectivities")
        edge_edit = st.data_editor(
            edge_df,
            key=f"edges-{key}",
            hide_index=True,
            disabled=["left", "right", "predicates"],
            use_container_width=True,
            column_config={
                "selectivity": st.column_config.NumberColumn(
                    min_value=1e-15, max_value=1.0, format="%.3g"
                ),
            },
        )
    try:
        rels = [
            Relation(
                row["relation"],
                float(row["rows"]),
                float(row["filter selectivity"]),
                table=row["table"],
                filters=old.filters,
            )
            for row, old in zip(rel_edit.to_dict("records"), graph.relations, strict=True)
        ]
        edges = [
            JoinEdge(old.left, old.right, float(row["selectivity"]), old.predicates)
            for row, old in zip(edge_edit.to_dict("records"), graph.edges, strict=True)
        ]
        return QueryGraph(rels, edges)
    except (ValueError, TypeError) as e:
        st.error(f"Invalid statistics: {e}")
        return None


def postgres_view(sql: str, graph: QueryGraph, cost_model: COut) -> None:
    dsn = os.environ.get("JOINVIZ_PG_DSN")
    if not dsn:
        st.caption(
            "No database connected. Set JOINVIZ_PG_DSN to also show PostgreSQL's plan "
            "(see the README)."
        )
        return
    try:
        from joinviz import pg
    except ImportError:
        st.caption("PostgreSQL support is not installed (pip install 'joinviz[pg]').")
        return
    try:
        plan = pg.postgres_plan(dsn, sql, graph, cost_model)
    except Exception as e:  # show any database problem instead of crashing the app
        st.warning(f"Could not get PostgreSQL's plan: {e}")
        return
    st.markdown(f"**PostgreSQL's join order**, costed with our model: {plan.cost:.4g}")
    st.graphviz_chart(plan.to_dot(graph))


# ----------------------------------------------------------------- benchmark
def benchmark_view() -> None:
    st.markdown(
        "Random query graphs of a chosen shape (seeded, so every run gives the same graphs). "
        "DPccp provides the optimum that other algorithms are compared against."
    )
    c1, c2, c3 = st.columns(3)
    topology = c1.selectbox("Topology", ["chain", "cycle", "star", "clique", "random"])
    limit = {"clique": 11, "star": 13}.get(topology, 15)
    n_range = c2.slider("Number of relations", 3, limit, (3, min(9, limit)))
    seeds = c3.number_input("Random seeds", min_value=1, max_value=10, value=3)
    names = st.multiselect(
        "Algorithms",
        [a for a in algos.available() if a != "brute_force"],
        default=["dpccp", "dpsize", "goo", "dp_left_deep"],
        key="bench-algos",
    )
    if not st.button("Run benchmark", type="primary"):
        st.caption("The committed full benchmark is in results/ in the repository.")
        return
    if "dpccp" not in names:
        names = ["dpccp", *names]
    with st.spinner("Running..."):
        rows = bench.run_benchmark(
            topologies=[topology],
            n_min=n_range[0],
            n_max=n_range[1],
            seeds=int(seeds),
            algorithms=names,
            repeats=1,
        )
    frame = viz.bench_frame(rows)
    c1, c2 = st.columns(2)
    c1.altair_chart(viz.bench_time_chart(frame), use_container_width=True)
    c2.altair_chart(viz.bench_cost_chart(frame), use_container_width=True)
    st.dataframe(frame, hide_index=True, use_container_width=True)


if __name__ == "__main__":
    main()
