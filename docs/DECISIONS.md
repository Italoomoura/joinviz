# Design decisions

A running log of choices not fixed by `SPEC.md`. Each entry: what was decided and why, in two or three lines.

## Milestone 1: skeleton

- **Build backend: setuptools.** Standard, no extra tooling needed; the package is pure Python.
- **Dependency groups.** Core deps (`sqlglot`, `PyYAML`, `matplotlib`) cover the library, CLI and benchmark plots. Streamlit (`[app]`), psycopg (`[pg]`) and test/lint tools (`[dev]`) are optional extras so a plain install stays small.
- **Exact pins (`==`).** The spec asks for pinned versions; exact pins make benchmark figures and CI reproducible. Versions are the latest available when the project was started.
- **CI matrix: Python 3.11 and 3.13**, the oldest supported and the newest tested locally. CI runs `ruff check`, `ruff format --check` and `pytest`.
- **License holder "joinviz authors".** Neutral placeholder; replace with your name if preferred.

## Milestone 2: core model

- **Relation sets are integer bitmasks.** Bit `i` stands for relation `i`. This is the representation used in the DPccp paper and makes subset enumeration short and fast in pure Python.
- **Filters are stored per relation as a selectivity.** The effective input size is `cardinality * selectivity`; the SQL text of filters is kept for the PostgreSQL rewrite.
- **Parallel edges are merged.** Several predicates between the same two relations become one edge whose selectivity is the product (independence assumption) and which keeps all predicate texts.
- **`C_out` includes the final result.** Every plan over the same relations has the same final result, so this adds a constant and never changes the best plan. Base relations cost 0.
- **Cost model interface.** `CostModel.join_cost(left, right)` takes two `Plan`s; plan cost is additive (`cost(L) + cost(R) + join_cost`). A `symmetric` flag tells algorithms whether to try both join orientations; `C_out` is symmetric.
- **ASCII output.** Plans print as `(a JOIN b)` and ASCII trees rather than the `⋈` symbol, because Windows consoles often cannot encode it.
- **Synthetic generator.** Cardinalities are log-uniform in [10, 10^6]; each edge selectivity is log-uniform in [1 / max(c_i, c_j), 1], from a key/foreign-key join up to a cross product. A `random` topology (random spanning tree plus extra edges with probability 0.3) is added for property tests. Seeds are strings of `(topology, n, seed)` so every graph is reproducible on its own.

## Milestone 3: algorithms

- **Signature.** `optimize(graph, cost_model, stats=None) -> Plan`, as in the spec, plus an optional `SearchStats` that the algorithm fills in. `algos.run(name, ...)` adds wall-clock timing and returns an `OptimizeResult`.
- **What "plans considered" means.** The number of candidate joins `(left, right)` whose cost was computed, counted once per unordered pair (brute force: number of complete trees). A second counter, `pairs_tested`, also counts rejected pairs, to show DPsize's enumeration overhead.
- **Disconnected query graphs are rejected** with a clear error. All algorithms avoid cross products, so a disconnected graph has no valid plan.
- **Brute force without orientation duplicates.** With a symmetric cost model each join is generated in one orientation only; otherwise the count of trees for a clique of 8 relations would be about 17 million instead of 135,135. Both orientations are enumerated for asymmetric models.
- **Left-deep definition.** The right input of every join is a base relation. `brute_force.optimize(..., left_deep=True)` gives the left-deep ground truth for testing `dp_left_deep`.
- **GOO criterion.** Join the adjacent pair with the smallest result cardinality; ties go to lower cost, then lower indices, so runs are deterministic.
- **Property tests use seeded loops, not Hypothesis.** 200 seeded random graphs (n = 3..8, mixed topologies) give the same guarantee without another dependency, and failures are reproducible from the test id.
- **Coverage gate.** CI fails if coverage of `joinviz.algos` drops below 85 percent.

## Milestone 4: DPccp

- **Subset order.** Subsets of a neighborhood are enumerated in increasing numeric order, as in the paper; a test checks that every pair arrives only after both of its parts have been solved.
- **Pair-count formulas all hold.** For chain, star and clique graphs, the number of csg-cmp-pairs DPccp enumerates equals the closed forms in the spec and an independent brute-force count (every split of every subset) for n = 2..8, and the closed forms for n = 10 and 12. No discrepancy had to be recorded.
- **Counting unit.** Pairs are unordered, matching the closed forms. With `C_out`, DPsize costs exactly the same pairs; the difference between them shows up in `pairs_tested`.
