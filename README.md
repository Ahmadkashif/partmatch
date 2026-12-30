# partmatch

People send electronic parts distributors parts lists with misspelled, shortened or purely descriptive lines, and someone has to work out the exact part. partmatch finds the part, gives it a probability, and says when a person must look.

![The demo page](demo/screenshot.png)

## Quick start

```sh
uv run partmatch demo                       # offline, a few seconds, writes demo/index.html
uv run partmatch line "AMS1117 LDO regulator 3.3V fixed" --package SOT-223
uv run partmatch bom my-list.csv --out matched.csv
```

## How it works

1. **Read.** CSV lists from different design tools, with any common delimiter and column titles.
2. **Find numbers.** Each piece of text that could be a part number is compared with 20,481 catalogue parts. It may be whole, carry an ordering code (`LM358DR`), be cut short, or have one typing slip.
3. **Use the rest.** Shared words, package and voltage choose between parts that start the same way. "AMS1117, 3.3V" is also tried as `AMS1117-3.3`.
4. **Decide.** A small statistical fit with 16 clues turns the evidence into probabilities, with "none of these" as one of the choices. Only a match above 98.75% is accepted without a look.

There is no language model and no API key.

## Measured results

The test uses 695 parts lists from 527 openly licensed hardware projects on GitHub. The lists' own part number column is the answer key and is hidden from the matcher. Of these, 433 projects had usable lines. They were split by owner: 214 to fit, 219 to test. No line text is on both sides.

The test has 6,622 lines. 966 name a part in the catalogue. The others are mostly resistors, connectors and chips the catalogue lacks, and accepting one of those counts as an error.

| Method | Known parts matched with no look | Right when accepted | First guess right |
|---|---|---|---|
| **partmatch** | **24.8%** | **95.2%** (240 of 252) | **73.4%** |
| Exact lookup of the value | 22.8% | 90.2% (220 of 244) | 22.8% |
| Nearest spelling | 0% | none accepted | 61.9% |

At this strict bar partmatch does little more than exact lookup, but with half as many errors. The larger gain comes with a lower bar. Every bar was set on the fitting projects only:

| Aim on fitting projects | Matched with no look | Right when accepted |
|---|---|---|
| 99% | 0.3% | 100% (3 of 3) |
| 98% (the default) | 24.8% | 95.2% |
| 97% | 41.5% | 93.9% |
| 95% | 60.2% | 93.0% |

**The aims were not met on new projects.** A business would want 99% right, and this data cannot show that. When the full number is somewhere in the text, 173 of 174 accepted matches are right. When it is missing, 67 of 78 are.

Part of the shortfall is the answer key. I read the 12 accepted errors. In about 8 of them the list names the same chip under a number that the automatic key could not link, such as `MCP73832T-5ACI/OT` for `MCP73832-5-OT`. I left them counted as errors. I also read 60 random answer key links: 1 was wrong (a board linked to the chip on it), and a few link to the same chip in another package.

To repeat the study (the download takes about 10 minutes, the study under one):

```sh
uv run python scripts/fetch_boms.py
uv run partmatch study
```

## Limits

- The catalogue is KiCad's symbol library, not a distributor's stock list. It leaves out resistors, capacitors and connectors.
- KiCad often draws one symbol for a family. `BSS138W` leads to `BSS138`, so check the package before ordering.
- The test lists come from hobby and open hardware projects. A company's incoming orders will look different.
- High probabilities are a little too sure: lines given 97% or more were right 95.3% of the time.
- It reads CSV only, not spreadsheets, PDFs or emails.
- Always check a part against its datasheet before you order it.

## Data sources

KiCad symbol library 10.0.9 (CC BY-SA 4.0) and openly licensed projects on GitHub. Details are in [DATA_LICENSES.md](DATA_LICENSES.md). The code is under the MIT licence. The catalogue file keeps KiCad's licence.
