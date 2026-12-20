"""Cardinality estimation and cost models.

Cardinality model (independence assumption): the estimated size of the join of
a set S of relations is the product of the effective base cardinalities of the
relations in S times the product of the selectivities of all join edges inside
S. Joining disjoint sets A and B therefore gives
``card(A) * card(B) * prod(selectivity of edges between A and B)``.

Cost model ``C_out``: the cost of a plan is the sum of the estimated
cardinalities of all join results in the plan, *including the final result*.
Base relations cost 0. Because every plan over the same relations produces the
same final result, including it shifts all plan costs by the same constant and
never changes which plan is best.
"""

from __future__ import annotations

from abc import ABC, abstractmethod

from joinviz.graph import QueryGraph, bits, lowest_bit
from joinviz.plans import Plan


class CostModel(ABC):
    """Base class for cost models.

    Subclasses implement :meth:`join_cost`, the cost of the join operator that
    combines two sub-plans (excluding the cost of producing the inputs). Plan
    costs are additive: ``cost(L JOIN R) = cost(L) + cost(R) + join_cost(L, R)``.
    """

    name: str = "abstract"
    #: True if ``join_cost(L, R) == join_cost(R, L)`` for all inputs. Algorithms
    #: try both join orientations only when this is False.
    symmetric: bool = True

    def __init__(self, graph: QueryGraph) -> None:
        self.graph = graph
        self._card: dict[int, float] = {0: 1.0}

    # ------------------------------------------------------------ cardinality
    def cardinality(self, mask: int) -> float:
        """Estimated cardinality of the join of the relations in ``mask``."""
        cached = self._card.get(mask)
        if cached is not None:
            return cached
        i = lowest_bit(mask)
        rest = mask & ~(1 << i)
        card = self.cardinality(rest) * self.graph.cardinality(i)
        adj = self.graph.adjacency(i) & rest
        for j in bits(adj):
            card *= self.graph.edge_selectivity(i, j)
        self._card[mask] = card
        return card

    # ------------------------------------------------------------------ cost
    def leaf_cost(self, relation: int) -> float:
        """Cost of reading a base relation. Zero by default."""
        return 0.0

    @abstractmethod
    def join_cost(self, left: Plan, right: Plan) -> float:
        """Cost of the join operator combining ``left`` and ``right``."""

    # ------------------------------------------------------- plan building
    def leaf(self, relation: int) -> Plan:
        return Plan(
            relations=1 << relation,
            cardinality=self.cardinality(1 << relation),
            cost=self.leaf_cost(relation),
            leaf=relation,
        )

    def join(self, left: Plan, right: Plan) -> Plan:
        if left.relations & right.relations:
            raise ValueError("cannot join overlapping plans")
        return Plan(
            relations=left.relations | right.relations,
            cardinality=self.cardinality(left.relations | right.relations),
            cost=left.cost + right.cost + self.join_cost(left, right),
            left=left,
            right=right,
        )

    def total_cost(self, left: Plan, right: Plan) -> float:
        """Cost of ``left JOIN right`` without building the node."""
        return left.cost + right.cost + self.join_cost(left, right)

    def evaluate(self, plan: Plan) -> Plan:
        """Rebuild ``plan`` (possibly made by another model) with this model's costs."""
        if plan.is_leaf:
            assert plan.leaf is not None
            return self.leaf(plan.leaf)
        left, right = plan.children()
        return self.join(self.evaluate(left), self.evaluate(right))

    def plan_from_structure(self, structure: object) -> Plan:
        """Build a plan from nested pairs of relation names, e.g. ``(("a", "b"), "c")``."""
        if isinstance(structure, str):
            return self.leaf(self.graph.index(structure))
        if isinstance(structure, tuple | list) and len(structure) == 2:
            return self.join(
                self.plan_from_structure(structure[0]), self.plan_from_structure(structure[1])
            )
        raise ValueError(f"invalid plan structure: {structure!r}")


class COut(CostModel):
    """``C_out``: sum of intermediate (and final) result cardinalities."""

    name = "c_out"
    symmetric = True

    def join_cost(self, left: Plan, right: Plan) -> float:
        return self.cardinality(left.relations | right.relations)


COST_MODELS: dict[str, type[CostModel]] = {"c_out": COut}


def make_cost_model(name: str, graph: QueryGraph) -> CostModel:
    try:
        return COST_MODELS[name](graph)
    except KeyError:
        raise ValueError(
            f"unknown cost model {name!r}; choose from {sorted(COST_MODELS)}"
        ) from None
