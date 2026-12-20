"""A* search over sets of relations (left-deep plans, cost model C_out).

A state is the set S of relations joined so far; the start states are the
single relations, the goal is the set of all relations. Moving from S to
S + {r} (r adjacent to S) appends the join with relation r, which under
``C_out`` costs ``card(S + {r})``. The cost of a path is therefore the cost of
a left-deep plan, and the cheapest path is the optimal left-deep plan: the
same optimum as ``dp_left_deep``, usually found while expanding fewer sets.

Heuristic (see docs/ASTAR.md for the admissibility and consistency proof)::

    f_r  = card(r) * product of the selectivities of all edges incident to r
    L(S) = card(S) * product over r not in S of min(1, f_r)
    h(S) = 0                                if S is everything
         = card(all) + (k - 1) * L(S)       otherwise, with k = n - |S| joins left

Every intermediate result T with S ⊂ T has card(T) >= L(S), and the final join
always costs card(all), so h never overestimates.
"""

from __future__ import annotations

import heapq
import itertools

from joinviz.algos import SearchStats, check_connected
from joinviz.cost import CostModel, COut
from joinviz.graph import QueryGraph, bits
from joinviz.plans import Plan


def heuristic_factors(graph: QueryGraph, cost_model: CostModel) -> list[float]:
    """min(1, f_r) for every relation r."""
    out = []
    for r in range(graph.n):
        f = cost_model.cardinality(1 << r)
        for j in bits(graph.adjacency(r)):
            f *= graph.edge_selectivity(r, j)
        out.append(min(1.0, f))
    return out


def lower_bound(graph: QueryGraph, cost_model: CostModel, factors: list[float], s: int) -> float:
    full = graph.all_mask
    if s == full:
        return 0.0
    k = graph.n - s.bit_count()
    low = cost_model.cardinality(s)
    for r in bits(full & ~s):
        low *= factors[r]
    return cost_model.cardinality(full) + (k - 1) * low


def optimize(graph: QueryGraph, cost_model: CostModel, stats: SearchStats | None = None) -> Plan:
    if not isinstance(cost_model, COut):
        raise ValueError("astar's heuristic is derived for the C_out cost model only")
    check_connected(graph)
    stats = stats if stats is not None else SearchStats()
    full = graph.all_mask
    if graph.n == 1:
        return cost_model.leaf(0)
    factors = heuristic_factors(graph, cost_model)
    counter = itertools.count()  # deterministic tie-breaking

    best_g: dict[int, float] = {}
    plans: dict[int, Plan] = {}
    queue: list[tuple[float, float, int, int]] = []
    for r in range(graph.n):
        s = 1 << r
        best_g[s] = 0.0
        plans[s] = cost_model.leaf(r)
        heapq.heappush(queue, (lower_bound(graph, cost_model, factors, s), 0.0, next(counter), s))

    closed: set[int] = set()
    while queue:
        _, g, _, s = heapq.heappop(queue)
        if s in closed or g > best_g[s]:
            continue
        if s == full:
            return plans[s]
        closed.add(s)
        for r in bits(graph.neighbors(s)):
            t = s | (1 << r)
            stats.pairs_tested += 1
            if t in closed:
                continue
            stats.plans_considered += 1
            g_t = g + cost_model.cardinality(t)
            if g_t < best_g.get(t, float("inf")):
                best_g[t] = g_t
                plans[t] = cost_model.join(plans[s], cost_model.leaf(r))
                f_t = g_t + lower_bound(graph, cost_model, factors, t)
                heapq.heappush(queue, (f_t, g_t, next(counter), t))
    raise AssertionError("a connected graph always reaches the full set")  # pragma: no cover
