# DPconv: not implemented

The spec lists DPconv (Stoian and Kipf, SIGMOD 2024) as a stretch goal, to be attempted only after everything else is done and only after reading the paper.

**What was done:** nothing beyond this note. The paper was not read in full while building this project, and the spec is explicit that a half-correct implementation is worse than none. The only things this repository states about DPconv are those given in the spec: it speeds up join ordering for some cost functions using subset convolution.

**Why it was not attempted:**

- Without reading the paper, the exact cost functions it supports, the transformation used, and its correctness conditions would be guesses. Shipping an algorithm whose optimality claim cannot be backed by the paper and by tests would contradict the rest of this repository, where every exact algorithm is checked against brute force on 200 random graphs.
- `C_out` with the independence assumption, the cost function used here, may or may not be one of the functions the technique applies to; that has to be checked in the paper before any code is written.

**What an implementation would need here:**

1. Read the paper and write down which cost functions are supported and why.
2. If `C_out` (or a cost model that fits this repository's `CostModel` interface) is supported, implement it as `joinviz/algos/dpconv.py` with the common `optimize(graph, cost_model, stats)` signature, and raise a clear error for unsupported cost models (as `astar` does).
3. Add it to the property tests: same optimum as `dpccp` and `brute_force` on the 200 random graphs, plus a test that it rejects unsupported cost models.
4. Add it to the benchmark, where its interest would be the clique topology (largest n), the worst case for DPccp.
