"""Command line: line, bom, study, demo."""
import argparse
import csv
import json
import sys
from importlib.resources import files
from pathlib import Path

from . import catalogue
from .boms import Line, decode, load_folder, parse
from .match import Matcher


def weights() -> dict:
    return json.loads(files("partmatch").joinpath("weights.json").read_text())


def verdict(chance: float, none: float, cut_off: float) -> str:
    if chance >= cut_off:
        return "take it"
    return "not in catalogue" if none > 0.8 else "look at it"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="partmatch", description="Matches messy parts list lines to exact electronic parts.")
    commands = parser.add_subparsers(dest="command", required=True)
    p = commands.add_parser("line", help="match one line of text")
    p.add_argument("text")
    p.add_argument("--package", default="", help="footprint or package, if known")
    p = commands.add_parser("bom", help="match every line of a CSV parts list")
    p.add_argument("file", type=Path)
    p.add_argument("--out", type=Path, help="write the matches as CSV")
    p = commands.add_parser("study", help="fit the weights and measure on other projects")
    p.add_argument("--data", type=Path, default=Path("data/boms"))
    p.add_argument("--save", action="store_true")
    commands.add_parser("demo", help="offline demo on one real parts list")
    args = parser.parse_args(argv)
    if args.command == "study":
        return do_study(args)
    if args.command == "demo":
        from .demo import run_demo
        return run_demo(Path.cwd())
    w = weights()
    if args.command == "line":
        matcher = Matcher(catalogue.load(), w)
        found, none = matcher.rank(Line("", args.text, "", args.package))
        print(verdict(found[0].chance if found else 0, none, w["cut_off"]))
        for m in found[:5]:
            part = matcher.catalogue.parts[m.part]
            print(f"  {m.chance:>4.0%}  {part.name:<28}{part.description[:80]}")
        print(f"  {none:>4.0%}  none of these")
        return 0
    try:
        lines = parse(decode(args.file.read_bytes()))
    except OSError as error:
        print(error, file=sys.stderr)
        return 2
    if not lines:
        print("No title row found. The list needs columns such as Value, Description, Footprint or MPN.", file=sys.stderr)
        return 2
    matcher, rows = Matcher(catalogue.load(), w), []
    for line in lines:
        if line.mpn:  # a filled part number is evidence too, outside the study
            line = Line(line.ref, f"{line.mpn} {line.value}", line.description, line.footprint)
        found, none = matcher.rank(line)
        best = found[0] if found else None
        rows.append([line.ref, line.value, verdict(best.chance if best else 0, none, w["cut_off"]),
                     matcher.catalogue.parts[best.part].name if best and best.chance > 0.05 else "", f"{best.chance:.3f}" if best else "0"])
    for ref, value, said, name, chance in rows:
        print(f"{said:<17}{ref[:12]:<13}{value[:34]:<35}{name:<26}{chance if name else ''}")
    if args.out:
        with args.out.open("w", newline="") as f:
            csv.writer(f).writerows([["ref", "value", "verdict", "part", "chance"], *rows])
    return 0


def do_study(args) -> int:
    from .study import example, run, save
    lines = load_folder(args.data) if args.data.is_dir() else []
    if not lines:
        print(f"no parts lists in {args.data}. Run: uv run python scripts/fetch_boms.py", file=sys.stderr)
        return 2
    known = catalogue.load()
    result, fitted = run(lines, known)
    print(json.dumps(result))
    if args.save:
        save(Path("study/results.json"), result)
        save(Path("src/partmatch/weights.json"), fitted)
        listed = json.loads(Path("scripts/boms.json").read_text())
        save(Path("examples/project.json"), example(lines, known, {e["repo"]: e["licence"] for e in listed}))
    return 0
