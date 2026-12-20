"""DPsize: bushy dynamic programming that enumerates plans by size.

For every size ``s`` from 2 to n, every pair of already optimal plans of sizes
``s1 + s2 = s`` is tested; pairs that overlap or are not connected by a join
edge are rejected. Only connected sets get a plan, so no cross products are
built. With a symmetric cost model each unordered pair is costed once (``s1 <=
s2``, and ``S1 < S2`` when the sizes are equal).
"""

from __future__ import annotations

from joinviz.algos import SearchStats, best_join, check_connected
from joinviz.cost import CostModel
from joinviz.graph import QueryGraph
from joinviz.plans import Plan


def optimize(graph: QueryGraph, cost_model: CostModel, stats: SearchStats | None = None) -> Plan:
    check_connected(graph)
    stats = stats if stats is not None else SearchStats()
    n = graph.n
    best: dict[int, Plan] = {}
    by_size: list[list[int]] = [[] for _ in range(n + 1)]
    for i in range(n):
        best[1 << i] = cost_model.leaf(i)
        by_size[1].append(1 << i)

    for size in range(2, n + 1):
        found: dict[int, Plan] = {}
        for s1 in range(1, size // 2 + 1):
            s2 = size - s1
            for m1 in by_size[s1]:
                for m2 in by_size[s2]:
                    if s1 == s2 and m1 >= m2:
                        continue
                    stats.pairs_tested += 1
                    if m1 & m2 or not graph.are_adjacent(m1, m2):
                        continue
                    stats.plans_considered += 1
                    cost, left, right = best_join(cost_model, best[m1], best[m2])
                    mask = m1 | m2
                    old = found.get(mask)
                    if old is None or cost < old.cost:
                        found[mask] = cost_model.join(left, right)
        for mask, plan in found.items():
            best[mask] = plan
            by_size[size].append(mask)
    return best[graph.all_mask]
