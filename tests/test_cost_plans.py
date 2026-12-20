import pytest

from joinviz.cost import COut, make_cost_model
from joinviz.graph import QueryGraph


def chain3() -> QueryGraph:
    return QueryGraph.build({"a": 100, "b": 1000, "c": 10}, [("a", "b", 0.01), ("b", "c", 0.1)])


def test_cardinality_independence() -> None:
    g = chain3()
    cm = COut(g)
    m = g.mask_of
    assert cm.cardinality(m("a")) == 100
    assert cm.cardinality(m("ab")) == pytest.approx(100 * 1000 * 0.01)
    assert cm.cardinality(m("ac")) == pytest.approx(100 * 10)  # cross product
    assert cm.cardinality(m("abc")) == pytest.approx(100 * 1000 * 10 * 0.01 * 0.1)


def test_filter_selectivity_applies() -> None:
    g = QueryGraph.from_dict(
        {
            "relations": [
                {"name": "a", "cardinality": 100, "selectivity": 0.5},
                {"name": "b", "cardinality": 10},
            ],
            "edges": [{"left": "a", "right": "b", "selectivity": 0.1}],
        }
    )
    assert COut(g).cardinality(g.all_mask) == pytest.approx(50 * 10 * 0.1)


def test_c_out_includes_final_result() -> None:
    g = chain3()
    cm = COut(g)
    p1 = cm.plan_from_structure((("a", "b"), "c"))
    p2 = cm.plan_from_structure(("a", ("b", "c")))
    card_ab, card_bc = 1000.0, 1000.0
    final = cm.cardinality(g.all_mask)
    assert p1.cost == pytest.approx(card_ab + final)
    assert p2.cost == pytest.approx(card_bc + final)
    assert p1.cardinality == pytest.approx(final)


def test_plan_shape_helpers() -> None:
    g = chain3()
    cm = COut(g)
    ld = cm.plan_from_structure((("a", "b"), "c"))
    rd = cm.plan_from_structure(("a", ("b", "c")))
    assert ld.is_left_deep() and not rd.is_left_deep()
    assert ld.leaves() == [0, 1, 2]
    assert ld.depth() == 2
    assert len(ld.joins()) == 2
    assert ld.structure(g) == (("a", "b"), "c")
    assert ld.to_string(g) == "((a JOIN b) JOIN c)"
    swapped = cm.plan_from_structure(("c", ("b", "a")))
    assert swapped.canonical() == ld.canonical()
    assert ld.canonical() != rd.canonical()


def test_export_and_pretty() -> None:
    g = chain3()
    cm = COut(g)
    p = cm.plan_from_structure((("a", "b"), "c"))
    d = p.to_dict(g)
    assert d["join"][1] == {"relation": "c", "cardinality": 10.0, "cost": 0.0}
    dot = p.to_dot(g, title="test")
    assert dot.startswith("digraph plan {") and dot.count("->") == 4
    text = p.pretty(g)
    assert text.splitlines()[0].startswith("JOIN")
    assert "c  [rows=10]" in text


def test_evaluate_rebuilds_costs() -> None:
    g = chain3()
    p = COut(g).plan_from_structure((("a", "b"), "c"))
    assert COut(g).evaluate(p).cost == pytest.approx(p.cost)


def test_errors() -> None:
    g = chain3()
    cm = make_cost_model("c_out", g)
    with pytest.raises(ValueError):
        make_cost_model("nope", g)
    with pytest.raises(ValueError):
        cm.join(cm.leaf(0), cm.leaf(0))
    with pytest.raises(ValueError):
        cm.plan_from_structure(("a", "b", "c"))
