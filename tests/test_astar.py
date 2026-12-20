import random

import pytest
from helpers import assert_valid_plan, rel_close

from joinviz import algos
from joinviz.algos import astar, brute_force
from joinviz.cost import COut
from joinviz.graph import QueryGraph, subsets
from joinviz.synth import generate


def _graphs(count: int, seed: int = 31, n_max: int = 9):
    rng = random.Random(seed)
    for k in range(count):
        n = rng.randint(2, n_max)
        topology = rng.choice(["random", "random", "chain", "star", "cycle", "clique"])
        yield generate(topology, n, seed=500 + k)


@pytest.mark.parametrize("graph", list(_graphs(200)), ids=lambda g: f"n{g.n}")
def test_astar_finds_the_left_deep_optimum(graph: QueryGraph) -> None:
    cm = COut(graph)
    plan = astar.optimize(graph, cm)
    assert_valid_plan(plan, graph, cm)
    assert plan.is_left_deep()
    assert rel_close(plan.cost, algos.get("dp_left_deep")(graph, cm).cost)
    if graph.n <= 7:
        assert rel_close(plan.cost, brute_force.optimize(graph, cm, left_deep=True).cost)


@pytest.mark.parametrize("seed", range(30))
def test_heuristic_is_admissible_and_consistent(seed: int) -> None:
    g = generate("random", 7, seed=seed)
    cm = COut(g)
    factors = astar.heuristic_factors(g, cm)
    full = g.all_mask
    # exact cost-to-go over left-deep extensions, by DP from the goal backwards
    to_go: dict[int, float] = {full: 0.0}
    connected = sorted(
        (s for s in subsets(full) if g.is_connected(s)), key=int.bit_count, reverse=True
    )
    for s in connected:
        if s == full:
            continue
        options = [
            cm.cardinality(s | 1 << r) + to_go[s | 1 << r]
            for r in range(g.n)
            if g.neighbors(s) >> r & 1
        ]
        to_go[s] = min(options)
    for s in connected:
        h = astar.lower_bound(g, cm, factors, s)
        assert h <= to_go[s] * (1 + 1e-9), "heuristic overestimates"
        for r in range(g.n):
            if g.neighbors(s) >> r & 1:
                t = s | 1 << r
                h_t = astar.lower_bound(g, cm, factors, t)
                assert h <= cm.cardinality(t) + h_t + 1e-9 * max(1.0, h), "not consistent"


def test_astar_expands_less_than_dp_on_chains() -> None:
    g = generate("chain", 14, seed=0)
    a = algos.run("astar", g, COut(g))
    d = algos.run("dp_left_deep", g, COut(g))
    assert rel_close(a.plan.cost, d.plan.cost)
    assert a.plans_considered <= d.plans_considered


def test_astar_rejects_other_cost_models_and_handles_trivial_graphs() -> None:
    from joinviz.cost import CostModel

    class Other(CostModel):
        def join_cost(self, left, right):  # type: ignore[no-untyped-def]
            return 1.0

    g = generate("chain", 3)
    with pytest.raises(ValueError, match="C_out"):
        astar.optimize(g, Other(g))
    g1 = QueryGraph.build({"a": 5}, [])
    assert astar.optimize(g1, COut(g1)).is_leaf
    assert "astar" in algos.available()
