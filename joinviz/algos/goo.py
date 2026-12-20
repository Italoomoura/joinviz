"""GOO, greedy operator ordering.

Start with one plan per base relation. Repeatedly join the two current plans
that are connected by a join edge and whose join result has the smallest
estimated cardinality, until one plan remains. Ties are broken by lower plan
cost, then by relation indices, so the result is deterministic. GOO builds
bushy trees but has no optimality guarantee.
"""

from __future__ import annotations

from joinviz.algos import SearchStats, best_join, check_connected
from joinviz.cost import CostModel
from joinviz.graph import QueryGraph
from joinviz.plans import Plan


def optimize(graph: QueryGraph, cost_model: CostModel, stats: SearchStats | None = None) -> Plan:
    check_connected(graph)
    stats = stats if stats is not None else SearchStats()
    forest: list[Plan] = [cost_model.leaf(i) for i in range(graph.n)]
    while len(forest) > 1:
        choice: tuple[float, float, int, int] | None = None
        for a in range(len(forest)):
            for b in range(a + 1, len(forest)):
                stats.pairs_tested += 1
                pa, pb = forest[a], forest[b]
                if not graph.are_adjacent(pa.relations, pb.relations):
                    continue
                stats.plans_considered += 1
                card = cost_model.cardinality(pa.relations | pb.relations)
                cost, _, _ = best_join(cost_model, pa, pb)
                key = (card, cost, a, b)
                if choice is None or key < choice:
                    choice = key
        assert choice is not None, "a connected graph always has an adjacent pair"
        _, _, a, b = choice
        _, left, right = best_join(cost_model, forest[a], forest[b])
        joined = cost_model.join(left, right)
        forest = [p for k, p in enumerate(forest) if k not in (a, b)] + [joined]
    return forest[0]
