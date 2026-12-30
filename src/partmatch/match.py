"""Finds candidate parts for a messy line and gives each a probability.

Candidates come from part numbers in the text (whole, cut short, with an ordering code, or one typing slip)
and from the description. A small logit with an extra "not in the catalogue" choice weighs the evidence.
"""
import json
import math
import re
from collections import Counter, defaultdict
from dataclasses import dataclass
from importlib.resources import files

import numpy as np

from .boms import Line
from .catalogue import Catalogue, squash

FEATURES = ["whole number", "ordering code left over", "number cut short", "characters missing", "one slip", "whole parts sharing the start",
            "words in common", "same package", "different package", "same voltage", "different voltage", "number in value column", "name length", "best words",
            "whole, but longer variants exist", "value column names another number"]
NONE = ["always", "text has a part number", "an unknown number is longer"]
SPLIT = re.compile(r"[\s,;|()\[\]{}『』\"'=<>]+")
WORD = re.compile(r"[a-z]{2,}|\d+(?:\.\d+)?(?:[a-z]+)?|[a-z]\d+[a-z]*")
PACKAGE = re.compile(r"(?:T?SOT|TO|DO|SOD|SC|T?SSOP|[LTUV]*QFN|W?SON|[LT]*QFP|SOIC|SOP|SOJ|PDIP|DIP|[UTVWF]*BGA|DFN|MSOP|HTSSOP|PLCC|WLCSP|SM[ABC]|SIP)[-_ ]?\d*(?:-\d+)?", re.I)
VOLTS = re.compile(r"(?<![\d.])(\d{1,2}(?:\.\d+)?)\s?V(?![a-z0-9])|(?<!\d)(\d)V(\d)(?!\d)", re.I)
STOP = {"ic", "smd", "smt", "the", "and", "for", "with", "of", "to", "in", "pin", "mm", "package", "ti", "tr"}
SAME = {"regulator": "ldo", "reg": "ldo", "opamp": "amp", "amplifier": "amp", "mosfet": "fet", "transistor": "trans", "microcontroller": "mcu", "transceiver": "xcvr",
        "converter": "conv", "schottky": "schottky", "memory": "mem", "operational": "op", "channel": "ch", "chan": "ch", "nch": "ch"}
MAX_CANDIDATES = 40


@dataclass(frozen=True)
class Match:
    part: int
    chance: float


def words(text: str) -> set[str]:
    return {SAME.get(w, w) for w in WORD.findall(text.lower().replace("op amp", "op amp ")) if w not in STOP}


def packages(text: str) -> set[str]:
    """Package family and pin count, "SOT-23-5" and "TSSOP 14" style. Only the family and first number are kept."""
    out = set()
    for m in PACKAGE.findall(text):
        m = m.upper().replace("_", "-").replace(" ", "-")
        family = re.sub(r"[-\d]", "", m)
        number = re.search(r"\d+", m)
        family = {"TSOT": "SOT", "SOP": "SOIC", "PDIP": "DIP", "VSSOP": "MSOP"}.get(family, re.sub(r"^[LTUVWH]+(QFN|QFP|SON|BGA)$", r"\1", family))
        if number:
            out.add(family + number[0])
    return out


def volts(text: str) -> set[float]:
    return {float(a) if a else float(f"{b}.{c}") for a, b, c in VOLTS.findall(text)}


def numbers(text: str) -> list[str]:
    """Pieces that could be part numbers: letters and digits, four characters or more."""
    pieces = [p for p in SPLIT.split(text) if p]
    joined = [a + b for a, b in zip(pieces, pieces[1:]) if a.isalpha() and len(a) <= 5 and b[:1].isdigit()]  # "LM 358"
    out = []
    for p in pieces + joined:
        s = squash(p)
        if 4 <= len(s) <= 30 and re.search(r"\d", s) and (re.search(r"[A-Z]", s) or len(s) == 4) and ":" not in p and not PACKAGE.fullmatch(p) and not re.fullmatch(r"\d+(OHM|MM|MHZ|KHZ|UF|NF|PF|PIN|MIL|MA|MW)", s):
            out.append(s)
    return list(dict.fromkeys(out))


def cuts(s: str) -> set[str]:
    return {s[:i] + s[i + 1:] for i in range(len(s))}


class Matcher:
    def __init__(self, catalogue: Catalogue, weights: dict | None = None):
        self.catalogue = catalogue
        self.words = [words(p.text) for p in catalogue.parts]
        count = Counter(w for ws in self.words for w in ws)
        total = len(self.words)
        self.rarity = {w: math.log(total / n) for w, n in count.items()}
        self.norm = [math.sqrt(sum(self.rarity[w] ** 2 for w in ws)) or 1.0 for ws in self.words]
        self.with_word = defaultdict(list)
        for i, ws in enumerate(self.words):
            for w in ws:
                self.with_word[w].append(i)
        self.packages = [packages(f"{p.footprint.split(':')[-1]} {p.description}") for p in catalogue.parts]
        self.volts = [volts(p.description) for p in catalogue.parts]
        self.slips = defaultdict(set)
        for i, s in enumerate(catalogue.shapes):
            if len(s) >= 6 and "?" not in s:
                for c in cuts(s) | {s}:
                    self.slips[c].add(i)
        weights = weights or json.loads(files("partmatch").joinpath("weights.json").read_text())
        self.w = np.array([weights["parts"][k] for k in FEATURES])
        self.none = np.array([weights["none"][k] for k in NONE])

    def by_words(self, line_words: set[str], top: int = 12) -> dict[int, float]:
        totals: dict[int, float] = defaultdict(float)
        known = [w for w in line_words if w in self.rarity]
        for w in known:
            if len(self.with_word[w]) < 6000:
                for i in self.with_word[w]:
                    totals[i] += self.rarity[w] ** 2
        size = math.sqrt(sum(self.rarity[w] ** 2 for w in known)) or 1.0
        best = sorted(totals, key=lambda i: (-totals[i] / self.norm[i], i))[:top]
        return {i: totals[i] / self.norm[i] / size for i in best}

    def overlap(self, line_words: set[str], i: int) -> float:
        both = line_words & self.words[i]
        size = math.sqrt(sum(self.rarity.get(w, 0) ** 2 for w in line_words)) or 1.0
        return sum(self.rarity[w] ** 2 for w in both) / self.norm[i] / size

    def evidence(self, line: Line) -> tuple[list[int], np.ndarray, np.ndarray]:
        """Candidate parts, their feature rows, and the features of "not in the catalogue"."""
        cat, found = self.catalogue, {}
        in_value = set(numbers(line.value))
        explained = set()  # numbers in the value column that lead to a part
        tokens = numbers(f"{line.value} {line.description}")

        def note(i, kind, left=0, missing=0, token=""):
            strength = {"whole": 3, "short": 2, "slip": 1}[kind] - 0.05 * (left + missing)
            if i not in found or strength > found[i][0]:
                found[i] = (strength, kind, left, missing, token)
        unknown = False
        for token in tokens:
            hit = cat.resolve(token)
            if hit and cat.fits(hit[0], token) is None:
                explained.add(token)
                token = token[2:]  # resolved without the maker's prefix
                in_value |= {token} if "SN" + token in in_value or "MC" + token in in_value or "CD" + token in in_value else set()
            if hit:
                solid = len(cat.shapes[hit[0]])
                for i in cat.by_start.get(token[:3], ()):  # every part that spells the same start
                    if cat.shapes[i] == cat.shapes[hit[0]] or (left := cat.fits(i, token)) is not None and len(cat.shapes[i]) == solid:
                        note(i, "whole", hit[1], 0, token)
            longer = [i for i in cat.by_start.get(token[:3], ()) if len(cat.shapes[i]) > len(token) and cat.fits(i, token + cat.shapes[i][len(token):].replace("?", "A")) == 0]
            for i in longer[:60]:
                note(i, "short", 0, len(cat.shapes[i]) - len(token), token)
            if hit or longer:
                explained.add(token)
            if not hit and not longer:
                unknown = True
                if len(token) >= 6:
                    near = set().union(*(self.slips.get(c, set()) for c in cuts(token) | {token}))
                    for i in near:
                        if one_slip(token, cat.shapes[i]):
                            note(i, "slip", 0, 0, token)
        stated = volts(f"{line.value} {line.description}")
        if len(stated) == 1:  # "AMS1117, 3.3V" is tried as AMS1117-3.3
            v = f"{min(stated):.1f}".replace(".", "")
            for token in tokens:
                for i in cat.by_start.get(token[:3], ()):
                    if cat.shapes[i] == token + v:
                        note(i, "whole", 0, 0, token)
        line_words = words(line.text)
        similar = self.by_words(line_words)
        chosen = sorted(found, key=lambda i: (-found[i][0], -self.overlap(line_words, i), i))[:MAX_CANDIDATES]
        chosen += [i for i in similar if i not in found]
        line_packages, line_volts = packages(f"{line.footprint} {line.description} {line.value}"), volts(f"{line.value} {line.description}")
        whole = sum(1 for i in chosen if i in found and found[i][1] == "whole")
        short = sum(1 for i in chosen if i in found and found[i][1] == "short")
        stray = bool(in_value - explained)
        shared = [self.overlap(line_words, i) for i in chosen]
        top = max(shared, default=0.0)
        rows = []
        for i, common in zip(chosen, shared):
            _, kind, left, missing, token = found.get(i, (0, "", 0, 0, ""))
            has_package = bool(line_packages and self.packages[i])
            has_volts = bool(line_volts and self.volts[i])
            rows.append([kind == "whole", min(left, 8) / 4, kind == "short", min(missing, 8) / 4, kind == "slip",
                         math.log(whole if kind == "whole" else short) if kind in ("whole", "short") else 0.0, common,
                         has_package and bool(line_packages & self.packages[i]), has_package and not line_packages & self.packages[i],
                         has_volts and bool(line_volts & self.volts[i]), has_volts and not line_volts & self.volts[i],
                         token in in_value and token != "", min(len(cat.shapes[i]), 14) / 10 if kind else 0.0, common >= top - 1e-9,
                         math.log1p(short) if kind == "whole" else 0.0, stray and token not in in_value])
        return chosen, np.array(rows, float).reshape(-1, len(FEATURES)), np.array([1.0, bool(tokens), unknown], float)

    def rank(self, line: Line, evidence=None) -> tuple[list[Match], float]:
        """Best parts first, and the chance that none of them is right. Two drawings of one part share its chance."""
        chosen, rows, none = evidence or self.evidence(line)
        chances = softmax(np.append(rows @ self.w, none @ self.none))
        first, totals = {}, defaultdict(float)
        for k in np.argsort(-chances[:-1], kind="stable"):
            s = self.catalogue.shapes[chosen[k]]
            first.setdefault(s, chosen[k])
            totals[s] += float(chances[k])
        return [Match(first[s], totals[s]) for s in sorted(totals, key=lambda s: -totals[s])], float(chances[-1])


def softmax(x: np.ndarray) -> np.ndarray:
    e = np.exp(x - x.max())
    return e / e.sum()


def one_slip(a: str, b: str) -> bool:
    """One character wrong, missing, extra, or two neighbours swapped."""
    if a == b or abs(len(a) - len(b)) > 1:
        return False
    k = next((k for k in range(min(len(a), len(b))) if a[k] != b[k]), min(len(a), len(b)))
    if len(a) == len(b):
        return a[k + 1:] == b[k + 1:] or a[k:k + 2] == b[k:k + 2][::-1] and a[k + 2:] == b[k + 2:]
    return a[k + 1:] == b[k:] if len(a) > len(b) else a[k:] == b[k + 1:]
