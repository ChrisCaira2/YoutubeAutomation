"""Free YouTube research from the command line. Run from backend/:

  ../.venv/bin/python -m research scan "miracle on ice" --niche "sports history documentary"
  ../.venv/bin/python -m research shorts "gta 6 funny moments" "gta 6 kai cenat"

Writes a markdown report to media/research/ and prints where. Costs nothing: no Claude, no paid data.
"""
import argparse
import re
from datetime import date
from pathlib import Path

from . import scan

OUT = Path(__file__).resolve().parents[2] / "media" / "research"


def main() -> None:
    parser = argparse.ArgumentParser(prog="research", description="What's working on YouTube, from free reads")
    sub = parser.add_subparsers(dest="command", required=True)
    p = sub.add_parser("scan", help="outliers on a topic and in its niche, their openings, and what viewers ask")
    p.add_argument("topic", nargs="+")
    p.add_argument("--niche", action="append", default=[], help="a search for the wider niche (this month); repeatable")
    p = sub.add_parser("shorts", help="Shorts beating their channel's normal, from channels these searches find")
    p.add_argument("queries", nargs="+")
    p.add_argument("--window", default="month", choices=["week", "month", "year", "any"])
    p.add_argument("--must", action="append", default=[], help="keep only Shorts whose title has one of these words; repeatable")
    args = parser.parse_args()

    if args.command == "scan":
        found = scan.scan(args.topic, args.niche or args.topic)
        title = args.topic[0]
    else:
        found = {"date": date.today().isoformat(), "shorts": scan.short_outliers(args.queries, args.window, must=args.must)}
        title = f"Shorts: {args.queries[0]}"
    OUT.mkdir(parents=True, exist_ok=True)
    path = OUT / f"{date.today().isoformat()}-{re.sub(r'[^a-z0-9]+', '-', title.lower()).strip('-')[:50]}.md"
    path.write_text(scan.report(found, title))
    print(path)


if __name__ == "__main__":
    main()
