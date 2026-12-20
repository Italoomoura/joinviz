"""Command line interface. Subcommands are added in later milestones."""

from __future__ import annotations

import argparse

from joinviz import __version__


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="joinviz", description=__doc__)
    parser.add_argument("--version", action="version", version=f"joinviz {__version__}")
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    parser.parse_args(argv)
    parser.print_help()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
