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


INTERACTION_TYPES = {"explore", "question", "day_night"}


def check_interactions(article, where):
    """Mirror the app's rules for activities so a bad one is caught before release.

    The app rejects the whole bundle if a known activity type is malformed.
    """
    for band, level in (article.get("levels") or {}).items():
        for block in level.get("body") or []:
            inter = (block or {}).get("interaction")
            if inter is None:
                continue
            at = f"{where} [{band}]"
            if not isinstance(inter, dict):
                fail(f"{at}: interaction must be an object")
            kind = inter.get("type")
            if kind not in INTERACTION_TYPES:
                fail(f"{at}: unknown interaction type {kind!r} (expected one of {sorted(INTERACTION_TYPES)})")
            if block.get("type") != "paragraph" or not str(block.get("text") or "").strip():
                fail(f"{at}: an interaction needs a paragraph with fallback text")
            if not str(inter.get("title") or "").strip():
                fail(f"{at}: an interaction needs a title")
            choices, correct = inter.get("choices"), inter.get("correct_choice")
            if kind == "day_night":
                if choices is not None or correct is not None:
                    fail(f"{at}: a day_night interaction cannot have choices or a correct answer")
                continue
            if not isinstance(choices, list) or not 2 <= len(choices) <= 6:
                fail(f"{at}: an interaction needs two to six choices")
            labels = set()
            for c in choices:
                if not isinstance(c, dict) or not str(c.get("label") or "").strip() or not str(c.get("feedback") or "").strip():
                    fail(f"{at}: each choice needs a label and feedback")
                label = c["label"].strip().lower()
                if label in labels:
                    fail(f"{at}: choice labels must be distinct")
                labels.add(label)
            if kind == "question":
                if type(correct) is not int or not 0 <= correct < len(choices):
                    fail(f"{at}: correct_choice must be the zero-based index of a choice")
            elif correct is not None:
                fail(f"{at}: an explore interaction cannot have a correct answer")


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
        check_interactions(article, entry["path"])


def pack(bundle_dir, out_path):
    files = sorted(p for p in bundle_dir.rglob("*") if p.is_file())
    # Check every name first so a bad name never leaves a half written bundle in dist/.
    for p in files:
        arc = p.relative_to(bundle_dir).as_posix()
        if arc != arc.lower():
            fail(f"paths inside a bundle must be lower case: {arc}")
    with zipfile.ZipFile(out_path, "w", zipfile.ZIP_DEFLATED) as zf:
        for p in files:
            zf.write(p, p.relative_to(bundle_dir).as_posix())


def main():
    if len(sys.argv) != 2:
        fail("usage: " + __doc__.strip().splitlines()[3].strip())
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
