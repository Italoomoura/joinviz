import pytest

from joinviz.synth import TOPOLOGIES, generate, topology_edges


@pytest.mark.parametrize("topology", TOPOLOGIES)
@pytest.mark.parametrize("n", [1, 2, 3, 6])
def test_generated_graphs_are_connected(topology: str, n: int) -> None:
    g = generate(topology, n, seed=1)
    assert g.n == n
    assert g.is_connected_graph()
    for r in g.relations:
        assert 10 <= r.cardinality <= 1_000_000
    for e in g.edges:
        assert 0 < e.selectivity <= 1


def test_edge_counts() -> None:
    n = 6
    assert len(topology_edges("chain", n)) == n - 1
    assert len(topology_edges("star", n)) == n - 1
    assert len(topology_edges("cycle", n)) == n
    assert len(topology_edges("clique", n)) == n * (n - 1) // 2


def test_seeded_determinism() -> None:
    assert generate("random", 7, seed=3).to_dict() == generate("random", 7, seed=3).to_dict()
    assert generate("random", 7, seed=3).to_dict() != generate("random", 7, seed=4).to_dict()


def test_unknown_topology() -> None:
    with pytest.raises(ValueError):
        generate("tree", 4)
