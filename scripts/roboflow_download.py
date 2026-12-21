"""Download a Roboflow Universe dataset locally (outside the repo) and prepare it as a private Kaggle Dataset.

The API key is read from the repo's .env file (ROBOFLOW_API_KEY=...), which is git-ignored. It is never printed.

    py scripts/roboflow_download.py roboflow-universe-projects construction-site-safety \
        --license "CC BY 4.0" --slug safesiteai-ppe-raw
    bash scripts/kaggle.sh publish ../kaggle-data/safesiteai-ppe-raw

Only commercially usable licenses are accepted (see docs/datasets.md).
"""

import argparse
import json
import os
import sys
from pathlib import Path

ALLOWED_LICENSES = {"CC BY 4.0", "CC BY 2.0", "CC0 1.0", "CC0", "MIT", "Public Domain", "Apache 2.0", "BSD"}
REPO = Path(__file__).resolve().parents[1]


def read_key() -> str:
    key = os.environ.get("ROBOFLOW_API_KEY", "")
    env = REPO / ".env"
    if not key and env.exists():
        for line in env.read_text(encoding="utf-8-sig").splitlines():
            name, _, value = line.partition("=")
            if name.strip() == "ROBOFLOW_API_KEY":
                key = value.strip().strip('"').strip("'")
    if not key:
        sys.exit("ROBOFLOW_API_KEY not found: create .env at the repo root with ROBOFLOW_API_KEY=<your key>")
    return key


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("workspace")
    ap.add_argument("project")
    ap.add_argument("--version", type=int, default=None, help="default: latest")
    ap.add_argument("--format", default="coco")
    ap.add_argument("--license", required=True, help='license read on the project page, e.g. "CC BY 4.0"')
    ap.add_argument("--slug", required=True, help="Kaggle Dataset slug, e.g. safesiteai-ppe-raw")
    ap.add_argument("--out", default=None, help="default: ../kaggle-data/<slug> (outside the repo)")
    a = ap.parse_args()

    if a.license not in ALLOWED_LICENSES:
        sys.exit(f"license {a.license!r} is not commercially usable (allowed: {sorted(ALLOWED_LICENSES)})")
    out = Path(a.out) if a.out else REPO.parent / "kaggle-data" / a.slug
    if REPO in out.resolve().parents or out.resolve() == REPO:
        sys.exit("--out must be outside the git repo (data is never committed)")

    from roboflow import Roboflow

    project = Roboflow(api_key=read_key()).workspace(a.workspace).project(a.project)
    version = a.version or max(int(str(v.version).split("/")[-1]) for v in project.versions())
    print(f"Downloading {a.workspace}/{a.project} v{version} ({a.format}) -> {out}")
    project.version(version).download(a.format, location=str(out), overwrite=True)

    n_img = sum(1 for p in out.rglob("*") if p.suffix.lower() in {".jpg", ".jpeg", ".png"})
    url = f"https://universe.roboflow.com/{a.workspace}/{a.project}"
    (out / "dataset-metadata.json").write_text(json.dumps({
        "title": a.slug,
        "id": f"<kaggle-username>/{a.slug}",
        "subtitle": f"Raw export of {a.workspace}/{a.project} v{version}",
        "description": (
            f"Unmodified {a.format.upper()} export of Roboflow Universe {a.workspace}/{a.project}, version {version}.\n\n"
            f"Source: {url}\nLicense of the source: {a.license} (attribution required for CC BY).\n"
            "Private SafeSiteAI team copy. Do not share."
        ),
        "licenses": [{"name": "other"}],
    }, indent=2), encoding="utf-8")
    (out / "SOURCE.json").write_text(json.dumps({
        "workspace": a.workspace, "project": a.project, "version": version, "format": a.format,
        "license": a.license, "url": url, "images": n_img,
    }, indent=2), encoding="utf-8")
    print(f"OK: {n_img} images. Publish with: bash scripts/kaggle.sh publish {out.as_posix()}")


if __name__ == "__main__":
    main()
