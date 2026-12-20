"""Exhaustive enumeration of all bushy join trees without cross products.

Used as ground truth in tests; only practical for small n (about 8 relations).
The enumeration does not share any logic with the dynamic programming
algorithms: it materializes every tree for every connected subset and costs
every complete tree.
"""

from __future__ import annotations

from joinviz.algos import SearchStats, check_connected
from joinviz.cost import CostModel
from joinviz.graph import QueryGraph, lowest_bit, subsets
from joinviz.plans import Plan


def all_trees(graph: QueryGraph, cost_model: CostModel, left_deep: bool = False) -> list[Plan]:
    """Every join tree over all relations.

    For symmetric cost models each join is generated in one orientation only
    (the side holding the lowest relation index goes left); otherwise both.
    """
    one_orientation = cost_model.symmetric and not left_deep
    memo: dict[int, list[Plan]] = {}

    def trees(mask: int) -> list[Plan]:
        if mask in memo:
            return memo[mask]
        if mask & (mask - 1) == 0:
            result = [cost_model.leaf(lowest_bit(mask))]
        else:
            result = []
            for left in subsets(mask):
                right = mask & ~left
                if right == 0:
                    continue
                if one_orientation and not left & (mask & -mask):
                    continue
                if left_deep and right & (right - 1):
                    continue  # right input must be a single relation
                if not (graph.is_connected(left) and graph.is_connected(right)):
                    continue
                if not graph.are_adjacent(left, right):
                    continue
                for lt in trees(left):
                    for rt in trees(right):
                        result.append(cost_model.join(lt, rt))
        memo[mask] = result
        return result

    return trees(graph.all_mask)


def optimize(
    graph: QueryGraph,
    cost_model: CostModel,
    stats: SearchStats | None = None,
    left_deep: bool = False,
) -> Plan:
    check_connected(graph)
    candidates = all_trees(graph, cost_model, left_deep=left_deep)
    best = candidates[0]
    for plan in candidates[1:]:
        if plan.cost < best.cost:
            best = plan
    if stats is not None:
        stats.plans_considered += len(candidates)
        stats.pairs_tested += len(candidates)
    return best
