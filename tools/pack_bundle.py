#!/usr/bin/env python3
"""Pack a bundle folder into a .e27b file and update catalog.json.

Usage:
    python tools/pack_bundle.py bundles/<bundle-id>

Writes dist/<bundle-id>-<version>.e27b, then sets size_bytes, sha256 and
download_url for that bundle in catalog.json. Standard library only.
"""
import hashlib
import json
import sys
import zipfile
from datetime import date
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
OWNER_REPO = "preethamshenoy-ai/encyclopaedia-2027-bundles"
BANDS = {"4-6", "7-9", "10-12", "13+"}


def fail(msg):
    sys.exit(f"error: {msg}")


def check(bundle_dir, manifest):
    for key in ("format_version", "id", "title", "version", "min_app_version", "age_bands", "languages", "articles"):
        if key not in manifest:
            fail(f"manifest.json is missing '{key}'")
    if manifest["id"] != bundle_dir.name:
        fail(f"manifest id '{manifest['id']}' does not match folder '{bundle_dir.name}'")
    if not set(manifest["age_bands"]) <= BANDS:
        fail(f"unknown age band in {manifest['age_bands']}")
    for entry in manifest["articles"]:
        path = bundle_dir / entry["path"]
        if not path.is_file():
            fail(f"article file not found: {entry['path']}")
        article = json.loads(path.read_text(encoding="utf-8"))
        if article.get("id") != entry["id"]:
            fail(f"{entry['path']}: id does not match the manifest")
        levels = article.get("levels") or {}
        if not levels or not set(levels) <= BANDS:
            fail(f"{entry['path']}: needs at least one valid age band under 'levels'")


def pack(bundle_dir, out_path):
    files = sorted(p for p in bundle_dir.rglob("*") if p.is_file())
    with zipfile.ZipFile(out_path, "w", zipfile.ZIP_DEFLATED) as zf:
        for p in files:
            arc = p.relative_to(bundle_dir).as_posix()
            if arc != arc.lower():
                fail(f"paths inside a bundle must be lower case: {arc}")
            zf.write(p, arc)


def main():
    if len(sys.argv) != 2:
        fail(__doc__.strip().splitlines()[2].strip())
    bundle_dir = (REPO / sys.argv[1]).resolve() if not Path(sys.argv[1]).is_absolute() else Path(sys.argv[1])
    manifest = json.loads((bundle_dir / "manifest.json").read_text(encoding="utf-8"))
    check(bundle_dir, manifest)

    bid, ver = manifest["id"], manifest["version"]
    dist = REPO / "dist"
    dist.mkdir(exist_ok=True)
    out = dist / f"{bid}-{ver}.e27b"
    pack(bundle_dir, out)

    data = out.read_bytes()
    sha = hashlib.sha256(data).hexdigest()
    size = len(data)

    catalog_path = REPO / "catalog.json"
    catalog = json.loads(catalog_path.read_text(encoding="utf-8"))
    entry = next((b for b in catalog["bundles"] if b["id"] == bid), None)
    if entry is None:
        entry = {"id": bid}
        catalog["bundles"].append(entry)
    entry.update({
        "title": manifest["title"],
        "description": manifest.get("description", ""),
        "version": ver,
        "min_app_version": manifest["min_app_version"],
        "age_bands": manifest["age_bands"],
        "languages": manifest["languages"],
        "size_bytes": size,
        "sha256": sha,
        "download_url": f"https://github.com/{OWNER_REPO}/releases/download/{bid}-v{ver}/{out.name}",
    })
    catalog["updated"] = date.today().isoformat()
    catalog_path.write_text(json.dumps(catalog, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

    print(f"built   {out.relative_to(REPO)}")
    print(f"size    {size} bytes")
    print(f"sha256  {sha}")
    print(f"release tag {bid}-v{ver}")


if __name__ == "__main__":
    main()
