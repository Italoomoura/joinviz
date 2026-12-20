"""DPccp: dynamic programming over csg-cmp-pairs.

Implements the enumeration of Moerkotte and Neumann, "Analysis of Two Existing
and One New Dynamic Programming Algorithm for the Generation of Optimal Bushy
Join Trees without Cross Products" (VLDB 2006).

A csg-cmp-pair is a pair ``(S1, S2)`` of disjoint, connected sets of relations
with at least one join edge between them. DPccp enumerates exactly these pairs,
each unordered pair once, and in an order where both ``S1`` and ``S2`` have
been solved before the pair is used. Its work is therefore proportional to the
number of valid joins for the given graph shape, never to the number of all
subset pairs.

Notation follows the paper: relations are ``v_0 .. v_{n-1}`` and
``B_i = {v_j | j <= i}``.
"""

from __future__ import annotations

from collections.abc import Iterator

from joinviz.algos import SearchStats, best_join, check_connected
from joinviz.cost import CostModel
from joinviz.graph import QueryGraph, bits, lowest_bit
from joinviz.plans import Plan


def _subsets_increasing(mask: int) -> Iterator[int]:
    """Non-empty subsets of ``mask`` in increasing numeric order."""
    sub = (0 - mask) & mask
    while sub:
        yield sub
        sub = (sub - mask) & mask


def _b(i: int) -> int:
    """B_i: bitmask of relations with index <= i."""
    return (1 << (i + 1)) - 1


def _enumerate_csg_rec(graph: QueryGraph, s: int, x: int) -> Iterator[int]:
    neighborhood = graph.neighbors(s) & ~x
    if not neighborhood:
        return
    for sub in _subsets_increasing(neighborhood):
        yield s | sub
    for sub in _subsets_increasing(neighborhood):
        yield from _enumerate_csg_rec(graph, s | sub, x | neighborhood)


def enumerate_csg(graph: QueryGraph) -> Iterator[int]:
    """All connected subgraphs, each exactly once, in an order suitable for DP."""
    for i in range(graph.n - 1, -1, -1):
        v = 1 << i
        yield v
        yield from _enumerate_csg_rec(graph, v, _b(i))


def enumerate_cmp(graph: QueryGraph, s1: int) -> Iterator[int]:
    """All complements S2 of the connected set S1 such that (S1, S2) is a csg-cmp-pair."""
    x = _b(lowest_bit(s1)) | s1
    neighborhood = graph.neighbors(s1) & ~x
    for i in sorted(bits(neighborhood), reverse=True):
        v = 1 << i
        yield v
        yield from _enumerate_csg_rec(graph, v, x | (_b(i) & neighborhood))


def enumerate_ccp(graph: QueryGraph) -> Iterator[tuple[int, int]]:
    """All csg-cmp-pairs (S1, S2), each unordered pair once."""
    for s1 in enumerate_csg(graph):
        for s2 in enumerate_cmp(graph, s1):
            yield s1, s2


def optimize(graph: QueryGraph, cost_model: CostModel, stats: SearchStats | None = None) -> Plan:
    check_connected(graph)
    stats = stats if stats is not None else SearchStats()
    best: dict[int, Plan] = {1 << i: cost_model.leaf(i) for i in range(graph.n)}
    for s1, s2 in enumerate_ccp(graph):
        stats.pairs_tested += 1
        stats.plans_considered += 1
        cost, left, right = best_join(cost_model, best[s1], best[s2])
        mask = s1 | s2
        old = best.get(mask)
        if old is None or cost < old.cost:
            best[mask] = cost_model.join(left, right)
    return best[graph.all_mask]
