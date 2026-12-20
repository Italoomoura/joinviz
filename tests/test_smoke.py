import joinviz
from joinviz.cli import main


def test_version() -> None:
    assert joinviz.__version__


def test_cli_runs() -> None:
    assert main([]) == 0
