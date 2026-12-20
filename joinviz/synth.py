"""Seeded synthetic query graphs: chain, star, cycle, clique and random connected.

Model (documented in docs/DECISIONS.md):

- Relations are named ``r0 .. r{n-1}``.
- Base cardinalities are log-uniform in ``[min_card, max_card]`` and rounded to
  integers (default 10 to 1,000,000 rows).
- Each join edge between relations with cardinalities ``ci`` and ``cj`` gets a
  selectivity that is log-uniform in ``[1 / max(ci, cj), 1]``. The lower end is
  a key/foreign-key join (result no larger than the larger input), the upper
  end a cross product, so the generator produces both shrinking and expanding
  joins.
"""

from __future__ import annotations

import math
import random
from collections.abc import Iterable

from joinviz.graph import JoinEdge, QueryGraph, Relation

TOPOLOGIES = ("chain", "star", "cycle", "clique", "random")


def topology_edges(
    topology: str, n: int, rng: random.Random | None = None, extra_edge_prob: float = 0.3
) -> list[tuple[int, int]]:
    """Edge list (pairs of relation indices) of a topology on ``n`` relations."""
    if n < 1:
        raise ValueError("n must be at least 1")
    if topology == "chain":
        return [(i, i + 1) for i in range(n - 1)]
    if topology == "star":
        return [(0, i) for i in range(1, n)]
    if topology == "cycle":
        if n < 3:
            return topology_edges("chain", n)
        return [(i, i + 1) for i in range(n - 1)] + [(0, n - 1)]
    if topology == "clique":
        return [(i, j) for i in range(n) for j in range(i + 1, n)]
    if topology == "random":
        rng = rng or random.Random(0)
        # Random spanning tree (random attachment) guarantees connectivity, then
        # every other pair becomes an edge with probability ``extra_edge_prob``.
        edges = {(rng.randrange(i), i) for i in range(1, n)}
        for i in range(n):
            for j in range(i + 1, n):
                if (i, j) not in edges and rng.random() < extra_edge_prob:
                    edges.add((i, j))
        return sorted(edges)
    raise ValueError(f"unknown topology {topology!r}; choose from {TOPOLOGIES}")


def _log_uniform(rng: random.Random, lo: float, hi: float) -> float:
    return math.exp(rng.uniform(math.log(lo), math.log(hi)))


def generate(
    topology: str,
    n: int,
    seed: int = 0,
    min_card: float = 10,
    max_card: float = 1_000_000,
    extra_edge_prob: float = 0.3,
) -> QueryGraph:
    """Generate a query graph. The same arguments always give the same graph."""
    rng = random.Random(f"{topology}-{n}-{seed}")
    cards = [float(round(_log_uniform(rng, min_card, max_card))) for _ in range(n)]
    rels = [Relation(f"r{i}", cards[i], table=f"r{i}") for i in range(n)]
    pairs = topology_edges(topology, n, rng, extra_edge_prob)
    return QueryGraph(rels, _edges(pairs, cards, rng))


def _edges(
    pairs: Iterable[tuple[int, int]], cards: list[float], rng: random.Random
) -> list[JoinEdge]:
    edges = []
    for i, j in pairs:
        lo = 1.0 / max(cards[i], cards[j], 1.0)
        sel = 1.0 if lo >= 1.0 else _log_uniform(rng, lo, 1.0)
        edges.append(JoinEdge(i, j, sel, (f"r{i}.c{j} = r{j}.c{i}",)))
    return edges
