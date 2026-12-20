"""Join ordering algorithms.

Every algorithm module exposes ``optimize(graph, cost_model, stats=None) -> Plan``.
``stats`` is an optional :class:`SearchStats` that the algorithm fills in.
:func:`run` wraps a call with timing and returns an :class:`OptimizeResult`.

Counting convention (the same for all algorithms):

- ``plans_considered``: number of candidate joins ``(left, right)`` whose cost
  was computed. A pair is counted once even if both orientations are costed
  (that only happens for asymmetric cost models). For ``brute_force`` it is the
  number of complete join trees costed.
- ``pairs_tested``: number of pairs of sub-plans examined, including those
  rejected because they overlap or are not connected by a join edge. This shows
  the enumeration overhead of DPsize compared with DPccp.
"""

from __future__ import annotations

import importlib
import time
from collections.abc import Callable
from dataclasses import dataclass

from joinviz.cost import CostModel
from joinviz.graph import QueryGraph
from joinviz.plans import Plan

ALGORITHMS: tuple[str, ...] = ("brute_force", "dp_left_deep", "dpsize", "dpccp", "goo")

#: Algorithms that are exponential in a way that makes them unusable beyond this n.
MAX_RELATIONS: dict[str, int] = {"brute_force": 9}

#: Algorithms guaranteed to return the optimal bushy plan without cross products.
EXACT: frozenset[str] = frozenset({"brute_force", "dpsize", "dpccp"})


@dataclass
class SearchStats:
    plans_considered: int = 0
    pairs_tested: int = 0


@dataclass(frozen=True)
class OptimizeResult:
    algorithm: str
    plan: Plan
    plans_considered: int
    pairs_tested: int
    elapsed_seconds: float


OptimizeFn = Callable[..., Plan]


def get(name: str) -> OptimizeFn:
    if name not in available():
        raise ValueError(f"unknown algorithm {name!r}; choose from {list(available())}")
    module = importlib.import_module(f"joinviz.algos.{name}")
    return module.optimize


def available() -> tuple[str, ...]:
    names = list(ALGORITHMS)
    for extra in ("astar",):
        try:
            importlib.import_module(f"joinviz.algos.{extra}")
        except ImportError:
            continue
        names.append(extra)
    return tuple(names)


def run(name: str, graph: QueryGraph, cost_model: CostModel) -> OptimizeResult:
    """Run one algorithm and measure it."""
    fn = get(name)
    stats = SearchStats()
    start = time.perf_counter()
    plan = fn(graph, cost_model, stats)
    elapsed = time.perf_counter() - start
    return OptimizeResult(name, plan, stats.plans_considered, stats.pairs_tested, elapsed)


def check_connected(graph: QueryGraph) -> None:
    if graph.n == 0:
        raise ValueError("query graph has no relations")
    if not graph.is_connected_graph():
        raise ValueError(
            "query graph is not connected; joinviz only enumerates plans without "
            "cross products, so every relation must be reachable through join predicates"
        )


def best_join(cost_model: CostModel, left: Plan, right: Plan) -> tuple[float, Plan, Plan]:
    """Cheapest orientation of ``left JOIN right``: returns (cost, left, right)."""
    c1 = cost_model.total_cost(left, right)
    if cost_model.symmetric:
        return c1, left, right
    c2 = cost_model.total_cost(right, left)
    return (c1, left, right) if c1 <= c2 else (c2, right, left)


def default_algorithms(graph: QueryGraph) -> list[str]:
    """All available algorithms that are practical for this graph size."""
    return [a for a in available() if graph.n <= MAX_RELATIONS.get(a, 10**9)]


def run_many(names: list[str], graph: QueryGraph, cost_model: CostModel) -> list[OptimizeResult]:
    return [run(name, graph, cost_model) for name in names]


def reference_cost(results: list[OptimizeResult]) -> float:
    """Cost of the best plan found; the optimum if an exact algorithm was run."""
    exact = [r.plan.cost for r in results if r.algorithm in EXACT]
    return min(exact) if exact else min(r.plan.cost for r in results)
