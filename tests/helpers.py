"""Shared test helpers."""

from __future__ import annotations

from joinviz.cost import CostModel
from joinviz.graph import QueryGraph
from joinviz.plans import Plan


def assert_valid_plan(plan: Plan, graph: QueryGraph, cost_model: CostModel) -> None:
    """Plan covers every relation exactly once, has no cross products, and costs add up."""
    assert plan.relations == graph.all_mask
    assert sorted(plan.leaves()) == list(range(graph.n))
    for node in plan.joins():
        left, right = node.children()
        assert graph.are_adjacent(left.relations, right.relations), "cross product in plan"
    rebuilt = cost_model.evaluate(plan)
    assert abs(rebuilt.cost - plan.cost) <= 1e-9 * max(1.0, abs(plan.cost))


def rel_close(a: float, b: float, tol: float = 1e-9) -> bool:
    return abs(a - b) <= tol * max(1.0, abs(a), abs(b))
