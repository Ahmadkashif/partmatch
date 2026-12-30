"""Download the parts lists named in scripts/boms.json from public GitHub repositories, at fixed commits."""
import argparse
import json
import sys
import time
import urllib.parse
import urllib.request
from pathlib import Path


def main() -> None:
    args = argparse.ArgumentParser(description=__doc__)
    args.add_argument("--list", type=Path, default=Path(__file__).with_name("boms.json"))
    args.add_argument("--out", type=Path, default=Path("data/boms"))
    options = args.parse_args()
    options.out.mkdir(parents=True, exist_ok=True)
    for entry in json.loads(options.list.read_text()):
        for number, path in enumerate(entry["paths"]):
            target = options.out / f"{entry['repo'].replace('/', '__')}__{number}.csv"
            if target.exists():
                continue
            url = f"https://raw.githubusercontent.com/{entry['repo']}/{entry['commit']}/{urllib.parse.quote(path)}"
            try:
                with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "public-data-fetch"}), timeout=30) as reply:
                    target.write_bytes(reply.read(3_000_000))
            except OSError as error:
                print("missed", entry["repo"], path, error, file=sys.stderr)
            time.sleep(0.15)
    print(len(list(options.out.glob("*.csv"))), "files")


if __name__ == "__main__":
    main()
