import json
from pathlib import Path

import pytest

from joinviz.cli import main

EXAMPLES = Path(__file__).parent.parent / "examples"


@pytest.mark.parametrize("name", ["movies", "sales_star", "chain"])
def test_optimize_examples(name: str, capsys) -> None:
    sql = EXAMPLES / f"{name}.sql"
    assert main(["optimize", str(sql), "--stats", str(EXAMPLES / f"{name}.yaml")]) == 0
    out = capsys.readouterr().out
    for algo in ["brute_force", "dp_left_deep", "dpsize", "dpccp", "goo"]:
        assert algo in out


def test_optimize_json_and_dot(capsys) -> None:
    sql = str(EXAMPLES / "chain.sql")
    stats = str(EXAMPLES / "chain.yaml")
    assert main(["optimize", sql, "--stats", stats, "--format", "json", "--algo", "dpccp"]) == 0
    data = json.loads(capsys.readouterr().out)
    assert data["results"][0]["algorithm"] == "dpccp"
    assert data["results"][0]["relative_cost"] == 1.0
    assert main(["optimize", sql, "--stats", stats, "--format", "dot", "--algo", "goo"]) == 0
    assert capsys.readouterr().out.startswith("digraph plan")


def test_optimize_graph_yaml(tmp_path, capsys) -> None:
    import yaml

    from joinviz.synth import generate

    p = tmp_path / "g.yaml"
    p.write_text(yaml.safe_dump(generate("clique", 10).to_dict()), encoding="utf-8")
    assert main(["optimize", str(p)]) == 0
    out = capsys.readouterr().out
    assert "Skipped (too many relations): brute_force" in out
    assert main(["optimize", str(p), "--stats", "x.yaml"]) == 2


def test_errors_are_reported(tmp_path, capsys) -> None:
    bad = tmp_path / "bad.sql"
    bad.write_text("SELECT * FROM a LEFT JOIN b ON a.id = b.id", encoding="utf-8")
    assert main(["optimize", str(bad)]) == 2
    assert "inner joins" in capsys.readouterr().err
    disconnected = tmp_path / "d.sql"
    disconnected.write_text("SELECT * FROM a, b", encoding="utf-8")
    assert main(["optimize", str(disconnected)]) == 2
    assert main(["optimize", str(tmp_path / "missing.sql")]) == 2
