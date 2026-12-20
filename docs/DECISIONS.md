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

## Milestone 5: SQL parser and CLI

- **Relations are identified by alias.** The same table can appear twice under different aliases; statistics are looked up by alias first, then by table name.
- **The select list is ignored for optimization** but kept as text for the PostgreSQL rewrite, so JOB-style `SELECT MIN(...)` queries parse. `GROUP BY`, `HAVING`, `WITH`, subqueries, window functions, outer joins and `USING` are rejected with a clear message.
- **Predicates over two relations must be `col = col`.** Anything else that spans relations (`a.x < b.y`, an `OR` across tables) is rejected rather than guessed.
- **Stats YAML layout:** `cardinalities` (by alias or table), `filters` (combined selectivity per alias), `joins` (list of `[alias, alias, selectivity]`), plus `default_cardinality` (1000) and `default_filter_selectivity` (0.1 per filter conjunct).
- **Default join selectivity is `1 / min(card_left, card_right)`.** It models a key/foreign-key join where the smaller table holds the key, the common case (dimensions, lookup tables). The first draft used `1 / max(...)`, which made `movie_info JOIN info_type` return about one row instead of about 131,000 and the example plans meaningless. Real statistics should be given in the stats file or read from PostgreSQL.
- **CLI input** is either a `.sql` file (plus `--stats`) or a query graph `.yaml`. Without `--algo`, all algorithms run except brute force above 9 relations. Output formats: text (table and ASCII trees), JSON and DOT. "vs best" is relative to the optimum when an exact algorithm ran.

## Milestone 6: benchmark

- **Synthetic selectivities were reworked (changes milestone 2).** The first model drew every edge selectivity from [1 / max(c_i, c_j), 1]. The first benchmark run showed it was degenerate: the final result of a 10-relation clique had about 1e-85 rows and that of a chain about 1e16, so one join dominated every plan's `C_out` and GOO looked optimal almost everywhere. Now a spanning-tree edge gets a selectivity log-uniform in [1 / max, 1 / min] (the two-way join has between min and max rows), and an edge that closes a cycle gets [0.5, 1], a mostly redundant extra predicate. See `joinviz/synth.py`.
- **Star results are 1.0 by construction, not a bug.** Without cross products every plan on a star query is linear around the hub, and in this cost model each spoke multiplies the running size by a fixed factor; ordering spokes by smallest result (GOO, and the best left-deep order) minimizes the sum of prefix products.
- **Reference optimum is DPccp**, computed for every graph; brute force only runs up to n = 7 because it is ground truth, not a contender.
- **Default sizes are capped per topology** (chain and cycle 16, star 14, clique 12). Beyond that DPsize on stars and DPccp on cliques take minutes per graph in pure Python. Caps are fixed numbers rather than a time budget so the set of rows is identical on every machine.
- **Timing:** median of 3 runs per algorithm and graph, then median over seeds in the plot. Only times vary between machines; `results/README.md` says where they were measured.
- **Figures** use the categorical slots of a validated reference palette in a fixed order per algorithm, with a distinct marker per algorithm as a second channel, a legend below the panels, and a dashed reference line at the optimum. (The palette validator needs Node, which was not installed; the slots used are the documented, pre-validated ones.)

## Milestone 7: Streamlit app

- **No new dependencies.** The interactive query graph is drawn with Altair (a Streamlit dependency) on a circle layout, with a single hub placed in the middle; join trees use `st.graphviz_chart`, which renders DOT in the browser without a Graphviz install.
- **Statistics are edited in two tables** (relations and join edges). Editing never changes the SQL; edits reset when the SQL or the example changes.
- **Default example is the chain query**, because it shows a visible difference (left-deep about 2x the optimum); on the movies example every algorithm finds the same cost.
- **PostgreSQL in the app is opt-in** through the `JOINVIZ_PG_DSN` environment variable, so the public demo never needs a database.
- **Deployment:** `requirements.txt` installs the package with the `app` extra, as Streamlit Community Cloud expects. Deploying needs the repository on GitHub and the owner's Streamlit account, so the link in the README is a placeholder until that is done.
- **App tests** use Streamlit's `AppTest` harness; CI installs the `app` extra so they run there too.
