"""Dynamic programming over left-deep trees without cross products.

``best[S]`` is the cheapest left-deep plan for the connected set ``S``. It is
built as ``best[S - {r}] JOIN r`` for every relation ``r`` in ``S`` such that
``S - {r}`` is connected and ``r`` has a join edge into it. Only connected
sets are visited (enumerated with DPccp's csg enumeration), in order of
increasing size, so every proper subset is solved before ``S``.
"""

from __future__ import annotations

from joinviz.algos import SearchStats, check_connected
from joinviz.algos.dpccp import enumerate_csg
from joinviz.cost import CostModel
from joinviz.graph import QueryGraph, bits
from joinviz.plans import Plan


def optimize(graph: QueryGraph, cost_model: CostModel, stats: SearchStats | None = None) -> Plan:
    check_connected(graph)
    stats = stats if stats is not None else SearchStats()
    best: dict[int, Plan] = {1 << i: cost_model.leaf(i) for i in range(graph.n)}
    connected = sorted(enumerate_csg(graph), key=lambda m: (m.bit_count(), m))
    for mask in connected:
        if mask & (mask - 1) == 0:
            continue
        current: Plan | None = None
        current_cost = float("inf")
        for r in bits(mask):
            rest = mask & ~(1 << r)
            stats.pairs_tested += 1
            left = best.get(rest)
            if left is None or not graph.adjacency(r) & rest:
                continue
            leaf = best[1 << r]
            stats.plans_considered += 1
            cost = cost_model.total_cost(left, leaf)
            if cost < current_cost:
                current, current_cost = cost_model.join(left, leaf), cost
        assert current is not None, "a connected set always has a removable relation"
        best[mask] = current
    return best[graph.all_mask]
