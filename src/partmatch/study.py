"""Fits the evidence weights on some projects and measures the matcher on others."""
import json
import zlib
from pathlib import Path

import numpy as np

from .boms import Line
from .catalogue import Catalogue, squash
from .match import FEATURES, NONE, Matcher, softmax

PRECISION = 0.98  # 99% left almost nothing on the fitting projects, see README
AIMS = (0.99, 0.98, 0.97, 0.95)


def labelled(lines: list[Line], catalogue: Catalogue) -> list[tuple[Line, int | None]]:
    """Lines that name their exact part, each once. The answer is None when the catalogue lacks the part."""
    seen, out = set(), []
    for line in lines:
        number = squash(line.mpn)
        key = (squash(line.value), squash(line.description), number)
        if len(number) < 4 or not any(c.isdigit() for c in number) or not (line.value or line.description) or key in seen:
            continue
        seen.add(key)
        hit = catalogue.resolve_line(line.mpn)
        out.append((line, hit[0] if hit else None))
    return out


def side(source: str) -> str:
    """All lines of one owner go to the same side, so near-copies cannot leak."""
    return "fit" if zlib.crc32(source.split("__")[0].lower().encode()) % 2 else "test"


def same_part(catalogue: Catalogue, a: int, b: int | None) -> bool:
    """KiCad sometimes draws one part twice, for two packages. Either drawing counts."""
    return b is not None and catalogue.shapes[a] == catalogue.shapes[b]


def fit(matcher: Matcher, rows: list[tuple[Line, int | None]], clues: list, ridge: float = 1.0, steps: int = 30) -> dict:
    """Newton steps on a logit that picks one candidate or "none". Takes seconds."""
    n, m = len(FEATURES), len(NONE)
    problems = []
    for (_, truth), (chosen, x, none) in zip(rows, clues):
        full = np.zeros((len(chosen) + 1, n + m))
        full[:-1, :n], full[-1, n:] = x, none
        right = np.array([same_part(matcher.catalogue, i, truth) for i in chosen] + [False])
        if truth is None or not right.any():
            right[-1] = True
        problems.append((full, right))
    w = np.zeros(n + m)
    loss = lambda w: sum(-np.log(softmax(f @ w)[r].sum() + 1e-300) for f, r in problems) + ridge / 2 * w @ w
    now = loss(w)
    for _ in range(steps):
        slope, bend = ridge * w, ridge * np.eye(n + m)
        for f, r in problems:
            p = softmax(f @ w)
            q = np.where(r, p, 0)
            q /= q.sum()
            slope += f.T @ (p - q)
            centred = f - p @ f
            bend += (centred * p[:, None]).T @ centred
        step, size = np.linalg.solve(bend, slope), 1.0
        while (new := loss(w - size * step)) > now and size > 1e-4:
            size /= 2
        w, done, now = w - size * step, now - new < 1e-4, new
        if done:
            break
    return {"parts": dict(zip(FEATURES, w[:n].round(4).tolist())), "none": dict(zip(NONE, w[n:].round(4).tolist()))}


def threshold_for(chances: np.ndarray, right: np.ndarray, precision: float = PRECISION) -> float:
    """Lowest cut-off that keeps the wanted precision on these lines. Above 1 when none does."""
    order = np.argsort(-chances, kind="stable")
    kept = np.cumsum(right[order]) / np.arange(1, len(order) + 1)
    last = np.r_[chances[order][1:] < chances[order][:-1], True]  # a cut cannot split ties
    good = np.flatnonzero((kept >= precision) & last)
    return float(chances[order][good[-1]]) if len(good) else 1.01


def predict(matcher: Matcher, rows, clues) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    chance, right, top5 = [], [], []
    for (line, truth), clue in zip(rows, clues):
        found, _ = matcher.rank(line, clue)
        best = [matcher.catalogue.shapes[f.part] for f in found[:5]]
        answer = None if truth is None else matcher.catalogue.shapes[truth]
        chance.append(found[0].chance if found else 0.0)
        right.append(bool(best) and best[0] == answer)
        top5.append(answer in best)
    return np.array(chance), np.array(right), np.array(top5)


def exact_lookup(catalogue: Catalogue, rows) -> tuple[np.ndarray, np.ndarray]:
    """Baseline: the value column must equal a part name, ignoring case and punctuation."""
    names = set(catalogue.shapes)
    hit = np.array([squash(l.value) in names for l, _ in rows], float)
    return hit, np.array([h > 0 and t is not None and squash(l.value) == catalogue.shapes[t] for h, (l, t) in zip(hit, rows)])


def grams(s: str) -> set[str]:
    s = f"^{s}$"
    return {s[k:k + 2] for k in range(len(s) - 1)}


def nearest_spelling(catalogue: Catalogue, rows) -> tuple[np.ndarray, np.ndarray]:
    """Baseline: the part name most like the value column, by shared letter pairs."""
    names = sorted(set(catalogue.shapes))
    sets = [grams(n) for n in names]
    index: dict[str, list[int]] = {}
    for i, g in enumerate(sets):
        for pair in g:
            index.setdefault(pair, []).append(i)
    size, chance, right = np.array([len(g) for g in sets]), [], []
    for line, truth in rows:
        mine, shared = grams(squash(line.value or line.description)), np.zeros(len(names))
        for pair in mine:
            shared[index.get(pair, [])] += 1
        like = 2 * shared / (size + len(mine))
        k = int(np.argmax(like))
        chance.append(float(like[k]))
        right.append(truth is not None and names[k] == catalogue.shapes[truth])
    return np.array(chance), np.array(right)


def tell(chance: np.ndarray, right: np.ndarray, known: np.ndarray, cut: float) -> dict:
    take = chance >= cut
    return {"accepted": int(take.sum()), "accepted_right": int((take & right).sum()),
            "precision": round(float(right[take].mean()), 4) if take.any() else None,
            "no_touch": round(float((take & right).sum() / max(known.sum(), 1)), 4), "cut_off": round(cut, 4)}


def folds(rows, count: int = 4) -> list[np.ndarray]:
    ids = np.array([zlib.crc32(("fold" + l.source.split("__")[0].lower()).encode()) % count for l, _ in rows])
    return [ids == k for k in range(count)]


def run(lines: list[Line], catalogue: Catalogue) -> tuple[dict, dict]:
    rows = labelled(lines, catalogue)
    dev, test = ([r for r in rows if side(r[0].source) == s] for s in ("fit", "test"))
    used = {(squash(l.value), squash(l.description)) for l, _ in dev}
    test = [r for r in test if (squash(r[0].value), squash(r[0].description)) not in used]  # no line text is on both sides
    blank = {"parts": dict.fromkeys(FEATURES, 0.0), "none": dict.fromkeys(NONE, 0.0)}
    matcher = Matcher(catalogue, blank)
    use = lambda w: (setattr(matcher, "w", np.array(list(w["parts"].values()))), setattr(matcher, "none", np.array(list(w["none"].values()))))
    clues, test_clues = ([matcher.evidence(l) for l, _ in part] for part in (dev, test))
    pick = lambda items, keep: [x for x, k in zip(items, keep) if k]
    # The cut-off comes from projects that the weights have not seen.
    chance, right = np.zeros(len(dev)), np.zeros(len(dev), bool)
    for held in folds(dev):
        use(fit(matcher, pick(dev, ~held), pick(clues, ~held)))
        chance[held], right[held], _ = predict(matcher, pick(dev, held), pick(clues, held))
    cuts = {aim: threshold_for(chance, right, aim) for aim in AIMS}
    cut = cuts[PRECISION]
    weights = fit(matcher, dev, clues)
    use(weights)
    known = np.array([t is not None for _, t in test])
    chance, right, top5 = predict(matcher, test, test_clues)
    result = {"projects": {s: len({l.source for l, _ in r}) for s, r in (("fit", dev), ("test", test))},
              "lines": {"fit": len(dev), "test": len(test), "test_in_catalogue": int(known.sum())},
              "methods": {"partmatch": tell(chance, right, known, cut) | {"first_right": round(float(right[known].mean()), 4), "in_top_5": round(float(top5[known].mean()), 4)}}}
    for name, method in (("exact lookup", exact_lookup), ("nearest spelling", nearest_spelling)):
        c, r = method(catalogue, dev)
        level = 1.0 if name == "exact lookup" else threshold_for(c, r)
        c, r = method(catalogue, test)
        result["methods"][name] = tell(c, r, known, level) | {"first_right": round(float(r[known].mean()), 4)}
    result["aims"] = [{"aim": aim} | tell(chance, right, known, c) for aim, c in cuts.items()]
    shown = np.array([squash(l.mpn) in squash(l.text) for l, _ in test])
    result["by_text"] = {name: tell(chance[k], right[k], known[k], cut) | {"known": int(known[k].sum()), "first_right": round(float(right[k & known].mean()), 4)}
                         for name, k in (("full number in the text", shown), ("full number missing", ~shown))}
    steps = [0.3, 0.4, 0.5, 0.6, 0.7, 0.8, 0.85, 0.9, 0.93, 0.95, 0.96, 0.97, 0.975, 0.98, 0.985, 0.99, 0.995]
    steps = sorted([*steps, round(cut, 4)])
    result["curve"] = [{"cut_off": c, "accepted": int((chance >= c).sum()), "right": int((right & (chance >= c)).sum())} for c in steps]
    result["calibration"] = [{"from": a, "lines": int(k.sum()), "said": round(float(chance[k].mean()), 3), "right": round(float(right[k].mean()), 3)}
                             for a, b in zip((0, .2, .4, .6, .8, .9, .97), (.2, .4, .6, .8, .9, .97, 1.01)) if (k := (chance >= a) & (chance < b)).any()]
    return result, weights | {"cut_off": round(cut, 4)}


def example(lines: list[Line], catalogue: Catalogue, licences: dict[str, str]) -> dict:
    """The test project with an MIT licence that names most catalogue parts by something else than the exact number."""
    projects: dict[str, list] = {}
    for line, truth in labelled(lines, catalogue):
        repo = line.source.replace("__", "/", 1)
        if side(line.source) == "test" and licences.get(repo) == "MIT" and truth is not None:
            projects.setdefault(repo, []).append(line)
    repo = max(projects, key=lambda r: (sum(squash(l.value) != squash(l.mpn) for l in projects[r]), r))
    return {"project": repo, "licence": "MIT", "lines": [{"value": l.value, "description": l.description, "footprint": l.footprint, "mpn": l.mpn} for l in projects[repo][:14]]}


def save(path: Path, value) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, indent=1, ensure_ascii=False) + "\n")
