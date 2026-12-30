"""Reads parts lists (CSV) from many design tools into one simple form."""
import csv
import io
import re
from dataclasses import dataclass
from pathlib import Path

COLUMNS = [  # first rule that fits a title wins; order matters
    ("skip", r"digi-?key|mouser|lcsc|jlc|farnell|newark|arrow|supplier|distributor|vendor|seller|price|stock|url|link|datasheet|height|status|desc.*\d$|octopart"),
    ("mpn", r"^mpn\d?$|^m/?pn$|^mp$|(mfr|mfg|manufacturer|manufacture|manf)s?[ ._#-]*(part|p/?n|no|num|#)|manufacturer_part|^mfr\.?\s*#|^mfpn$|^part ?number$|^manufacturer part$"),
    ("maker", r"manufacturer|^mfr|^mfg|^mf$|^maker|^brand"),
    ("ref", r"^ref|designator|^parts$|refdes|^location"),
    ("value", r"^value$|^comment$|^val$|^part$|^name$|^component$|^device$|^item name$"),
    ("description", r"descr|^type$|^function"),
    ("footprint", r"footprint|package|^case"),
]


@dataclass(frozen=True)
class Line:
    ref: str
    value: str
    description: str
    footprint: str
    mpn: str = ""      # the answer when known, never shown to the matcher
    source: str = ""

    @property
    def text(self) -> str:
        return " ".join(t for t in (self.value, self.description, self.footprint) if t)


def decode(raw: bytes) -> str:
    for encoding in ("utf-8-sig", "utf-16", "latin-1"):
        if encoding == "utf-16" and raw[:2] not in (b"\xff\xfe", b"\xfe\xff"):
            continue
        try:
            return raw.decode(encoding).replace("\0", "")
        except UnicodeDecodeError:
            continue
    return ""


def title_of(cell: str) -> str | None:
    cell = " ".join(cell.strip().lower().split())
    return next((name for name, rule in COLUMNS if re.search(rule, cell)), None) if cell else None


def parse(text: str, source: str = "") -> list[Line]:
    """Lines of a parts list. Empty when no row looks like a title row."""
    best: tuple[int, list[list[str]], int] = (0, [], 0)
    for delimiter in ",;\t":
        try:
            rows = list(csv.reader(io.StringIO(text), delimiter=delimiter))
        except csv.Error:
            continue
        for number, row in enumerate(rows[:20]):
            known = {title_of(c) for c in row} - {None, "skip"}
            if len(known) > best[0] and known & {"value", "description", "mpn"}:
                best = (len(known), rows, number)
    if best[0] < 2:
        return []
    _, rows, start = best
    where: dict[str, int] = {}
    for column, cell in enumerate(rows[start]):
        name = title_of(cell)
        if name and name != "skip":
            where.setdefault(name, column)
    get = lambda row, name: " ".join(row[where[name]].split()) if name in where and where[name] < len(row) else ""
    return [Line(get(r, "ref"), get(r, "value"), get(r, "description"), get(r, "footprint"), get(r, "mpn"), source)
            for r in rows[start + 1:] if any(c.strip() for c in r)]


def load_folder(folder: Path) -> list[Line]:
    return [line for f in sorted(folder.glob("*.csv")) for line in parse(decode(f.read_bytes()), f.name.rsplit("__", 1)[0])]
