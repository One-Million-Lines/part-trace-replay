import argparse
import json
from pathlib import Path
import sys

from .common import read_json
from .replay import reconcile


def main() -> int:
    parser = argparse.ArgumentParser(description="Reconstruct industrial part histories.")
    sub = parser.add_subparsers(dest="command", required=True)
    run = sub.add_parser("replay")
    run.add_argument("inputs", type=Path)
    run.add_argument("--mapping", type=Path, required=True)
    run.add_argument("--out", type=Path, required=True)
    show = sub.add_parser("show")
    show.add_argument("report", type=Path)
    show.add_argument("part_id")
    args = parser.parse_args()
    try:
        if args.command == "replay":
            result = reconcile(args.inputs, args.mapping, args.out)
            print(json.dumps(result["summary"], indent=2))
        else:
            result = read_json(args.report)
            print(json.dumps(result["histories"][args.part_id], indent=2))
        return 0
    except (ValueError, OSError, KeyError, TypeError) as exc:
        print(f"part-trace-replay: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
