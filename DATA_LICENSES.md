# Data and licences

## KiCad symbol library 10.0.9

- **Source:** https://gitlab.com/kicad/libraries/kicad-symbols (tag 10.0.9), by the KiCad library contributors.
- **Licence page read on 2026-12-31:** https://gitlab.com/kicad/libraries/kicad-symbols/-/raw/10.0.9/LICENSE.md
- **Terms:** "licensed under the Creative Commons CC-BY-SA 4.0 License", with an exception for designs that use the symbols. For a collection: "Redistributed library collections must be shared under the same license agreement".
- **Fetched:** 2026-12-31, one archive, with `scripts/build_catalogue.py`.
- **In this repo:** yes. `src/partmatch/catalogue.tsv.gz` holds part names, packages, descriptions and keywords taken from the library. Changes made: drawings and pins removed, generic symbols left out, text put in one table. This file, and the part descriptions shown in `demo/`, are shared under **CC BY-SA 4.0** (https://creativecommons.org/licenses/by-sa/4.0/). KiCad's own licence text is in `src/partmatch/CATALOGUE_LICENSE.md`.

## Parts lists from GitHub projects

- **Source:** 527 public repositories, each with a licence that allows reuse. `scripts/boms.json` names every repository, commit, file and licence. Most are MIT, GPL, Apache 2.0, CC BY-SA or CERN-OHL.
- **Fetched:** 2026-12-31, only the listed files, with `scripts/fetch_boms.py`.
- **In this repo:** no, except one excerpt. `examples/project.json` has 14 lines from https://github.com/EwoudVV/ducktop2, also shown on the demo page. That project is under the MIT License, "Copyright (c) 2026 Ewoud Van Vooren", read on 2026-12-31 at https://raw.githubusercontent.com/EwoudVV/ducktop2/HEAD/LICENSE. The licence text is the same as in this repo's `LICENSE`, with that copyright line.
