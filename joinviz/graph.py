"""Query graph: relations, join edges, selectivities and base cardinalities.

Relations are numbered ``0 .. n-1``. Sets of relations are represented as integer
bitmasks (bit ``i`` set means relation ``i`` is in the set). This keeps the
enumeration code in the algorithms short and fast, and is the representation used
in the DPccp paper.
"""

from __future__ import annotations

import math
from collections.abc import Iterable, Iterator, Sequence
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import yaml


@dataclass(frozen=True)
class Relation:
    """A base relation.

    ``cardinality`` is the number of rows in the table. ``selectivity`` is the
    combined selectivity of the filters that apply to this table alone, so the
    effective input size of the relation is ``cardinality * selectivity``.
    ``table`` is the underlying table name when ``name`` is an alias.
    """

    name: str
    cardinality: float
    selectivity: float = 1.0
    table: str | None = None
    filters: tuple[str, ...] = ()

    @property
    def effective_cardinality(self) -> float:
        return self.cardinality * self.selectivity


@dataclass(frozen=True)
class JoinEdge:
    """An undirected join edge between relations ``left`` and ``right``.

    ``predicates`` keeps the SQL text of the equality predicates that make up
    the edge (used when rewriting queries for PostgreSQL). When several
    predicates connect the same pair, their selectivities are multiplied.
    """

    left: int
    right: int
    selectivity: float
    predicates: tuple[str, ...] = ()

    @property
    def mask(self) -> int:
        return (1 << self.left) | (1 << self.right)


def bits(mask: int) -> Iterator[int]:
    """Yield the indices of the set bits of ``mask`` in increasing order."""
    while mask:
        low = mask & -mask
        yield low.bit_length() - 1
        mask ^= low


def lowest_bit(mask: int) -> int:
    """Index of the lowest set bit. ``mask`` must be non-zero."""
    return (mask & -mask).bit_length() - 1


def popcount(mask: int) -> int:
    return mask.bit_count()


def subsets(mask: int) -> Iterator[int]:
    """Yield all non-empty subsets of ``mask`` (including ``mask`` itself)."""
    sub = mask
    while sub:
        yield sub
        sub = (sub - 1) & mask


@dataclass
class QueryGraph:
    relations: list[Relation]
    edges: list[JoinEdge] = field(default_factory=list)

    def __post_init__(self) -> None:
        names = [r.name for r in self.relations]
        if len(set(names)) != len(names):
            raise ValueError(f"duplicate relation names: {names}")
        for r in self.relations:
            if r.cardinality < 0 or not math.isfinite(r.cardinality):
                raise ValueError(f"invalid cardinality for {r.name}: {r.cardinality}")
            if not 0 < r.selectivity <= 1:
                raise ValueError(f"filter selectivity of {r.name} must be in (0, 1]")
        merged: dict[tuple[int, int], JoinEdge] = {}
        for e in self.edges:
            if e.left == e.right:
                raise ValueError("self-join edges are not supported")
            for i in (e.left, e.right):
                if not 0 <= i < len(self.relations):
                    raise ValueError(f"edge refers to unknown relation index {i}")
            if not 0 < e.selectivity <= 1:
                raise ValueError(f"join selectivity must be in (0, 1], got {e.selectivity}")
            key = (min(e.left, e.right), max(e.left, e.right))
            if key in merged:
                old = merged[key]
                merged[key] = JoinEdge(
                    key[0],
                    key[1],
                    old.selectivity * e.selectivity,
                    old.predicates + e.predicates,
                )
            else:
                merged[key] = JoinEdge(key[0], key[1], e.selectivity, e.predicates)
        self.edges = [merged[k] for k in sorted(merged)]
        self._adj = [0] * len(self.relations)
        for e in self.edges:
            self._adj[e.left] |= 1 << e.right
            self._adj[e.right] |= 1 << e.left
        self._index = {r.name: i for i, r in enumerate(self.relations)}
        self._sel: dict[tuple[int, int], float] = {}
        for e in self.edges:
            self._sel[(e.left, e.right)] = e.selectivity
            self._sel[(e.right, e.left)] = e.selectivity

    # ----------------------------------------------------------------- basics
    @property
    def n(self) -> int:
        return len(self.relations)

    @property
    def all_mask(self) -> int:
        return (1 << self.n) - 1

    @property
    def names(self) -> list[str]:
        return [r.name for r in self.relations]

    def index(self, name: str) -> int:
        return self._index[name]

    def cardinality(self, i: int) -> float:
        """Effective cardinality of relation ``i`` (base cardinality times filters)."""
        return self.relations[i].effective_cardinality

    def mask_of(self, names: Iterable[str]) -> int:
        m = 0
        for name in names:
            m |= 1 << self.index(name)
        return m

    def names_of(self, mask: int) -> list[str]:
        return [self.relations[i].name for i in bits(mask)]

    # ------------------------------------------------------------- structure
    def adjacency(self, i: int) -> int:
        """Bitmask of the neighbors of relation ``i``."""
        return self._adj[i]

    def neighbors(self, mask: int) -> int:
        """Neighborhood of a set: relations adjacent to ``mask`` but not in it."""
        nb = 0
        for i in bits(mask):
            nb |= self._adj[i]
        return nb & ~mask

    def is_connected(self, mask: int) -> bool:
        """True if the relations in ``mask`` induce a connected subgraph."""
        if mask == 0:
            return False
        seen = mask & -mask
        frontier = seen
        while frontier:
            nb = self.neighbors(seen) & mask
            frontier = nb & ~seen
            seen |= frontier
        return seen == mask

    def is_connected_graph(self) -> bool:
        return self.n > 0 and self.is_connected(self.all_mask)

    def edge_selectivity(self, i: int, j: int) -> float:
        """Selectivity of the edge between relations ``i`` and ``j`` (1.0 if none)."""
        return self._sel.get((i, j), 1.0)

    def are_adjacent(self, a: int, b: int) -> bool:
        """True if at least one join edge connects the disjoint sets ``a`` and ``b``."""
        return bool(self.neighbors(a) & b)

    def connected_subsets(self) -> Iterator[int]:
        """All non-empty connected subsets (brute force over all subsets)."""
        for mask in range(1, 1 << self.n):
            if self.is_connected(mask):
                yield mask

    def edges_between(self, a: int, b: int) -> list[JoinEdge]:
        """Edges with one endpoint in ``a`` and the other in ``b``."""
        out = []
        for e in self.edges:
            lb, rb = 1 << e.left, 1 << e.right
            if (a & lb and b & rb) or (a & rb and b & lb):
                out.append(e)
        return out

    def selectivity_between(self, a: int, b: int) -> float:
        s = 1.0
        for e in self.edges_between(a, b):
            s *= e.selectivity
        return s

    def edges_within(self, mask: int) -> list[JoinEdge]:
        return [e for e in self.edges if e.mask & mask == e.mask]

    # ------------------------------------------------------------- serialize
    def to_dict(self) -> dict[str, Any]:
        rels = []
        for r in self.relations:
            d: dict[str, Any] = {"name": r.name, "cardinality": r.cardinality}
            if r.selectivity != 1.0:
                d["selectivity"] = r.selectivity
            if r.table is not None and r.table != r.name:
                d["table"] = r.table
            if r.filters:
                d["filters"] = list(r.filters)
            rels.append(d)
        edges = []
        for e in self.edges:
            d = {
                "left": self.relations[e.left].name,
                "right": self.relations[e.right].name,
                "selectivity": e.selectivity,
            }
            if e.predicates:
                d["predicates"] = list(e.predicates)
            edges.append(d)
        return {"relations": rels, "edges": edges}

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> QueryGraph:
        rels = [
            Relation(
                name=str(r["name"]),
                cardinality=float(r["cardinality"]),
                selectivity=float(r.get("selectivity", 1.0)),
                table=r.get("table"),
                filters=tuple(r.get("filters", ())),
            )
            for r in data["relations"]
        ]
        index = {r.name: i for i, r in enumerate(rels)}
        edges = [
            JoinEdge(
                index[e["left"]],
                index[e["right"]],
                float(e["selectivity"]),
                tuple(e.get("predicates", ())),
            )
            for e in data.get("edges", [])
        ]
        return cls(rels, edges)

    @classmethod
    def from_yaml(cls, path: str | Path) -> QueryGraph:
        with open(path, encoding="utf-8") as f:
            return cls.from_dict(yaml.safe_load(f))

    @classmethod
    def build(
        cls,
        cardinalities: dict[str, float],
        edges: Sequence[tuple[str, str, float]],
    ) -> QueryGraph:
        """Convenience constructor: ``build({"a": 10, "b": 20}, [("a", "b", 0.1)])``."""
        rels = [Relation(name, float(c)) for name, c in cardinalities.items()]
        index = {r.name: i for i, r in enumerate(rels)}
        return cls(rels, [JoinEdge(index[a], index[b], float(s)) for a, b, s in edges])
