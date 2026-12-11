"""`python -m pipeline.texts …`: dieselben Befehle wie `monitor texts …`.

Lädt weder Polars noch DuckDB. Für Rechner ohne AVX2, wo `monitor`
schon beim Start scheitern kann.
"""

import argparse
import sys

from . import cli


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(prog="python -m pipeline.texts")
    sub = parser.add_subparsers(dest="command", required=True)
    cli.register(sub)
    args = parser.parse_args(["texts", *(sys.argv[1:] if argv is None else argv)])
    cli.run(args)


if __name__ == "__main__":
    main()
