"""Command-line access to the synthetic Librarian index."""
import argparse
import json
import sqlite3
import sys

from .index import index
from .ingest import STATUS
from .router import ask


def main(argv=None):
    parser = argparse.ArgumentParser(prog="python -m Engine")
    commands = parser.add_subparsers(dest="command", required=True)
    build = commands.add_parser("index", help="refresh the Test-Vault index")
    mode = build.add_mutually_exclusive_group()
    mode.add_argument("--audit", action="store_true", help="hash every note")
    mode.add_argument("--rebuild", action="store_true", help="reparse the complete fixture")
    query = commands.add_parser("ask", help="query the committed fixture index")
    query.add_argument("question")
    query.add_argument("--canon", choices=sorted(STATUS | {"all"}), default="confirmed")
    query.add_argument("--continuity", default="standalone")
    query.add_argument("--volume")
    args = parser.parse_args(argv)
    try:
        if args.command == "index":
            result = index(audit=args.audit, rebuild=args.rebuild)
        else:
            result = ask(args.question, canon=args.canon, continuity=args.continuity,
                         volume=args.volume)
    except (ValueError, OSError, sqlite3.Error) as exc:
        print(json.dumps({"error": str(exc)}), file=sys.stderr)
        return 1
    print(json.dumps(result))
    return 0


if __name__ == "__main__":
    sys.exit(main())
