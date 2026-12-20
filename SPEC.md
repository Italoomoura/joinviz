# joinviz: Join Ordering Visualizer and Benchmark

Project specification, written to be handed to Claude Code.

## 0. Instructions for Claude Code

You are building a portfolio-grade open-source project for a data science graduate student who is applying for research and data roles. Read this whole document before writing code.

- Work in small milestones (section 9). After each milestone: run the tests, commit with a clear message, and update the README.
- Never claim a result you have not measured. Every number in the README must come from a script in the repo that the reader can rerun.
- Prefer correctness and clarity over cleverness. This repo will be read by researchers.
- All code, comments, docs and commit messages are in English.
- Do not add dependencies that are not needed. Pin versions in `pyproject.toml`.
- When a design choice is not covered here, choose the simplest option, write it down in `docs/DECISIONS.md` in two or three lines, and continue.
- Ask me only when a choice would be expensive to undo.

## 1. Goal

Build a Python tool that takes a multi-join SQL query, turns it into a query graph, finds join orders with several algorithms, and shows the results visually and numerically. It also compares those orders against what PostgreSQL chooses.

The project has two audiences:

- A recruiter or professor who opens the live demo and understands in one minute what join ordering is and what the tool shows.
- A researcher who reads the code and the benchmark and can trust and reproduce it.

## 2. Background (for context)

Join ordering is the problem of choosing the order in which tables are joined. The number of possible orders grows explosively with the number of tables, and a bad order can make a query orders of magnitude slower. Optimizers solve this with dynamic programming (DP), greedy heuristics, or search.

Algorithms and sources to know:

- DPsize and DPsub: classic DP variants that enumerate subsets of relations.
- DPccp (Moerkotte and Neumann, VLDB 2006): DP that enumerates only connected subgraph and complement pairs, so it never builds cross products and its work depends on the query graph shape.
- GOO, greedy operator ordering: fast heuristic that repeatedly joins the pair with the smallest result.
- Join Order Benchmark, JOB (Leis et al., VLDB 2015, “How Good Are Query Optimizers, Really?”): realistic queries over the IMDB data, famous for exposing cardinality estimation errors.
- DPconv (Stoian and Kipf, SIGMOD 2024): faster join ordering using subset convolution for some cost functions. Treat it as a stretch goal.

When writing the README, cite these papers by title, authors and venue. Do not invent details about them. If you are unsure of a detail, leave it out.

## 3. Scope

In scope:

- Parse a SQL query of inner equi-joins into a query graph.
- Cardinality and cost estimation with a simple, documented model.
- Several join ordering algorithms behind one interface.
- A synthetic query generator (chain, star, cycle, clique) for scalability benchmarks.
- Comparison with PostgreSQL’s chosen join order and, optionally, its real runtime.
- A Streamlit app and a command line interface.

Out of scope (do not build):

- Outer joins, subqueries, aggregations, window functions.
- A full SQL engine or executor.
- Authentication, a database server of our own, or a web backend other than Streamlit.

## 4. Architecture

Suggested layout (adjust if you have a better one and note it in DECISIONS.md):

- `joinviz/graph.py`: `QueryGraph` (relations, join edges, selectivities, base cardinalities) with helpers: neighbors, connected subsets, is-connected check.
- `joinviz/parser.py`: SQL to `QueryGraph` using `sqlglot`. Supports `FROM a JOIN b ON ...` and comma joins with equality predicates in `WHERE`. Filters on a single table become a selectivity on that table.
- `joinviz/cost.py`: cardinality estimation and the cost function (see section 5).
- `joinviz/plans.py`: join tree data structure (leaf, join node, left-deep or bushy), cost, cardinality, pretty printer, export to dict and to Graphviz DOT.
- `joinviz/algos/`: one module per algorithm, all with the same signature `optimize(graph, cost_model) -> Plan`.
  - `brute_force.py`: exhaustive search, only for small n, used as ground truth in tests.
  - `dp_left_deep.py`: DP restricted to left-deep trees.
  - `dpsize.py`, `dpccp.py`: bushy DP without cross products.
  - `goo.py`: greedy operator ordering.
  - `astar.py` (stretch): A\* search over partial plans with an admissible heuristic.
  - `dpconv.py` (stretch): see section 8.
- `joinviz/pg.py`: PostgreSQL integration (section 6).
- `joinviz/synth.py`: synthetic query graph generator with seeded randomness.
- `joinviz/bench.py`: benchmark runner that writes CSV and plots.
- `joinviz/cli.py`: `joinviz optimize`, `joinviz bench`, `joinviz compare-pg`.
- `app/streamlit_app.py`: the UI.
- `tests/`, `docs/`, `examples/`, `Dockerfile`, `docker-compose.yml`, `README.md`, `LICENSE` (MIT).

Use Python 3.11 or newer, type hints everywhere, `ruff` for linting, `pytest` for tests.

## 5. Cost model and cardinalities

Keep it simple and explicit, because the point is to compare algorithms, not to model a real engine.

- Each relation has a base cardinality.
- Each join edge has a selectivity. The estimated cardinality of joining subsets A and B is `card(A) * card(B) * product of selectivities of the edges between A and B` (independence assumption).
- Cost function: `C_out`, the sum of the cardinalities of all intermediate results (the final result is included or excluded consistently; document which).
- Make the cost function pluggable (an abstract class with `join_cost(left, right)`), so a second cost model (for example a simple hash join model) can be added later.
- Where real statistics are available (PostgreSQL connection), read base cardinalities from `pg_class.reltuples` and edge selectivities from a documented heuristic (for example `1 / max(ndistinct_left, ndistinct_right)` from `pg_stats`). Without a database, the user supplies cardinalities in a small YAML file or in the UI.

## 6. PostgreSQL integration

This is what makes the project credible. Keep it optional so the demo works without a database.

- `docker-compose.yml` starts PostgreSQL with a small dataset. Default dataset: a synthetic schema generated by `synth.py` and loaded with random data (documented and seeded). Document, as an optional step, how to load the IMDB data for JOB; do not commit the data.
- Get PostgreSQL’s chosen plan with `EXPLAIN (FORMAT JSON)`, extract the join order as a tree of relation aliases, and convert it into the same `Plan` structure so it can be drawn next to ours.
- Force a specific join order in PostgreSQL by rewriting the query with explicit `JOIN` syntax in that order and running with `SET join_collapse_limit = 1`.
- Optional timing mode: run each forced order several times with a timeout and report median wall-clock time. Warn in the docs that timings depend on caching and hardware.
- Report the estimated cost under our model for PostgreSQL’s order, so the comparison is apples to apples.

## 7. User interface

Streamlit app with these views:

1. Input: a text box for SQL (with 3 or 4 built-in examples), a cardinality editor, and an algorithm selector (multiple choice).
2. Query graph: an interactive drawing of relations and join edges with selectivities on edges.
3. Plans: for each selected algorithm, the join tree drawn as a tree, plus total cost, number of subsets or plans examined, and optimization time.
4. Comparison: a table of algorithms (cost, relative cost to the optimum, time, plans examined) and, if a database is connected, the PostgreSQL plan.
5. Benchmark tab: pick a topology (chain, star, cycle, clique), a range of n, a number of random seeds, and run it. Plots: optimization time versus n (log scale) and plan cost relative to the optimum versus n.

The app must work with no database. A short “How to read this” panel explains join ordering in five sentences. Deploy it on Streamlit Community Cloud and put the link at the top of the README.

## 8. Algorithms: requirements and notes

All algorithms return a `Plan` and report `plans_considered` and `elapsed_seconds`.

- `brute_force`: enumerate all bushy trees without cross products for n up to about 8. Ground truth only.
- `dp_left_deep`: optimal among left-deep trees.
- `dpsize`: bushy DP, enumerates by subset size.
- `dpccp`: implement the csg-cmp-pair enumeration from Moerkotte and Neumann. It must produce the same optimal cost as `brute_force` and `dpsize`. Add a test that counts enumerated pairs on chain, star and clique graphs and compares with the known closed forms: chain `(n^3 - n) / 6`, star `(n - 1) * 2^(n - 2)`, clique `(3^n - 2^(n+1) + 1) / 2`. If a formula does not match the brute-force count, trust the brute-force count and note it in DECISIONS.md.
- `goo`: greedy. No optimality guarantee; the benchmark should show how far from optimal it gets.
- Stretch, `astar`: A\* over sets of relations with an admissible lower bound; document the heuristic and prove or argue admissibility in `docs/`.
- Stretch, `dpconv`: only attempt after everything else is done and only after reading the DPconv paper. If it is not feasible, write a short honest note in `docs/` on what was tried instead of shipping something half-correct.

## 9. Milestones

Finish and commit each one before starting the next.

1. Skeleton: repo layout, `pyproject.toml`, lint and test setup, CI with GitHub Actions running ruff and pytest.
2. Core model: `QueryGraph`, `Plan`, cost model, synthetic generator, unit tests.
3. Algorithms: `brute_force`, `dp_left_deep`, `dpsize`, `goo`, with property tests (random graphs, n up to 8: DP cost equals brute-force cost).
4. `dpccp` with the pair-count tests and optimality tests.
5. SQL parser and CLI (`joinviz optimize query.sql --stats stats.yaml`).
6. Benchmark runner with CSV output and plots; commit the generated figures and the exact command that produced them.
7. Streamlit app (without database), deploy-ready.
8. PostgreSQL integration, compare-pg command, optional timing mode, Docker Compose.
9. README polish, screenshots or a short GIF, `docs/DECISIONS.md`, `docs/ALGORITHMS.md`.
10. Stretch: `astar`, then `dpconv`.

## 10. Acceptance criteria

- `pytest` passes locally and in CI. Coverage of the algorithm modules is at least 85 percent.
- On 200 random connected graphs with n from 3 to 8, `dpsize` and `dpccp` return the same cost as `brute_force`.
- `joinviz bench` reproduces the committed figures from a clean clone with one command (seeds fixed).
- The Streamlit app starts with `streamlit run app/streamlit_app.py` and works without a database.
- With `docker compose up`, `joinviz compare-pg` runs on the example query and prints PostgreSQL’s order next to ours.
- The README has: one-paragraph pitch, live demo link, a screenshot, install and run instructions, the algorithm list with paper citations, a results section with real measured numbers and the command to reproduce them, limitations, and a license.
- No secrets, data dumps or large files in git.

## 11. Limitations to state honestly in the README

- The cost model is simplified (independence assumption, `C_out`), so “optimal under our model” does not mean “fastest on PostgreSQL”.
- Only inner equi-joins are supported.
- Timings depend on hardware and caching.
- Results on synthetic graphs do not automatically carry over to real workloads.

## 12. Nice-to-have ideas (only after the core is finished)

- A second cost model and a view showing how the best order changes with it.
- An experiment showing the effect of cardinality estimation errors: perturb selectivities by a random factor, re-optimize, and measure how much the true cost of the chosen plan grows. This connects directly to the JOB paper and makes a good README section.
- Export of any plan to DOT and PNG.

## 13. First message to send to Claude Code

Copy this as the first prompt, with this document saved as `SPEC.md` in an empty folder:

“Read SPEC.md fully. Create the repository structure for milestone 1, set up CI, then continue milestone by milestone as described in section 9. Commit after each milestone and keep a running list of decisions in docs/DECISIONS.md. Stop and ask me only if a decision would be expensive to undo.”
