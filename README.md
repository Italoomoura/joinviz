# joinviz: join ordering visualizer and benchmark

[![CI](https://github.com/Italoomoura/joinviz/actions/workflows/ci.yml/badge.svg)](https://github.com/Italoomoura/joinviz/actions/workflows/ci.yml)

**Live demo:** <https://joinviz.streamlit.app/>

joinviz takes a SQL query with several inner joins, turns it into a query graph, and finds join orders with six algorithms: exhaustive search, left-deep dynamic programming, DPsize, DPccp, the greedy GOO heuristic and an A* search. It draws the graph and every join tree, compares their cost under one explicit cost model, benchmarks the algorithms on synthetic query shapes, and compares the result with the order PostgreSQL chooses, optionally timing each order on a real database. Every number in this README comes from a command in this repository that you can rerun.

![The app: query graph and comparison of algorithms](docs/img/app_graph.jpg)

![The app: join trees chosen by each algorithm](docs/img/app_plans.jpg)

## Why join order matters

A query joining n tables can be evaluated in a number of orders that grows faster than exponentially in n. All orders give the same result, but the sizes of the intermediate results differ, sometimes by orders of magnitude. In the chain example above (`examples/chain.sql`), the best left-deep order produces 1.994 times as many intermediate rows as the best bushy order.

## Install and run

Requires Python 3.11 or newer.

```bash
git clone https://github.com/Italoomoura/joinviz.git && cd joinviz
python -m venv .venv
. .venv/bin/activate                 # Windows: .venv\Scripts\activate
pip install -e ".[app,pg,dev]"       # or just "." for the library and CLI
```

Optimize one query (SQL plus a small statistics file, or a query graph YAML):

```bash
joinviz optimize examples/chain.sql --stats examples/chain.yaml
joinviz optimize examples/movies.sql --stats examples/movies.yaml --format json
joinviz optimize examples/chain.sql --stats examples/chain.yaml --format dot --algo dpccp
```

Run the app (works without a database):

```bash
streamlit run app/streamlit_app.py
```

Reproduce the benchmark figures in `results/` (about 2.5 minutes on a laptop):

```bash
joinviz bench
```

Compare with PostgreSQL (needs Docker):

```bash
docker compose up -d                 # PostgreSQL 17.12 on localhost:55432 with a synthetic dataset
joinviz compare-pg examples/synthetic.sql --time
```

The app also shows PostgreSQL's plan when `JOINVIZ_PG_DSN` is set, for example `postgresql://joinviz:joinviz@localhost:55432/joinviz`. To use the IMDB data of the Join Order Benchmark instead, see [docs/JOB.md](docs/JOB.md).

## Algorithms

All algorithms share one interface, `optimize(graph, cost_model) -> Plan`, and never build cross products. Details, counting conventions and the tests behind each claim are in [docs/ALGORITHMS.md](docs/ALGORITHMS.md).

| Algorithm | Plans | Guarantee | Source |
|---|---|---|---|
| `brute_force` | bushy | optimal; enumerates every tree (n ≤ 9, ground truth for tests) | — |
| `dp_left_deep` | left-deep | optimal among left-deep trees | the dynamic programming approach of Selinger et al., "Access Path Selection in a Relational Database Management System", SIGMOD 1979 |
| `dpsize` | bushy | optimal; enumerates plans by size | described and analyzed in Moerkotte and Neumann (below) |
| `dpccp` | bushy | optimal; enumerates only csg-cmp-pairs | G. Moerkotte and T. Neumann, "Analysis of Two Existing and One New Dynamic Programming Algorithm for the Generation of Optimal Bushy Join Trees without Cross Products", VLDB 2006 |
| `goo` | bushy | none (greedy) | L. Fegaras, "A New Heuristic for Optimizing Large Queries", DEXA 1998 |
| `astar` | left-deep | optimal among left-deep trees under `C_out`; consistent heuristic, proof in [docs/ASTAR.md](docs/ASTAR.md) | — |

Related work used for context: V. Leis, A. Gubichev, A. Mirchev, P. Boncz, A. Kemper and T. Neumann, "How Good Are Query Optimizers, Really?", PVLDB 2015, which introduced the Join Order Benchmark. DPconv (Stoian and Kipf, SIGMOD 2024) is a stretch goal that is not implemented; see [docs/DPCONV.md](docs/DPCONV.md).

### Cost model

Cardinalities follow the independence assumption: joining sets A and B gives `card(A) * card(B) * product of the selectivities of the edges between A and B`. The cost of a plan is `C_out`, the sum of the cardinalities of all join results, including the final one (which is the same for every plan, so it never changes the ranking). The cost model is a class with `join_cost(left, right)`, so other models can be plugged in.

## Results

All numbers below come from `joinviz bench` (committed output: [`results/bench.csv`](results/bench.csv), command and settings in [`results/README.md`](results/README.md)): seeded synthetic graphs, 5 seeds per size, n from 3 to 16 (12 for cliques, 14 for stars). Relative cost is the plan's `C_out` divided by the optimum found by DPccp. Costs and counts reproduce exactly; times were measured on one Windows laptop with Python 3.13 and will differ elsewhere.

**Correctness.** On 200 seeded random connected graphs with 3 to 8 relations, DPsize and DPccp return exactly the brute-force optimum, and the number of pairs DPccp enumerates matches the closed forms for chains, stars and cliques (`pytest tests/test_dpccp.py`).

**Plan quality** (largest n per topology, mean and worst over 5 seeds):

| Topology (n) | GOO mean | GOO worst | left-deep DP mean | left-deep DP worst |
|---|---|---|---|---|
| chain (16) | 1.051 | 1.151 | 1.236 | 2.105 |
| cycle (16) | 2.172 | 5.729 | 4.664 | 17.931 |
| star (14) | 1.000 | 1.000 | 1.000 | 1.000 |
| clique (12) | 1.010 | 1.049 | 1.000 | 1.000 |

Over all sizes, GOO found the optimal plan in 33% of chain graphs and 39% of cycle graphs; its worst case was 9.17 times the optimum (cycle). The left-deep DP's worst case was 146 times the optimum (a 6-relation chain). On stars both are always optimal: without cross products every plan on a star is a chain of joins through the hub, and joining spokes in order of increasing result size is optimal under this cost model.

**Optimization time** (median, milliseconds) and **pairs of sub-plans tested** at the largest n:

| Topology (n) | DPccp | DPsize | left-deep DP | A* (left-deep) | GOO | pairs tested DPccp / DPsize |
|---|---|---|---|---|---|---|
| chain (16) | 3.7 | 4.4 | 1.5 | 1.3 | 0.8 | 680 / 7,260 |
| cycle (16) | 8.4 | 10.5 | 3.6 | 2.0 | 0.8 | 1,800 / 15,296 |
| star (14) | 257 | 2,516 | 163 | 2.0 | 0.8 | 53,248 / 14,281,579 |
| clique (12) | 723 | 1,152 | 70 | 2.6 | 0.9 | 261,625 / 4,864,993 |

DPsize costs exactly the same csg-cmp-pairs as DPccp but tests many more candidate pairs; the gap is largest on stars (268 times as many pairs at n = 14), as the DPccp paper predicts. A* returns exactly the left-deep DP's plan on all 1,100 benchmark graphs while costing far fewer candidate joins (117 instead of 53,261 on 14-relation stars), because its lower bound prunes most of the search space. How much it prunes depends on the data: on stars its median time is 2.0 ms at n = 14 but 25 ms at n = 12 (see the time figure), so the gain is not monotone in n.

![Optimization time vs n](results/figures/time_vs_n.png)
![Relative cost vs n](results/figures/relative_cost_vs_n.png)
![Pairs tested vs n](results/figures/pairs_tested_vs_n.png)

**PostgreSQL.** On the synthetic Docker dataset (6 tables in a cycle, about 440,000 rows), `joinviz compare-pg examples/synthetic.sql --time --repeats 5`, with statistics read from PostgreSQL, gave:

| Order from | `C_out` (our model) | vs best | median time (ms) |
|---|---|---|---|
| PostgreSQL's own plan | 26,965 | 1.024 | 39.1 |
| DPccp (optimal) | 26,334 | 1.000 | 29.6 |
| GOO | 31,340 | 1.190 | 32.0 |

All forced orders kept the requested tree shape. On this small dataset every order runs in 30 to 40 ms, so a 19% difference in `C_out` does not translate into a visible runtime difference; that is exactly the gap between "optimal under our model" and "fastest on PostgreSQL" listed in the limitations. Timings come from PostgreSQL 17.12 in Docker Desktop on the same laptop, after one warm-up run.

## Limitations

- The cost model is simplified (independence assumption, `C_out`), so "optimal under our model" does not mean "fastest on PostgreSQL".
- Only inner equi-joins are supported; outer joins, subqueries, grouping and window functions are rejected.
- Timings depend on hardware, caching and configuration.
- Results on synthetic graphs do not automatically carry over to real workloads; the synthetic generator's selectivity model is a choice documented in [docs/DECISIONS.md](docs/DECISIONS.md).
- PostgreSQL can still swap the inputs of a join (for example the hash build side) when an order is forced; only the tree shape is fixed.
- Everything is pure Python, so absolute times are much higher than in a database optimizer; only relative comparisons are meaningful.

## Repository layout

```
joinviz/            graph.py, parser.py, cost.py, plans.py, synth.py, bench.py, pg.py, viz.py, cli.py
joinviz/algos/      brute_force.py, dp_left_deep.py, dpsize.py, dpccp.py, goo.py, astar.py
app/                streamlit_app.py
examples/           example queries with statistics
results/            committed benchmark CSV and figures
docker/, docker-compose.yml   PostgreSQL with the synthetic dataset
docs/               DECISIONS.md, ALGORITHMS.md, ASTAR.md, DPCONV.md, JOB.md
tests/              pytest suite (PostgreSQL tests run when JOINVIZ_PG_DSN is set)
```

## Development

```bash
ruff check . && ruff format --check .
pytest --cov=joinviz.algos
JOINVIZ_PG_DSN=postgresql://joinviz:joinviz@localhost:55432/joinviz pytest tests/test_pg.py
```

CI runs lint, the test suite with an 85% coverage gate on the algorithms, and the PostgreSQL integration tests against a PostgreSQL service container.

## License

MIT, see [LICENSE](LICENSE). Copyright (c) 2026 Italo de Moura Santos.
