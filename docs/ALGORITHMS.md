# Algorithms

This document describes what each algorithm in `joinviz/algos/` does, what it guarantees, and which test checks the guarantee. Notation: the query graph has n relations; sets of relations are bitmasks; a set is *connected* if the relations in it induce a connected subgraph; two disjoint sets are *adjacent* if at least one join edge connects them. No algorithm builds a cross product: every join combines two adjacent connected sets.

## Common interface

```python
optimize(graph: QueryGraph, cost_model: CostModel, stats: SearchStats | None = None) -> Plan
```

`algos.run(name, graph, cost_model)` wraps a call with a wall-clock timer. Two counters are filled in:

- `plans_considered`: candidate joins `(left, right)` whose cost was computed, each unordered pair once. For `brute_force` it is the number of complete trees costed.
- `pairs_tested`: pairs of sub-plans examined, including those rejected for overlapping or not being adjacent.

With a symmetric cost model (such as `C_out`), each join is costed in one orientation; with an asymmetric model the algorithms try both orientations (`algos.best_join`). Tests run every exact algorithm under an asymmetric toy model as well.

## Cost model

`card(S)` is the product of the effective base cardinalities in S times the product of the selectivities of all edges inside S (independence assumption). Plan cost is additive: `cost(L JOIN R) = cost(L) + cost(R) + join_cost(L, R)`. For `C_out`, `join_cost(L, R) = card(L ∪ R)`, so a plan's cost is the sum of the sizes of all join results, including the final result. Base relations cost 0.

## brute_force

Recursively builds, for every connected set S, the list of all join trees over S: for each split of S into two connected, adjacent parts, every tree of the left part is combined with every tree of the right part. With a symmetric cost model, the part containing the lowest relation is always the left input, so each unordered tree appears once. It costs every complete tree and returns the cheapest.

- **Guarantee:** optimal bushy plan without cross products (by exhaustion).
- **Size:** for a clique of n relations there are (2n-3)!! unordered trees (135,135 for n = 8); for a chain, Catalan(n-1). `test_brute_force_tree_counts` checks both for n = 5. Limited to n ≤ 9 by default.
- It shares no code with the dynamic programs, so it is an independent ground truth.

## dp_left_deep

Dynamic programming over connected sets in order of increasing size. For each connected set S, `best[S]` is the cheapest plan `best[S - {r}] JOIN r` over relations r in S such that `S - {r}` is connected and r is adjacent to it. Connected sets are produced with DPccp's csg enumeration.

- **Guarantee:** optimal among left-deep trees (the right input of every join is a base relation). Proof sketch: in a left-deep tree over S, the last join adds one relation r to a left-deep tree over `S - {r}`, and the cost of the rest depends only on that subtree, so optimal substructure holds.
- **Test:** `test_property_dp_matches_brute_force` compares it with brute-force enumeration restricted to left-deep trees on 200 random graphs.
- **Work:** at most n candidates per connected set.

## dpsize

The classic size-driven DP. For each size s from 2 to n, every pair of already solved sets with sizes s1 + s2 = s (s1 ≤ s2; when s1 = s2 only pairs with the first mask smaller) is tested for overlap and adjacency; surviving pairs are costed and the best plan for their union is kept.

- **Guarantee:** optimal bushy plan without cross products (every bushy tree's root splits S into two connected adjacent parts whose subtrees are themselves optimal under an additive cost).
- **Weakness:** most tested pairs overlap or are not adjacent. On a star of 14 relations it tests 14,281,579 pairs to find 53,248 valid ones (`results/bench.csv`).

## dpccp

Implements the csg-cmp-pair enumeration of Moerkotte and Neumann (VLDB 2006). Relations are numbered v0 .. v(n-1), and `B_i = {v_j | j ≤ i}`.

- `EnumerateCsg`: for i from n-1 down to 0, emit {v_i}, then recursively extend it with subsets of its neighborhood, excluding `B_i` so each connected set is produced exactly once.
- `EnumerateCmp(S1)`: excludes `B_min(S1) ∪ S1` and enumerates, for each neighbor v_i of S1 in decreasing order, connected sets that start at v_i and avoid the excluded relations and the lower-numbered neighbors.
- For every emitted S1 and every complement S2, the pair is costed and `best[S1 ∪ S2]` updated.

Neighborhood subsets are enumerated in increasing numeric order, as in the paper.

- **Guarantee:** same optimum as DPsize, but it only touches csg-cmp-pairs, so its work depends on the graph shape and never on rejected pairs.
- **Tests:**
  - `test_pair_count_matches_formula_and_brute_force`: for chains, stars and cliques with n = 2..8, the number of enumerated pairs equals the closed forms below and an independent count over all splits of all subsets; no pair is emitted twice.
  - `test_pair_count_formula_larger_n`: the closed forms for n = 10 and 12.
  - `test_csg_enumeration_is_complete`: csg enumeration yields every connected subset exactly once.
  - `test_pairs_arrive_after_their_parts`: both halves of each pair are solved before the pair is used.
  - `test_property_dpccp_matches_brute_force_and_dpsize`: 200 random graphs, n = 3..8.

| Graph | csg-cmp-pairs (unordered) |
|---|---|
| chain | (n³ - n) / 6 |
| star | (n - 1) · 2^(n-2) |
| clique | (3ⁿ - 2^(n+1) + 1) / 2 |

All three formulas matched the brute-force counts; no discrepancy had to be recorded.

## goo (greedy operator ordering)

Start with one plan per relation. Repeatedly join the two adjacent plans whose join result has the smallest estimated cardinality (ties: lower cost, then lower indices), until one plan is left. Building bushy trees, it makes n - 1 choices and tests O(n²) pairs per choice.

- **Guarantee:** none. The tests only check that its plan is valid and never cheaper than the optimum. The benchmark measures the gap: on 16-relation cycles its plans cost 2.17 times the optimum on average and up to 5.73 times.
- On star queries it is optimal under `C_out`: every plan is a chain of joins through the hub, each spoke multiplies the running size by a fixed factor, and taking the smallest result first orders spokes by increasing factor, which minimizes the sum of the prefix products (exchange argument).

## Stretch goals

- `astar`: A* over sets of relations, returning the optimal left-deep plan under `C_out` with a consistent lower-bound heuristic. Search space, heuristic, proofs and tests: [ASTAR.md](ASTAR.md).
- `dpconv`: not implemented; the reasons and what an implementation would need are in [DPCONV.md](DPCONV.md).
