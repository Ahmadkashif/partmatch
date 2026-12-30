"""The list of known parts, and how a full part number is tied to one of them."""
import gzip
import re
from collections import defaultdict
from dataclasses import dataclass, field
from importlib.resources import files

REEL = re.compile(r"(,\d+|-(7|13)(-F)?)$")  # packing codes: "BAV99,215", "BSS138-7-F"
PACKAGE_TAG = re.compile(r"_(TO-?\d+\w*|SOT-?\d+\w*|SO-?\d*\w*|DIP\w*|SOIC\w*|HandSoldering)$", re.I)


@dataclass(frozen=True)
class Part:
    name: str
    library: str
    footprint: str
    description: str
    keywords: str

    @property
    def text(self) -> str:
        return f"{self.description} {self.keywords} {self.footprint.split(':')[-1]} {self.library.replace('_', ' ')}"


def squash(text: str) -> str:
    """Letters and digits only: "LM 358-N" and "lm358n" are the same."""
    return re.sub(r"[^A-Z0-9?]", "", text.upper().replace("Μ", "U"))


def shape(name: str) -> str:
    """KiCad writes "any letter here" as a small x: STM32F103C8Tx. Those become "?"."""
    name = PACKAGE_TAG.sub("", name)
    return squash(re.sub(r"(?<![a-wyz])x+(?![a-wyz])", lambda m: "?" * len(m[0]), name))


@dataclass
class Catalogue:
    parts: list[Part]
    shapes: list[str] = field(init=False)
    by_start: dict[str, list[int]] = field(init=False)

    def __post_init__(self):
        self.shapes = [shape(p.name) for p in self.parts]
        self.by_start = defaultdict(list)
        for i, s in enumerate(self.shapes):
            self.by_start[s[:3]].append(i)

    def fits(self, i: int, number: str) -> int | None:
        """How many characters of a squashed number are left over once part i is matched. None if it does not fit."""
        s = self.shapes[i]
        if len(number) < len(s.rstrip("?")):
            return None
        number_part = number[:len(s)]
        if any(a != b and a != "?" for a, b in zip(s, number_part)):
            return None
        return max(0, len(number) - len(s))

    def resolve_line(self, number: str) -> tuple[int, int] | None:
        """Like resolve, for a cell that may also hold a maker's name: "ST USBLC6-2SC6"."""
        whole = self.resolve(number)
        pieces = [p for p in number.split() if len(p) >= 4 and re.search(r"\d", p)]
        return whole or (next((hit for p in pieces if (hit := self.resolve(p))), None) if " " in number.strip() else None)

    def resolve(self, number: str) -> tuple[int, int] | None:
        """The most specific part whose name starts this number, and the characters left over.

        "LM358DR" is an LM358 with an ordering code. "LM3580" is not: a digit may not follow a digit.
        """
        number = squash(REEL.sub("", number.strip()))
        if number[:4] in ("SN74", "MC74", "CD74") and not any(self.fits(i, number) is not None for i in self.by_start.get(number[:3], ())):
            number = number[2:]  # the maker's prefix on standard logic
        best = None
        for i in self.by_start.get(number[:3], ()):
            left = self.fits(i, number)
            s = self.shapes[i]
            if left is None or len(s) < 4 or not any(c.isdigit() for c in s):
                continue
            if left and s[-1].isdigit() and number[len(s)].isdigit():
                continue
            solid = len(s.replace("?", ""))
            if best is None or solid > best[0]:
                best = (solid, i, left)
        return None if best is None else (best[1], best[2])


def parse(text: str) -> Catalogue:
    return Catalogue([Part(*line.split("\t")) for line in text.splitlines() if line.count("\t") == 4])


def load() -> Catalogue:
    """The catalogue that ships with the code, made from KiCad's symbol library."""
    return parse(gzip.decompress(files("partmatch").joinpath("catalogue.tsv.gz").read_bytes()).decode())
