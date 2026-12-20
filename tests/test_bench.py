from pathlib import Path

from joinviz import bench
from joinviz.cli import main


def test_run_benchmark_small() -> None:
    rows = bench.run_benchmark(topologies=["chain", "star"], n_min=3, n_max=5, seeds=2, repeats=1)
    algos = {r.algorithm for r in rows}
    assert {"dpccp", "dpsize", "goo", "dp_left_deep", "brute_force"} <= algos
    for r in rows:
        assert r.relative_cost >= 1 - 1e-9
        if r.algorithm in ("dpccp", "dpsize", "brute_force"):
            assert abs(r.relative_cost - 1) < 1e-9
    # costs are deterministic; only times may differ between runs
    again = bench.run_benchmark(topologies=["chain", "star"], n_min=3, n_max=5, seeds=2, repeats=1)
    assert [(r.cost, r.plans_considered) for r in rows] == [
        (r.cost, r.plans_considered) for r in again
    ]


def test_csv_roundtrip_and_plots(tmp_path: Path) -> None:
    rows = bench.run_benchmark(topologies=["cycle"], n_min=3, n_max=4, seeds=1, repeats=1)
    path = tmp_path / "b.csv"
    bench.write_csv(rows, path)
    back = bench.read_csv(path)
    assert [(r.algorithm, r.n, r.cost) for r in back] == [(r.algorithm, r.n, r.cost) for r in rows]
    paths = bench.plot_results(back, tmp_path / "fig")
    assert all(p.exists() and p.stat().st_size > 0 for p in paths)
    summary = bench.summary_table(back)
    assert {s["algorithm"] for s in summary} >= {"dpccp", "goo"}


def test_bench_cli(tmp_path: Path, capsys) -> None:
    out = tmp_path / "res"
    args = [
        "bench",
        "--topology",
        "chain",
        "--n-max",
        "4",
        "--seeds",
        "1",
        "--repeats",
        "1",
        "--out",
        str(out),
    ]
    assert main(args) == 0
    assert (out / "bench.csv").exists()
    assert (out / "figures" / "time_vs_n.png").exists()
    assert main(["bench", "--plot-only", "--out", str(out)]) == 0
    assert "dpccp" in capsys.readouterr().out
