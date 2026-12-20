import random

import pytest
from helpers import assert_valid_plan, rel_close

from joinviz import algos
from joinviz.algos import brute_force, dpccp
from joinviz.cost import COut
from joinviz.graph import QueryGraph, subsets
from joinviz.synth import generate

FORMULAS = {
    "chain": lambda n: (n**3 - n) // 6,
    "star": lambda n: (n - 1) * 2 ** (n - 2),
    "clique": lambda n: (3**n - 2 ** (n + 1) + 1) // 2,
}


def brute_force_ccp_count(graph: QueryGraph) -> int:
    """Count unordered csg-cmp-pairs by testing every pair of disjoint subsets."""
    count = 0
    for s in range(1, graph.all_mask + 1):
        low = s & -s
        for s1 in subsets(s):
            s2 = s & ~s1
            if not s2 or not s1 & low:  # each unordered pair once
                continue
            if graph.is_connected(s1) and graph.is_connected(s2) and graph.are_adjacent(s1, s2):
                count += 1
    return count


@pytest.mark.parametrize("topology", sorted(FORMULAS))
@pytest.mark.parametrize("n", range(2, 9))
def test_pair_count_matches_formula_and_brute_force(topology: str, n: int) -> None:
    g = generate(topology, n, seed=0)
    enumerated = list(dpccp.enumerate_ccp(g))
    assert len(enumerated) == len(set(enumerated)), "a pair was enumerated twice"
    assert len(enumerated) == brute_force_ccp_count(g)
    assert len(enumerated) == FORMULAS[topology](n)


@pytest.mark.parametrize("topology", sorted(FORMULAS))
@pytest.mark.parametrize("n", [10, 12])
def test_pair_count_formula_larger_n(topology: str, n: int) -> None:
    g = generate(topology, n, seed=0)
    stats = algos.SearchStats()
    dpccp.optimize(g, COut(g), stats)
    assert stats.plans_considered == FORMULAS[topology](n)


def test_dpsize_considers_the_same_pairs() -> None:
    # DPsize costs exactly the csg-cmp-pairs too; it just tests many more pairs.
    for topology in FORMULAS:
        g = generate(topology, 8, seed=1)
        r_size = algos.run("dpsize", g, COut(g))
        r_ccp = algos.run("dpccp", g, COut(g))
        assert r_size.plans_considered == r_ccp.plans_considered
        assert r_size.pairs_tested >= r_ccp.pairs_tested


@pytest.mark.parametrize("topology", ["chain", "star", "cycle", "clique", "random"])
def test_csg_enumeration_is_complete(topology: str) -> None:
    g = generate(topology, 7, seed=3)
    csgs = list(dpccp.enumerate_csg(g))
    assert len(csgs) == len(set(csgs))
    assert set(csgs) == set(g.connected_subsets())


def test_pairs_arrive_after_their_parts() -> None:
    g = generate("random", 8, seed=5)
    done = {1 << i for i in range(g.n)}
    for s1, s2 in dpccp.enumerate_ccp(g):
        assert s1 in done and s2 in done
        done.add(s1 | s2)


def _random_graphs(count: int, seed: int = 2006):
    rng = random.Random(seed)
    for k in range(count):
        n = rng.randint(3, 8)
        topology = rng.choice(["random", "random", "chain", "star", "cycle", "clique"])
        yield generate(topology, n, seed=1000 + k)


@pytest.mark.parametrize("graph", list(_random_graphs(200)), ids=lambda g: f"n{g.n}")
def test_property_dpccp_matches_brute_force_and_dpsize(graph: QueryGraph) -> None:
    cm = COut(graph)
    truth = brute_force.optimize(graph, cm)
    plan = dpccp.optimize(graph, cm)
    assert_valid_plan(plan, graph, cm)
    assert rel_close(plan.cost, truth.cost)
    assert rel_close(plan.cost, algos.get("dpsize")(graph, cm).cost)


def test_dpccp_trivial_inputs() -> None:
    g1 = QueryGraph.build({"a": 3}, [])
    assert dpccp.optimize(g1, COut(g1)).is_leaf
    g2 = QueryGraph.build({"a": 1, "b": 1}, [])
    with pytest.raises(ValueError):
        dpccp.optimize(g2, COut(g2))
