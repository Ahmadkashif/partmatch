"""Download KiCad's symbol library once and keep part names, packages, descriptions and keywords.

Writes src/partmatch/catalogue.tsv.gz, which stays under KiCad's licence (CC BY-SA 4.0)."""
import argparse
import gzip
import re
import tarfile
import urllib.request
from pathlib import Path

VERSION = "10.0.9"
URL = f"https://gitlab.com/kicad/libraries/kicad-symbols/-/archive/{VERSION}/kicad-symbols-{VERSION}.tar.gz"
# Generic drawings, not parts that can be bought.
NOT_PARTS = re.compile(r"^(power|Graphic|Mechanical|Simulation_SPICE|Connector.*|Device|Jumper|Switch|pspice|Fiducial)$")
PROPERTY = re.compile(r'\(property "((?:[^"\\]|\\.)*)" "((?:[^"\\]|\\.)*)"')


def main() -> None:
    args = argparse.ArgumentParser(description=__doc__)
    args.add_argument("--out", type=Path, default=Path("data"))
    args.add_argument("--catalogue", type=Path, default=Path("src/partmatch/catalogue.tsv.gz"))
    options = args.parse_args()
    out, args_out = options.out, options.catalogue
    out.mkdir(parents=True, exist_ok=True)
    archive = out / f"kicad-symbols-{VERSION}.tar.gz"
    if not archive.exists():
        request = urllib.request.Request(URL, headers={"User-Agent": "public-data-fetch"})
        with urllib.request.urlopen(request, timeout=300) as reply:
            archive.write_bytes(reply.read())
    rows = []
    with tarfile.open(archive) as tar:
        for member in tar:
            parts = member.name.split("/")
            if not member.name.endswith(".kicad_sym") or NOT_PARTS.match(parts[1].removesuffix(".kicad_symdir")):
                continue
            text = tar.extractfile(member).read().decode("utf-8", "replace")
            name = re.search(r'\(symbol "((?:[^"\\]|\\.)*)"', text)
            found = dict(PROPERTY.findall(text))
            if name:
                clean = [name[1], parts[1].removesuffix(".kicad_symdir"), found.get("Footprint", ""), found.get("Description", ""), found.get("ki_keywords", "")]
                rows.append([" ".join(c.replace('\\"', '"').split()) for c in clean])
    rows.sort()
    text = "".join("\t".join(r) + "\n" for r in rows)
    args_out.write_bytes(gzip.compress(text.encode(), 9, mtime=0))
    print(len(rows), "parts")


if __name__ == "__main__":
    main()
