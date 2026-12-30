"""Offline demo: matches one real parts list, hiding the part numbers, then checks the answers."""
import json
import sys
from importlib.resources import files
from pathlib import Path

from . import catalogue
from .boms import Line
from .cli import verdict, weights
from .match import Matcher


def read(folder: Path) -> tuple[dict, dict]:
    return json.loads((folder / "examples" / "project.json").read_text()), json.loads((folder / "study" / "results.json").read_text())


def match_all(lines: list[dict]) -> list[dict]:
    w = weights()
    matcher, out = Matcher(catalogue.load(), w), []
    for l in lines:
        found, none = matcher.rank(Line("", l["value"], l["description"], l["footprint"]))
        truth = matcher.catalogue.resolve_line(l["mpn"])
        parts = [{"name": matcher.catalogue.parts[m.part].name, "about": matcher.catalogue.parts[m.part].description, "chance": round(m.chance, 4),
                  "right": bool(truth) and matcher.catalogue.shapes[m.part] == matcher.catalogue.shapes[truth[0]]} for m in found[:3]]
        out.append(l | {"found": parts, "none": round(none, 4), "verdict": verdict(parts[0]["chance"] if parts else 0, none, w["cut_off"])})
    return out


def run_demo(folder: Path) -> int:
    try:
        project, study = read(folder)
    except FileNotFoundError as error:
        print(f"Run the demo from the project folder. Missing: {error.filename}", file=sys.stderr)
        return 2
    rows = match_all(project["lines"])
    print(f"Parts list from {project['project']}, with its part numbers hidden:\n")
    for r in rows:
        best = r["found"][0] if r["found"] else {"name": "", "chance": 0, "right": False}
        text = " / ".join(t for t in (r["value"], r["description"]) if t)
        print(f"{r['verdict']:<17}{text[:42]:<43}{best['name']:<24}{best['chance']:>4.0%}  {'right' if best['right'] else 'wrong'} (list says {r['mpn']})")
    m = study["methods"]
    ours, plain = m["partmatch"], m["exact lookup"]
    print(f"\nOn {study['projects']['test']} other projects: {ours['no_touch']:.0%} of known parts matched with no human look, {ours['precision']:.1%} of those right.")
    print(f"Exact lookup: {plain['no_touch']:.0%} matched, {plain['precision']:.1%} right.")
    data = json.dumps({"project": project["project"], "rows": rows, "study": study}, separators=(",", ":"), ensure_ascii=False).replace("<", "\\u003c")
    out = folder / "demo" / "index.html"
    out.parent.mkdir(exist_ok=True)
    out.write_text(files("partmatch").joinpath("page.html").read_text().replace("__DATA__", data))
    print("Wrote demo/index.html")
    return 0
