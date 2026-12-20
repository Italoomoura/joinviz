import pytest

from joinviz.graph import JoinEdge, QueryGraph, Relation, bits, subsets


def triangle_plus_tail() -> QueryGraph:
    # a - b - c - a, and c - d
    return QueryGraph.build(
        {"a": 10, "b": 20, "c": 30, "d": 40},
        [("a", "b", 0.1), ("b", "c", 0.2), ("a", "c", 0.5), ("c", "d", 0.01)],
    )


def test_bits_and_subsets() -> None:
    assert list(bits(0b1011)) == [0, 1, 3]
    assert sorted(subsets(0b101)) == [0b001, 0b100, 0b101]


def test_neighbors_and_connectivity() -> None:
    g = triangle_plus_tail()
    a, b, c, d = (g.mask_of([x]) for x in "abcd")
    assert g.neighbors(a) == b | c
    assert g.neighbors(a | b) == c
    assert g.neighbors(d) == c
    assert g.is_connected(a | b | c | d)
    assert g.is_connected(a | c | d)
    assert not g.is_connected(a | d)
    assert not g.is_connected(0)
    assert g.is_connected_graph()


def test_connected_subsets_count_chain() -> None:
    # a chain of n relations has n(n+1)/2 connected subsets (contiguous intervals)
    n = 6
    g = QueryGraph.build(
        {f"r{i}": 1 for i in range(n)}, [(f"r{i}", f"r{i + 1}", 0.5) for i in range(n - 1)]
    )
    assert len(list(g.connected_subsets())) == n * (n + 1) // 2


def test_selectivity_between() -> None:
    g = triangle_plus_tail()
    ab = g.mask_of("ab")
    c = g.mask_of("c")
    assert g.selectivity_between(ab, c) == pytest.approx(0.2 * 0.5)
    assert g.selectivity_between(g.mask_of("a"), g.mask_of("d")) == 1.0
    assert len(g.edges_within(g.all_mask)) == 4


def test_parallel_edges_are_merged() -> None:
    rels = [Relation("a", 10), Relation("b", 10)]
    g = QueryGraph(rels, [JoinEdge(0, 1, 0.5, ("p1",)), JoinEdge(1, 0, 0.1, ("p2",))])
    assert len(g.edges) == 1
    assert g.edges[0].selectivity == pytest.approx(0.05)
    assert g.edges[0].predicates == ("p1", "p2")


def test_validation() -> None:
    with pytest.raises(ValueError):
        QueryGraph([Relation("a", 1), Relation("a", 2)])
    with pytest.raises(ValueError):
        QueryGraph([Relation("a", 1), Relation("b", 2)], [JoinEdge(0, 1, 0.0)])
    with pytest.raises(ValueError):
        QueryGraph([Relation("a", 1)], [JoinEdge(0, 0, 0.5)])
    with pytest.raises(ValueError):
        QueryGraph([Relation("a", 1, selectivity=2.0)])


def test_dict_roundtrip(tmp_path) -> None:
    g = triangle_plus_tail()
    g2 = QueryGraph.from_dict(g.to_dict())
    assert g2.to_dict() == g.to_dict()
    import yaml

    p = tmp_path / "g.yaml"
    p.write_text(yaml.safe_dump(g.to_dict()), encoding="utf-8")
    assert QueryGraph.from_yaml(p).to_dict() == g.to_dict()
