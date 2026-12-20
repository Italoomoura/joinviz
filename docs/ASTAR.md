# A* join ordering (`joinviz/algos/astar.py`)

## Search space

A state is a set S of relations that has already been joined into a left-deep plan. The start states are the single relations; the goal is the set of all n relations. From S, relation r can be added if r is adjacent to S (no cross products). Under `C_out`, appending r costs `card(S ∪ {r})`, which depends only on the set, so the cost of a path equals the cost of the corresponding left-deep plan, and the cheapest path is the optimal left-deep plan. A* therefore returns the same optimum as `dp_left_deep`; the point is to reach it while looking at fewer sets.

The search is restricted to `C_out`: for a cost model where the cost of a join depends on more than the two sets (for example on physical properties of the inputs), a state would need more than a set.

## Heuristic

For every relation r let

    f_r = card(r) · Π { sel(e) : e is a join edge incident to r }

and for a non-goal state S with k = n − |S| joins still to do

    L(S) = card(S) · Π { min(1, f_r) : r ∉ S }
    h(S) = card(all) + (k − 1) · L(S),      h(all) = 0.

## Admissibility

Take any completion of S: a sequence of k joins producing results T_1 ⊂ T_2 ⊂ … ⊂ T_k = all, with S ⊂ T_1. Its remaining cost is Σ card(T_i).

1. The last join always produces the full result, so it costs card(all).
2. For each intermediate T ⊇ S, the independence formula gives
   card(T) = card(S) · Π_{r ∈ T∖S} card(r) · Π_{edges inside T, not inside S} sel(e).
   Every edge in the second product is incident to at least one r ∈ T∖S, and every selectivity is at most 1, so multiplying in *all* edges incident to those relations can only make the product smaller:
   card(T) ≥ card(S) · Π_{r ∈ T∖S} f_r ≥ card(S) · Π_{r ∈ T∖S} min(1, f_r) ≥ card(S) · Π_{r ∉ S} min(1, f_r) = L(S).
   The last step multiplies in extra factors that are at most 1.
3. There are k − 1 intermediate results, each at least L(S), plus the final card(all). So the true remaining cost is at least h(S).

## Consistency

For a step S → S' = S ∪ {x} with cost c = card(S'):

- card(S') ≥ card(S) · f_x ≥ card(S) · min(1, f_x) when f_x ≤ 1, and card(S') ≥ card(S) · f_x > card(S) when f_x > 1; in both cases card(S') ≥ card(S) · min(1, f_x). Hence L(S') ≥ L(S) and card(S') ≥ L(S).
- If S' is the goal (k = 1): h(S) = card(all) = c + h(S').
- Otherwise: c + h(S') = card(S') + card(all) + (k − 2) · L(S') ≥ L(S) + card(all) + (k − 2) · L(S) = h(S).

So h is consistent, and A* with a closed set never needs to reopen a state. The implementation still guards against stale queue entries.

## Tests

- `test_astar_finds_the_left_deep_optimum`: 200 seeded random graphs (n = 2..9) against `dp_left_deep`, and against brute force restricted to left-deep trees for n ≤ 7.
- `test_heuristic_is_admissible_and_consistent`: on 30 random graphs with 7 relations, computes the exact cost-to-go of every connected set by dynamic programming backwards from the goal and checks h(S) ≤ cost-to-go and h(S) ≤ c(S, S') + h(S') for every edge of the search space.

## Measured effect

From `results/bench.csv`: see the README's results section, where A*'s time is listed next to the left-deep DP. The bound is weakest when many relations have f_r ≥ 1 (min(1, f_r) = 1 then gives no information).
