"""Reproducible download + verification for the Devign/CodeXGLUE dataset.

Primary source (W6): Devign defect-detection data distributed by the official
Microsoft CodeXGLUE Defect-detection README. The raw file is placed in
``ml/data/raw/function.json`` (git-ignored) and verified by size and SHA-256.
No raw dataset bytes are committed to the repository.

Usage (from the repo root):

    python ml/data/download.py
    python ml/data/download.py --force
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
import time
import urllib.request
from collections import Counter
from datetime import date
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_OUTPUT = REPO_ROOT / "ml" / "data" / "raw" / "function.json"
DEFAULT_MANIFEST = REPO_ROOT / "ml" / "data" / "manifests" / "dataset.json"

DATASET_NAME = "Devign / CodeXGLUE defect-detection dataset"
SOURCE_PAGE = (
    "https://github.com/microsoft/CodeXGLUE/tree/main/Code-Code/Defect-detection"
)
DOWNLOAD_URL = (
    "https://drive.google.com/uc?id=1x6hoF7G-tSYxg8AFybggypLZgMGDNHfF&export=download"
)
MIRROR_URL = "https://huggingface.co/datasets/google/code_x_glue_cc_defect_detection"
EXPECTED_SHA256 = "0a3b2d561dc6280e53795886ede727d0045c016d083905ba3e9ce384a7eab246"
EXPECTED_BYTES = 61_532_917
LICENSE = "MIT (Microsoft CodeXGLUE repository)"
LICENSE_NOTES = (
    "The official CodeXGLUE repository (including the Defect-detection dataset "
    "download instructions) is distributed under the MIT License (Copyright "
    "Microsoft Corporation). The Hugging Face mirror metadata tags the dataset "
    "as 'c-uda' (custom, not further specified), so provenance is documented "
    "and raw data is not redistributed in this repository."
)
CITATION = (
    "Zhou et al., Devign: Effective Vulnerability Identification by Learning "
    "Comprehensive Program Semantics via Graph Neural Networks, NeurIPS 2019 "
    "(arXiv:1909.03496)"
)
CHUNK_SIZE = 1024 * 1024


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(CHUNK_SIZE), b""):
            digest.update(block)
    return digest.hexdigest()


def verify_file(path: Path) -> tuple[str, int]:
    if not path.is_file():
        raise FileNotFoundError(f"dataset file not found: {path}")
    size = path.stat().st_size
    digest = sha256_file(path)
    if size != EXPECTED_BYTES:
        raise ValueError(
            f"dataset size mismatch: expected {EXPECTED_BYTES}, got {size}"
        )
    if digest != EXPECTED_SHA256:
        raise ValueError(
            f"dataset SHA-256 mismatch: expected {EXPECTED_SHA256}, got {digest}"
        )
    return digest, size


def download(output: Path, *, force: bool = False) -> None:
    if output.is_file() and not force:
        try:
            verify_file(output)
            print(f"[download] existing file verified: {output}")
            return
        except ValueError as exc:
            print(f"[download] existing file failed verification ({exc}); re-downloading")
    output.parent.mkdir(parents=True, exist_ok=True)
    tmp = output.with_suffix(output.suffix + ".part")
    request = urllib.request.Request(
        DOWNLOAD_URL,
        headers={"User-Agent": "codeguardian-w6-dataset-download/1.0"},
    )
    print(f"[download] GET {DOWNLOAD_URL}")
    started = time.time()
    with urllib.request.urlopen(request, timeout=180) as response, tmp.open("wb") as out:
        while True:
            block = response.read(CHUNK_SIZE)
            if not block:
                break
            out.write(block)
    os_replace(tmp, output)
    digest, size = verify_file(output)
    print(
        f"[download] saved {size} bytes sha256={digest} in {time.time() - started:.1f}s"
    )


def os_replace(src: Path, dst: Path) -> None:
    dst.parent.mkdir(parents=True, exist_ok=True)
    if dst.exists():
        dst.unlink()
    src.replace(dst)


def summarize_raw(path: Path) -> dict[str, Any]:
    data = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(data, list):
        raise ValueError("unexpected raw dataset format: expected a JSON list")
    projects = Counter(str(item.get("project", "")) for item in data)
    labels = Counter(int(bool(item.get("target", 0))) for item in data)
    groups = {(str(item.get("project", "")), str(item.get("commit_id", ""))) for item in data}
    return {
        "record_count": len(data),
        "positive_count": int(labels.get(1, 0)),
        "negative_count": int(labels.get(0, 0)),
        "projects": dict(sorted(projects.items())),
        "group_count_project_commit": len(groups),
    }


def build_manifest(path: Path) -> dict[str, Any]:
    digest, size = verify_file(path)
    summary = summarize_raw(path)
    manifest: dict[str, Any] = {
        "schema_version": 1,
        "name": DATASET_NAME,
        "description": (
            "C/C++ functions from FFmpeg and QEMU with binary security-defect "
            "labels; official CodeXGLUE Defect-detection data (Devign)."
        ),
        "source_page": SOURCE_PAGE,
        "download_url": DOWNLOAD_URL,
        "mirror_url": MIRROR_URL,
        "citation": CITATION,
        "license": LICENSE,
        "license_notes": LICENSE_NOTES,
        "raw_file": "ml/data/raw/function.json",
        "bytes": size,
        "sha256": digest,
        "access_date": date.today().isoformat(),
        "fields": ["project", "commit_id", "target", "func"],
        "summary": summary,
        "practice": (
            "Raw data stays untracked under ml/data/raw (git-ignored); only "
            "download/preprocess scripts, split manifests and derived metrics "
            "are committed."
        ),
    }
    return manifest


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    parser.add_argument("--manifest", type=Path, default=DEFAULT_MANIFEST)
    parser.add_argument("--force", action="store_true")
    args = parser.parse_args(argv)

    download(args.output, force=args.force)
    manifest = build_manifest(args.output)
    args.manifest.parent.mkdir(parents=True, exist_ok=True)
    args.manifest.write_text(
        json.dumps(manifest, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
        newline="\n",
    )
    print(f"[download] wrote manifest: {args.manifest}")
    print(
        f"[download] records={manifest['summary']['record_count']} "
        f"positives={manifest['summary']['positive_count']} "
        f"groups={manifest['summary']['group_count_project_commit']}"
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
