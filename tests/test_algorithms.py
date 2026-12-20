import random

import pytest
from helpers import assert_valid_plan, rel_close

from joinviz import algos
from joinviz.algos import brute_force
from joinviz.cost import CostModel, COut
from joinviz.graph import QueryGraph
from joinviz.plans import Plan
from joinviz.synth import generate

HEURISTIC_AND_DP = ["dp_left_deep", "dpsize", "goo"]


def random_graphs(count: int, seed: int = 2026, n_min: int = 3, n_max: int = 8):
    rng = random.Random(seed)
    for k in range(count):
        n = rng.randint(n_min, n_max)
        topology = rng.choice(["random", "random", "chain", "star", "cycle", "clique"])
        yield generate(topology, n, seed=k)


def test_known_example() -> None:
    # Joining b with c first is the only cheap order.
    g = QueryGraph.build(
        {"a": 1000, "b": 1000, "c": 10},
        [("a", "b", 0.01), ("b", "c", 0.001)],
    )
    cm = COut(g)
    for name in ["brute_force", "dp_left_deep", "dpsize", "goo"]:
        plan = algos.get(name)(g, cm)
        assert plan.canonical() == cm.plan_from_structure(("a", ("b", "c"))).canonical(), name


@pytest.mark.parametrize("name", ["brute_force", *HEURISTIC_AND_DP])
def test_single_and_two_relations(name: str) -> None:
    g1 = QueryGraph.build({"a": 5}, [])
    assert algos.get(name)(g1, COut(g1)).is_leaf
    g2 = QueryGraph.build({"a": 5, "b": 7}, [("a", "b", 0.5)])
    plan = algos.get(name)(g2, COut(g2))
    assert plan.cost == pytest.approx(17.5)


@pytest.mark.parametrize("name", ["brute_force", *HEURISTIC_AND_DP])
def test_disconnected_graph_rejected(name: str) -> None:
    g = QueryGraph.build({"a": 1, "b": 1}, [])
    with pytest.raises(ValueError, match="not connected"):
        algos.get(name)(g, COut(g))


def test_run_reports_stats() -> None:
    g = generate("chain", 5, seed=0)
    res = algos.run("dpsize", g, COut(g))
    assert res.algorithm == "dpsize"
    assert res.plans_considered > 0 and res.pairs_tested >= res.plans_considered
    assert res.elapsed_seconds >= 0
    with pytest.raises(ValueError):
        algos.get("nope")


def test_brute_force_tree_counts() -> None:
    # Unordered bushy trees: a chain of n relations has Catalan(n-1) trees,
    # a clique (2n-3)!! trees.
    cm_chain = COut(generate("chain", 5))
    assert len(brute_force.all_trees(cm_chain.graph, cm_chain)) == 14
    cm_clique = COut(generate("clique", 5))
    assert len(brute_force.all_trees(cm_clique.graph, cm_clique)) == 105


@pytest.mark.parametrize("graph", list(random_graphs(200)), ids=lambda g: f"n{g.n}")
def test_property_dp_matches_brute_force(graph: QueryGraph) -> None:
    cm = COut(graph)
    truth = brute_force.optimize(graph, cm)
    truth_left_deep = brute_force.optimize(graph, cm, left_deep=True)
    assert_valid_plan(truth, graph, cm)

    dps = algos.get("dpsize")(graph, cm)
    assert_valid_plan(dps, graph, cm)
    assert rel_close(dps.cost, truth.cost)

    ld = algos.get("dp_left_deep")(graph, cm)
    assert_valid_plan(ld, graph, cm)
    assert ld.is_left_deep()
    assert rel_close(ld.cost, truth_left_deep.cost)

    greedy = algos.get("goo")(graph, cm)
    assert_valid_plan(greedy, graph, cm)
    assert greedy.cost >= truth.cost * (1 - 1e-9)


class AsymmetricCost(CostModel):
    """Hash-join-like toy model: building on the left input costs twice as much."""

    name = "asym"
    symmetric = False

    def join_cost(self, left: Plan, right: Plan) -> float:
        return 2 * left.cardinality + right.cardinality


@pytest.mark.parametrize("seed", range(20))
def test_asymmetric_cost_model(seed: int) -> None:
    g = generate("random", 6, seed=seed)
    cm = AsymmetricCost(g)
    truth = brute_force.optimize(g, cm)
    dps = algos.get("dpsize")(g, cm)
    assert rel_close(dps.cost, truth.cost)
    ld = algos.get("dp_left_deep")(g, cm)
    assert rel_close(ld.cost, brute_force.optimize(g, cm, left_deep=True).cost)
    assert algos.get("goo")(g, cm).cost >= truth.cost * (1 - 1e-9)
