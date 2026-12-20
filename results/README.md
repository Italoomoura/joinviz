# Benchmark results

Everything in this folder was produced by one command, run from the repository root:

```bash
joinviz bench
```

That is the default configuration: topologies chain, cycle, star and clique; n from 3 to 16 (chain, cycle), 14 (star) and 12 (clique); seeds 0 to 4; each algorithm timed 3 times, median reported; brute force only up to n = 7. To redraw the figures from `bench.csv` without rerunning: `joinviz bench --plot-only`.

- `bench.csv`: one row per (topology, n, seed, algorithm).
- `figures/time_vs_n.png`: optimization time (median over seeds).
- `figures/relative_cost_vs_n.png`: plan cost divided by the optimal cost (DPccp), for GOO and the left-deep DP (A* is left out because it always equals the left-deep DP).
- `figures/pairs_tested_vs_n.png`: pairs of sub-plans tested by DPsize and DPccp.

Costs, relative costs and plan counts are deterministic and reproduce exactly. Times were measured on one laptop (Windows 11, Python 3.13, single process) and will differ on other hardware.
