# Encyclopaedia 2027 Content Bundles

Downloadable content bundles for **Encyclopaedia 2027**, the offline Windows encyclopaedia for ages 4 and up.

This repository holds the **add on** bundles only. The starter bundle that ships inside the app lives in the app repository, `encyclopaedia-2027`, under `content/core-starter`. Every bundle listed in `catalog.json` here can be downloaded from inside the app and then used fully offline.

> This repository is **public** so the app can download `catalog.json` and bundle releases without signing in. Never commit secrets, private notes or unlicensed media here.

## How the app finds and installs bundles

1. The app fetches `catalog.json` from the `main` branch.
2. It compares each entry's `id` and `version` with what is installed locally.
3. For a new or updated bundle it downloads the `.e27b` file from the GitHub Release named in `download_url`.
4. It checks the file's `sha256` and `size_bytes` against the catalog, then unpacks it into the local library.
5. If `min_app_version` is higher than the running app, the bundle is shown as "needs an app update" instead of being installed.

Bundle files are **never committed** to git. They are attached to GitHub Releases, one release per bundle version, tagged `<bundle-id>-v<version>` (for example `animals-of-the-world-v1.0.0`).

## Repository layout

```
catalog.json                      The list of bundles the app reads
schema/
  catalog.schema.json             JSON Schema for catalog.json
  bundle-manifest.schema.json     JSON Schema for each bundle's manifest.json
  article.schema.json             JSON Schema for a single article
bundles/
  <bundle-id>/
    manifest.json                 Bundle metadata (also packed inside the .e27b)
    articles/*.json               One file per article
    media/                        Images, audio, video used by the articles
tools/
  pack_bundle.py                  Builds a .e27b, prints sha256 and size, updates catalog.json
dist/                             Build output (git ignored)
```

## The `.e27b` bundle file

A `.e27b` file is a standard ZIP archive with this layout:

```
manifest.json
articles/<article-id>.json
media/<any sub folders>/<files>
```

Paths are always forward slash and lower case. Media is referenced from articles by its path inside the bundle, for example `media/lion/lion-cub.webp`.

Recommended media formats: WebP for images, Opus (`.ogg`) for narration, MP4 (H.264) for video.

## Age bands

Every article declares one or more reading levels so the app can filter content for younger readers.

| Band   | Ages  | Style                                         |
|--------|-------|-----------------------------------------------|
| `4-6`  | 4 to 6  | Very short sentences, big pictures, read aloud audio |
| `7-9`  | 7 to 9  | Short paragraphs, simple facts               |
| `10-12`| 10 to 12| Fuller explanations, diagrams                 |
| `13+`  | 13 and up | Full encyclopaedia depth                   |

## Activities

A `paragraph` block can carry an optional `interaction`, an offline activity shown under the paragraph. Three types exist:

| Type | What the reader does | Fields |
|------|----------------------|--------|
| `explore` | Picks options to reveal explanations | `title`, `choices` (2 to 6, each with `label` and `feedback`) |
| `question` | Answers a knowledge check, can retry or reveal the answer | `title`, `choices`, `correct_choice` (zero based index) |
| `day_night` | Turns Earth to move a spot from day to night | `title` only |

```json
{
  "type": "paragraph",
  "text": "What lights up your spot in the daytime?",
  "interaction": {
    "type": "question",
    "title": "Find the light",
    "choices": [
      { "label": "The Moon", "feedback": "The Moon shines by reflecting light from the Sun." },
      { "label": "The Sun", "feedback": "Our Sun is the star that lights up our day." }
    ],
    "correct_choice": 1
  }
}
```

Rules:

* Always keep useful plain `text` in the paragraph. Read to me uses it, and an app version that does not know an activity type shows only the paragraph.
* Choice labels must be distinct (ignoring case and surrounding spaces) and every choice needs feedback.
* `tools/pack_bundle.py` checks activities with the same rules as the app. A malformed activity of a known type makes the app refuse the whole bundle, so always pack with the tool.

## Publishing a new bundle version

```
python tools/pack_bundle.py bundles/animals-of-the-world
```

This writes `dist/animals-of-the-world-1.0.0.e27b`, prints its size and SHA256, and updates the matching entry in `catalog.json`. Then:

1. Create a GitHub Release tagged `animals-of-the-world-v1.0.0` and attach the `.e27b` file.
2. Commit the updated `catalog.json` and `manifest.json` to `main`.

## Versioning

Bundles use semantic versioning. Bump the patch for fixes and typos, the minor for new articles, and the major when the bundle needs a newer article format (and raise `min_app_version` with it).
