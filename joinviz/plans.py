"""Join trees.

A ``Plan`` is a binary tree whose leaves are base relations and whose inner
nodes are joins. Every node records the set of relations it covers (a bitmask),
its estimated output cardinality and the cumulative cost of the subtree under
the cost model that built it. Plans are immutable; algorithms build them
bottom-up through :meth:`joinviz.cost.CostModel.join`.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from joinviz.graph import QueryGraph

Structure = str | tuple["Structure", "Structure"]


@dataclass(frozen=True, eq=False)
class Plan:
    relations: int
    cardinality: float
    cost: float
    left: Plan | None = None
    right: Plan | None = None
    leaf: int | None = None

    def __post_init__(self) -> None:
        if (self.leaf is None) == (self.left is None or self.right is None):
            raise ValueError("a plan is either a leaf or a join with two children")

    # -------------------------------------------------------------- queries
    @property
    def is_leaf(self) -> bool:
        return self.leaf is not None

    def children(self) -> tuple[Plan, Plan]:
        assert self.left is not None and self.right is not None
        return self.left, self.right

    def leaves(self) -> list[int]:
        """Relation indices in left-to-right order."""
        if self.is_leaf:
            return [self.leaf]  # type: ignore[list-item]
        left, right = self.children()
        return left.leaves() + right.leaves()

    def joins(self) -> list[Plan]:
        """Inner nodes in post-order (children before parents)."""
        if self.is_leaf:
            return []
        left, right = self.children()
        return [*left.joins(), *right.joins(), self]

    def is_left_deep(self) -> bool:
        """True if the right input of every join is a base relation."""
        if self.is_leaf:
            return True
        left, right = self.children()
        return right.is_leaf and left.is_left_deep()

    def depth(self) -> int:
        if self.is_leaf:
            return 0
        left, right = self.children()
        return 1 + max(left.depth(), right.depth())

    def structure(self, graph: QueryGraph | None = None) -> Structure:
        """Nested tuples of relation names (or indices as strings without a graph)."""
        if self.is_leaf:
            i = self.leaf
            assert i is not None
            return graph.relations[i].name if graph is not None else str(i)
        left, right = self.children()
        return (left.structure(graph), right.structure(graph))

    def canonical(self) -> frozenset[Any] | int:
        """Shape of the tree up to commutativity of joins (for comparing plans)."""
        if self.is_leaf:
            assert self.leaf is not None
            return self.leaf
        left, right = self.children()
        return frozenset({left.canonical(), right.canonical()})

    # -------------------------------------------------------------- display
    def to_string(self, graph: QueryGraph | None = None) -> str:
        """Infix form, e.g. ``((a JOIN b) JOIN c)``."""
        if self.is_leaf:
            i = self.leaf
            assert i is not None
            return graph.relations[i].name if graph is not None else f"R{i}"
        left, right = self.children()
        return f"({left.to_string(graph)} JOIN {right.to_string(graph)})"

    def pretty(self, graph: QueryGraph | None = None) -> str:
        """Indented ASCII tree with cardinality and cost of every node."""
        lines: list[str] = []

        def label(p: Plan) -> str:
            card = f"rows={p.cardinality:.4g}"
            if p.is_leaf:
                assert p.leaf is not None
                name = graph.relations[p.leaf].name if graph is not None else f"R{p.leaf}"
                return f"{name}  [{card}]"
            return f"JOIN  [{card}, cost={p.cost:.4g}]"

        def walk(p: Plan, prefix: str, is_last: bool, is_root: bool) -> None:
            if is_root:
                lines.append(label(p))
                child_prefix = ""
            else:
                lines.append(prefix + ("`-- " if is_last else "|-- ") + label(p))
                child_prefix = prefix + ("    " if is_last else "|   ")
            if not p.is_leaf:
                left, right = p.children()
                walk(left, child_prefix, False, False)
                walk(right, child_prefix, True, False)

        walk(self, "", True, True)
        return "\n".join(lines)

    # --------------------------------------------------------------- export
    def to_dict(self, graph: QueryGraph | None = None) -> dict[str, Any]:
        if self.is_leaf:
            assert self.leaf is not None
            name = graph.relations[self.leaf].name if graph is not None else self.leaf
            return {"relation": name, "cardinality": self.cardinality, "cost": self.cost}
        left, right = self.children()
        return {
            "join": [left.to_dict(graph), right.to_dict(graph)],
            "cardinality": self.cardinality,
            "cost": self.cost,
        }

    def to_dot(self, graph: QueryGraph | None = None, title: str | None = None) -> str:
        """Graphviz DOT source of the join tree (root at the top)."""
        out = ["digraph plan {", '  node [fontname="Helvetica", fontsize=11];']
        if title:
            out.append(f'  label="{_esc(title)}"; labelloc=t;')
        counter = 0

        def visit(p: Plan) -> str:
            nonlocal counter
            node_id = f"n{counter}"
            counter += 1
            if p.is_leaf:
                assert p.leaf is not None
                name = graph.relations[p.leaf].name if graph is not None else f"R{p.leaf}"
                text = f"{name}\\n{p.cardinality:.3g} rows"
                out.append(
                    f'  {node_id} [shape=box, style=filled, fillcolor="#e8f0fe", '
                    f'label="{_esc(text)}"];'
                )
            else:
                text = f"JOIN\\n{p.cardinality:.3g} rows"
                out.append(f'  {node_id} [shape=ellipse, label="{_esc(text)}"];')
                left, right = p.children()
                lid, rid = visit(left), visit(right)
                out.append(f"  {node_id} -> {lid};")
                out.append(f"  {node_id} -> {rid};")
            return node_id

        visit(self)
        out.append("}")
        return "\n".join(out)


def _esc(s: str) -> str:
    return s.replace('"', '\\"')
