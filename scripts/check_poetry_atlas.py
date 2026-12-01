"""Check the atlas data before publishing a new poem."""

import json
import re
from pathlib import Path
from urllib.parse import urlsplit


root = Path(__file__).resolve().parents[1]
poems = json.loads((root / "data/poetry_atlas.json").read_text(encoding="utf-8"))
shapes = json.loads((root / "static/data/poetry-provinces.json").read_text(encoding="utf-8"))
regions = {feature["properties"]["id"] for feature in shapes["features"]}
seen_ids, covered = set(), set()

for i, poem in enumerate(poems, 1):
    def require(condition, message):
        if not condition:
            raise SystemExit(f"Entry {i} ({poem.get('id', '?')}): {message}")

    for key in ("id", "region", "province", "city", "place", "title", "author", "era", "reading", "source"):
        require(isinstance(poem.get(key), str) and poem[key].strip(), f"missing {key}")
    require(re.fullmatch(r"[a-z0-9]+(-[a-z0-9]+)*", poem["id"]), "invalid permalink")
    require(poem["id"] not in seen_ids, "duplicate permalink")
    require(poem["region"] in regions, "unknown map region")
    for key, low, high in (("lat", 0, 66), ("lng", 47, 159)):
        require(type(poem.get(key)) in (float, int) and low <= poem[key] <= high, f"{key} outside map")
    require(type(poem.get("excerpt")) is bool, "excerpt must be true or false")
    lines = poem.get("lines")
    require(isinstance(lines, list) and lines and all(isinstance(line, str) and line.strip() for line in lines), "missing verse")
    url = urlsplit(poem["source"])
    require(url.scheme == "https" and url.hostname, "expected an HTTPS source")
    seen_ids.add(poem["id"])
    covered.add(poem["region"])

if regions != covered:
    raise SystemExit("No poem for: " + ", ".join(sorted(regions - covered)))
print(f"{len(seen_ids)} poems checked across {len(covered)} map regions.")
