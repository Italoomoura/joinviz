"""PostgreSQL integration. Unit tests run everywhere; tests marked ``pg`` need a
database and run only when JOINVIZ_PG_DSN is set (see docker-compose.yml)."""

import json
import os
from pathlib import Path

import pytest

from joinviz import algos, pg
from joinviz.cost import COut
from joinviz.parser import parse_sql

ROOT = Path(__file__).parent.parent
DSN = os.environ.get("JOINVIZ_PG_DSN")
needs_pg = pytest.mark.skipif(not DSN, reason="set JOINVIZ_PG_DSN to run PostgreSQL tests")


def test_join_tree_from_explain_json() -> None:
    plan = json.loads((ROOT / "tests" / "data" / "pg_plan_bushy.json").read_text())
    assert pg.join_tree(plan) == (("r1", "r0"), ("r3", "r2"))


def test_join_tree_errors() -> None:
    with pytest.raises(ValueError):
        pg.join_tree({"Node Type": "Hash Join", "Plans": [{"Node Type": "Seq Scan"}]})
    with pytest.raises(ValueError):
        pg.join_tree({"Node Type": "Append", "Plans": []})


def test_ndistinct() -> None:
    assert pg.ndistinct(50, 1000) == 50
    assert pg.ndistinct(-0.5, 1000) == 500


def test_committed_dataset_matches_generator() -> None:
    assert (ROOT / "docker" / "initdb" / "01_dataset.sql").read_text() == pg.dataset_sql()
    assert (ROOT / "examples" / "synthetic.sql").read_text() == pg.dataset_query()


def test_dataset_domains_match_selectivities() -> None:
    sql = pg.dataset_sql()
    g = pg.dataset_graph()
    for e in g.edges:
        d = round(1 / e.selectivity)
        assert f"floor(random() * {d})::int AS c{e.right}" in sql


def test_forced_sql_left_deep_and_bushy() -> None:
    parsed = parse_sql(
        "SELECT COUNT(*) FROM r0 AS a, r1 AS b, r2 AS c WHERE a.x = b.x AND b.y = c.y AND c.z > 1"
    )
    g = parsed.to_graph()
    cm = COut(g)
    ld = pg.forced_sql(parsed, g, cm.plan_from_structure((("a", "b"), "c")))
    assert ld == (
        "SELECT COUNT(*)\nFROM r0 AS a JOIN r1 AS b ON a.x = b.x "
        "JOIN r2 AS c ON b.y = c.y\nWHERE c.z > 1"
    )
    bushy = pg.forced_sql(parsed, g, cm.plan_from_structure(("a", ("b", "c"))))
    assert bushy == (
        "SELECT COUNT(*)\nFROM r0 AS a JOIN (r1 AS b JOIN r2 AS c ON b.y = c.y) "
        "ON a.x = b.x\nWHERE c.z > 1"
    )


def test_compare_pg_without_server(capsys) -> None:
    from joinviz.cli import main

    pytest.importorskip("psycopg")
    code = main(
        [
            "compare-pg",
            str(ROOT / "examples" / "synthetic.sql"),
            "--dsn",
            "postgresql://nobody:x@127.0.0.1:1/none",
        ]
    )
    assert code == 2
    assert "cannot connect" in capsys.readouterr().err


def test_pg_dataset_cli(capsys) -> None:
    from joinviz.cli import main

    assert main(["pg-dataset"]) == 0
    assert "CREATE TABLE r0" in capsys.readouterr().out
    assert main(["pg-dataset", "--query"]) == 0
    assert "SELECT COUNT(*)" in capsys.readouterr().out


# ------------------------------------------------------------ with database
@pytest.fixture(scope="module")
def conn():
    psycopg = pytest.importorskip("psycopg")
    with psycopg.connect(DSN, autocommit=True) as c:
        if c.execute("SELECT to_regclass('r5')").fetchone()[0] is None:
            c.execute(pg.dataset_sql())
        yield c


@needs_pg
def test_read_stats_close_to_model(conn) -> None:
    parsed = parse_sql(pg.dataset_query())
    stats = pg.read_stats(conn, parsed)
    model = pg.dataset_graph()
    for r in model.relations:
        assert stats.cardinalities[r.name] == pytest.approx(r.cardinality, rel=0.05)
    for e in model.edges:
        a, b = model.relations[e.left].name, model.relations[e.right].name
        # 1 / max(ndistinct) can only overestimate the true 1 / D: a column with
        # fewer rows than D distinct values never shows all of them. Sampling
        # noise allows a small underestimate.
        est = stats.joins[frozenset((a, b))]
        assert 0.8 * e.selectivity <= est <= 3 * e.selectivity, (a, b, est, e.selectivity)


@needs_pg
def test_forced_orders_keep_their_shape(conn) -> None:
    sql = pg.dataset_query()
    parsed = parse_sql(sql)
    graph = parsed.to_graph(pg.read_stats(conn, parsed))
    cm = COut(graph)
    pg_tree = cm.plan_from_structure(pg.join_tree(pg.explain(conn, sql)))
    assert sorted(pg_tree.leaves()) == list(range(graph.n))
    for name in ["dpccp", "goo", "dp_left_deep"]:
        plan = algos.get(name)(graph, cm)
        forced = pg.forced_sql(parsed, graph, plan)
        assert pg.forced_plan_matches(conn, forced, plan, graph), name


@needs_pg
def test_time_query(conn) -> None:
    t = pg.time_query(conn, "SELECT COUNT(*) FROM r0", repeats=2, timeout_s=10)
    assert t.median_ms is not None and len(t.runs_ms) == 2 and t.timeouts == 0
    slow = "SELECT COUNT(*) FROM r1 a, r1 b"  # 8e10 rows: must time out
    t = pg.time_query(conn, slow, repeats=2, timeout_s=0.2, force_order=False)
    assert t.median_ms is None and t.timeouts >= 1


@needs_pg
def test_compare_pg_cli(capsys) -> None:
    from joinviz.cli import main

    args = [
        "compare-pg",
        str(ROOT / "examples" / "synthetic.sql"),
        "--dsn",
        DSN,
        "--time",
        "--repeats",
        "1",
        "--algo",
        "dpccp",
        "--algo",
        "goo",
    ]
    assert main(args) == 0
    out = capsys.readouterr().out
    assert "PostgreSQL's join order" in out and "postgresql" in out and "goo" in out


@needs_pg
def test_app_shows_postgres_plan(monkeypatch) -> None:
    pytest.importorskip("streamlit")
    from streamlit.testing.v1 import AppTest

    monkeypatch.setenv("JOINVIZ_PG_DSN", DSN)
    at = AppTest.from_file(str(ROOT / "app" / "streamlit_app.py"), default_timeout=60).run()
    at.selectbox(key="example").select("Synthetic 6-table cycle (Docker dataset)").run()
    assert not at.exception
    assert any("PostgreSQL's join order" in m.value for m in at.markdown)
