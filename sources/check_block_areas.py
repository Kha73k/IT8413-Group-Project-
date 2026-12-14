"""Checks sources/data/block_areas.csv (source D5) against the live Bahrain Open Data Portal.

    python sources/check_block_areas.py

Every row with the basis "Official place name" quotes one place and the dataset it comes from, for example
"East Riffa Primary Boys School (data.gov.bh, public-schools)" for block 903. This script downloads those
datasets and checks that the place exists there, in that block. The other rows name their own evidence
(a web page, a distance to an OpenStreetMap place, or the neighbouring blocks) and are read by hand.
"""
import csv
import json
import re
import urllib.request
from functools import lru_cache
from pathlib import Path

AREAS = Path(__file__).resolve().parent / "data" / "block_areas.csv"
EXPORT = "https://www.data.gov.bh/api/explore/v2.1/catalog/datasets/{}/exports/json?limit=-1&select=name,block"


@lru_cache(maxsize=None)
def places(dataset):
    """{(place name, block)} of one dataset. Most ids on the portal start with 'geographical-locations-of-'."""
    for name in (f"geographical-locations-of-{dataset}", dataset):
        try:
            with urllib.request.urlopen(EXPORT.format(name), timeout=120) as r:
                return {(squash(x["name"]), int(float(x["block"]))) for x in json.load(r) if x["name"] and x["block"]}
        except urllib.error.HTTPError as e:
            if e.code != 404:
                raise
    raise SystemExit(f"dataset not found on the portal: {dataset}")


def squash(text):
    return re.sub(r"\W+", "", text).lower()


if __name__ == "__main__":
    with open(AREAS, encoding="utf-8") as f:
        rows = [r for r in csv.DictReader(f) if r["basis"] == "Official place name"]
    wrong = []
    for r in rows:
        place, dataset = re.fullmatch(r"(.*) \(data\.gov\.bh, ([\w-]+)\)", r["evidence"]).groups()
        if (squash(place), int(r["block"])) not in places(dataset):
            wrong.append(f"block {r['block']}: {r['evidence']}")
    print(f"{len(rows) - len(wrong)} of {len(rows)} official place names found in the stated block "
          f"({places.cache_info().currsize} datasets).")
    if wrong:
        raise SystemExit("Not found:\n  " + "\n  ".join(wrong))
