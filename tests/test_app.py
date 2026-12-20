from pathlib import Path

import pytest

pytest.importorskip("streamlit")
pytest.importorskip("altair")

from streamlit.testing.v1 import AppTest

from joinviz import bench, viz
from joinviz.cost import COut
from joinviz.synth import generate

APP = str(Path(__file__).parent.parent / "app" / "streamlit_app.py")


def test_app_default_example_runs() -> None:
    at = AppTest.from_file(APP, default_timeout=60).run()
    assert not at.exception
    assert any("Comparison" in s.value for s in at.subheader)
    assert len(at.dataframe) >= 1


@pytest.mark.parametrize(
    "example", ["Sales star schema (5 tables)", "Movies (IMDB-style, 7 tables)", "Write my own"]
)
def test_app_other_examples(example: str) -> None:
    at = AppTest.from_file(APP, default_timeout=60).run()
    at.selectbox(key="example").select(example).run()
    assert not at.exception


def test_app_reports_bad_sql() -> None:
    at = AppTest.from_file(APP, default_timeout=60).run()
    at.selectbox(key="example").select("Write my own").run()
    at.text_area(key="sql-Write my own").input("SELECT * FROM a LEFT JOIN b ON a.x = b.x").run()
    assert not at.exception
    assert any("inner joins" in e.value for e in at.error)


def test_app_benchmark_tab() -> None:
    at = AppTest.from_file(APP, default_timeout=120).run()
    at.button[0].click().run()
    assert not at.exception


def test_viz_helpers() -> None:
    g = generate("star", 6, seed=1)
    cm = COut(g)
    assert viz.query_graph_chart(g, cm).to_dict()
    pos = viz.circle_layout(g)
    assert pos[0] == (0.0, 0.0)  # the hub sits in the middle
    rows = bench.run_benchmark(topologies=["chain"], n_min=3, n_max=5, seeds=2, repeats=1)
    frame = viz.bench_frame(rows)
    assert set(frame["algorithm"]) >= {"dpccp", "goo"}
    assert viz.bench_time_chart(frame).to_dict()
    assert viz.bench_cost_chart(frame).to_dict()
