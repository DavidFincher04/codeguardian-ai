"""W6 preprocessing: dedupe, grouped split, CAG graph build and leakage checks.

Pipeline
--------
1. Read ``ml/data/raw/function.json`` (Devign/CodeXGLUE; untracked).
2. Deduplicate exact/normalized function text (comments stripped, whitespace
   collapsed). Normalized-hash groups with conflicting labels are dropped and
   counted.
3. Assign ``(project, commit_id)`` groups to train/validation/test (~70/15/15)
   with a fixed seed and greedy balance of overall and per-project
   total/positive counts. Groups never cross splits.
4. Build graphs with the production ``app.analysis.cag.analyze_cpp_files`` in
   the default ``full`` mode. One graph per raw entry (first ``ok`` result).
5. Select eligible graphs deterministically (sorted by normalized hash) up to
   a total cap of 6,000 (4,200 / 900 / 900), keeping all skip counts.
6. Verify zero overlap of raw hashes, normalized hashes and groups across
   splits, then write processed JSONL (untracked) and split manifests
   (committed, ids/hashes only).

Usage (from the repo root):

    python ml/training/preprocess.py
"""

from __future__ import annotations

import argparse
import hashlib
import json
import random
import sys
import time
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any

from common import (
    MANIFESTS_DIR,
    PROCESSED_DIR,
    RAW_DIR,
    REPO_ROOT,
    SPLITS_DIR,
    ensure_backend_on_path,
    read_json,
    write_json,
)

ensure_backend_on_path()

from app.analysis.cag import CagFile, analyze_cpp_files  # noqa: E402
from app.analysis.cag.constants import CAG_BUILDER_VERSION, CAG_DEFAULT_MODE  # noqa: E402

RAW_PATH = RAW_DIR / "function.json"
MANIFEST_PATH = MANIFESTS_DIR / "preprocessing.json"
SPLIT_MANIFEST_DIR = MANIFESTS_DIR / "splits"
SEED = 42
SPLIT_RATIOS = {"train": 0.70, "validation": 0.15, "test": 0.15}
SPLIT_CAPS = {"train": 4200, "validation": 900, "test": 900}
TOTAL_CAP = 6000
BATCH_SIZE = 500


def sha256_text(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def strip_c_comments(text: str) -> str:
    """Remove C/C++ comments while preserving string/char literals."""
    out: list[str] = []
    i = 0
    n = len(text)
    state: str | None = None
    while i < n:
        ch = text[i]
        nxt = text[i + 1] if i + 1 < n else ""
        if state is None:
            if ch == "/" and nxt == "/":
                state = "line"
                i += 2
                continue
            if ch == "/" and nxt == "*":
                state = "block"
                i += 2
                continue
            out.append(ch)
            if ch == '"':
                state = "str"
            elif ch == "'":
                state = "char"
            i += 1
        elif state == "line":
            if ch == "\n":
                out.append("\n")
                state = None
            i += 1
        elif state == "block":
            if ch == "*" and nxt == "/":
                state = None
                i += 2
                continue
            if ch == "\n":
                out.append("\n")
            i += 1
        else:  # str or char literal
            out.append(ch)
            if ch == "\\" and i + 1 < n:
                out.append(text[i + 1])
                i += 2
                continue
            if (state == "str" and ch == '"') or (state == "char" and ch == "'"):
                state = None
            i += 1
    return "".join(out)


def normalize_function(text: str) -> str:
    stripped = strip_c_comments(text or "")
    return " ".join(stripped.split())


def load_raw(path: Path) -> list[dict[str, Any]]:
    data = read_json(path)
    if not isinstance(data, list):
        raise ValueError(f"unexpected raw dataset shape in {path}")
    return data


def dedupe_entries(
    raw: list[dict[str, Any]],
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    """Deduplicate exact/normalized functions; drop conflicting-label groups."""
    exact_seen: set[str] = set()
    groups: dict[str, list[int]] = defaultdict(list)
    entries: list[dict[str, Any]] = []

    for index, item in enumerate(raw):
        func = str(item.get("func") or "")
        raw_hash = sha256_text(func)
        normalized = normalize_function(func)
        norm_hash = sha256_text(normalized)
        if raw_hash in exact_seen:
            continue
        exact_seen.add(raw_hash)
        entries.append(
            {
                "raw_index": index,
                "project": str(item.get("project") or "unknown"),
                "commit_id": str(item.get("commit_id") or ""),
                "target": int(bool(item.get("target", 0))),
                "raw_hash": raw_hash,
                "norm_hash": norm_hash,
                "normalized": normalized,
            }
        )
        groups[norm_hash].append(len(entries) - 1)

    keep: list[dict[str, Any]] = []
    conflicting_records = 0
    conflicting_groups = 0
    normalized_duplicates = 0
    for norm_hash, indices in groups.items():
        labels = {entries[i]["target"] for i in indices}
        if len(labels) > 1:
            conflicting_groups += 1
            conflicting_records += len(indices)
            continue
        if len(indices) > 1:
            normalized_duplicates += len(indices) - 1
        keep.append(entries[indices[0]])

    stats = {
        "raw_records": len(raw),
        "exact_duplicates_dropped": len(raw) - len(entries),
        "normalized_duplicates_dropped": normalized_duplicates,
        "conflicting_label_groups_dropped": conflicting_groups,
        "conflicting_label_records_dropped": conflicting_records,
        "deduped_records": len(keep),
    }
    return keep, stats


def group_key(entry: dict[str, Any]) -> str:
    project = entry["project"]
    commit = entry["commit_id"]
    if not commit:
        return f"{project}::unknown::{entry['norm_hash']}"
    return f"{project}::{commit}"


def assign_splits(
    entries: list[dict[str, Any]], *, seed: int = SEED
) -> tuple[dict[int, str], dict[str, Any]]:
    """Assign whole (project, commit_id) groups to ~70/15/15 splits."""
    grouped: dict[str, list[int]] = defaultdict(list)
    for idx, entry in enumerate(entries):
        grouped[group_key(entry)].append(idx)

    keys = sorted(grouped)
    rng = random.Random(seed)
    rng.shuffle(keys)
    rank = {key: index for index, key in enumerate(keys)}
    # Largest groups first so commit-sized groups are spread before small ones
    # fill the remaining budget; the shuffled rank breaks ties deterministically.
    keys.sort(key=lambda key: (-len(grouped[key]), rank[key]))

    projects = sorted({entry["project"] for entry in entries})
    # Dimensions are (overall total, overall positive, project total, project
    # positive) so splits stay balanced both globally and per project.
    project_totals = {project: 0 for project in projects}
    project_positives = {project: 0 for project in projects}
    for entry in entries:
        project_totals[entry["project"]] += 1
        project_positives[entry["project"]] += entry["target"]
    total = len(entries)
    total_pos = sum(entry["target"] for entry in entries)
    targets = {
        name: {
            "total": ratio * total,
            "pos": ratio * total_pos,
            "project_total": {
                project: ratio * project_totals[project] for project in projects
            },
            "project_pos": {
                project: ratio * project_positives[project] for project in projects
            },
        }
        for name, ratio in SPLIT_RATIOS.items()
    }
    counts = {
        name: {
            "total": 0,
            "pos": 0,
            "project_total": {project: 0 for project in projects},
            "project_pos": {project: 0 for project in projects},
        }
        for name in SPLIT_RATIOS
    }
    assignment: dict[int, str] = {}
    group_split: dict[str, str] = {}

    for key in keys:
        indices = grouped[key]
        size = len(indices)
        pos = sum(entries[idx]["target"] for idx in indices)
        group_project_totals = {project: 0 for project in projects}
        group_project_pos = {project: 0 for project in projects}
        for idx in indices:
            project = entries[idx]["project"]
            group_project_totals[project] += 1
            group_project_pos[project] += entries[idx]["target"]
        best_name = None
        best_score = None
        for name in SPLIT_RATIOS:
            target = targets[name]
            current = counts[name]
            # Change in sum of squared deficits (overall and per project):
            # choose the split with the largest deficit-weighted overlap.
            score = (
                (target["total"] - current["total"]) * size
                + (target["pos"] - current["pos"]) * pos
            )
            for project in projects:
                score += (
                    target["project_total"][project]
                    - current["project_total"][project]
                ) * group_project_totals[project]
                score += (
                    target["project_pos"][project]
                    - current["project_pos"][project]
                ) * group_project_pos[project]
            if best_score is None or score > best_score:
                best_score = score
                best_name = name
        assert best_name is not None
        group_split[key] = best_name
        counts[best_name]["total"] += size
        counts[best_name]["pos"] += pos
        for project in projects:
            counts[best_name]["project_total"][project] += group_project_totals[project]
            counts[best_name]["project_pos"][project] += group_project_pos[project]
        for idx in indices:
            assignment[idx] = best_name

    stats = {
        "seed": seed,
        "strategy": (
            "grouped by (project, commit_id); largest groups first; greedy "
            "minimisation of squared deficits in overall and per-project "
            "total/positive counts"
        ),
        "group_count": len(keys),
        "target_ratios": SPLIT_RATIOS,
        "group_record_counts": {
            name: counts[name]["total"] for name in SPLIT_RATIOS
        },
        "group_positive_rates": {
            name: round(counts[name]["pos"] / counts[name]["total"], 6)
            if counts[name]["total"]
            else 0.0
            for name in SPLIT_RATIOS
        },
        "group_project_counts": {
            name: dict(counts[name]["project_total"]) for name in SPLIT_RATIOS
        },
        "split_group_counts": {
            name: sum(1 for k in keys if group_split[k] == name)
            for name in SPLIT_RATIOS
        },
    }
    return assignment, stats


def build_cag_batch(
    batch: list[dict[str, Any]],
) -> dict[str, list[Any]]:
    files = [
        CagFile(
            file_id=str(entry["raw_index"]),
            filename=f"{entry['raw_index']:06d}.c",
            language="c",
            content=entry["source"],
        )
        for entry in batch
    ]
    results = analyze_cpp_files(files)
    by_file: dict[str, list[Any]] = defaultdict(list)
    for result in results:
        by_file[result.file_id].append(result)
    return by_file


def skip_reason(result: Any) -> str:
    if result is None:
        return "NO_RESULT"
    if result.status == "failed":
        codes = [w.code for w in result.warnings]
        return codes[0] if codes else "CONSTRUCTION_FAILED"
    for warning in result.warnings:
        if warning.code in {
            "PARSE_FAILED",
            "NO_FUNCTION_BODY",
            "UNSUPPORTED_CONSTRUCT",
            "NODE_LIMIT",
            "EDGE_LIMIT",
            "CONSTRUCTION_FAILED",
        }:
            return warning.code
    return "SKIPPED_UNKNOWN"


def preprocess(raw_path: Path, *, seed: int = SEED) -> dict[str, Any]:
    started = time.time()
    raw = load_raw(raw_path)
    deduped, dedupe_stats = dedupe_entries(raw)
    print(
        f"[preprocess] raw={dedupe_stats['raw_records']} "
        f"deduped={dedupe_stats['deduped_records']} "
        f"exact_dup={dedupe_stats['exact_duplicates_dropped']} "
        f"norm_dup={dedupe_stats['normalized_duplicates_dropped']} "
        f"conflict_groups={dedupe_stats['conflicting_label_groups_dropped']}"
    )

    # Keep source text in memory only for the deduped entries.
    for entry in deduped:
        entry["source"] = str(raw[entry["raw_index"]].get("func") or "")
    # Free the raw list; source text is referenced by deduped entries.
    raw = []

    assignment, split_stats = assign_splits(deduped, seed=seed)
    print(f"[preprocess] split group counts: {split_stats['split_group_counts']}")

    # Process entries ordered by normalized hash so deterministic selection is
    # independent of raw file order, and split assignment is inherited.
    order = sorted(range(len(deduped)), key=lambda i: (deduped[i]["norm_hash"], i))

    selected: dict[str, list[dict[str, Any]]] = {
        "train": [],
        "validation": [],
        "test": [],
    }
    skip_counts: Counter[str] = Counter()
    skip_counts_by_split: dict[str, Counter[str]] = {
        name: Counter() for name in SPLIT_RATIOS
    }
    eligible_available: Counter[str] = Counter()
    graph_nodes: Counter[str] = Counter()
    graph_edges: Counter[str] = Counter()
    multi_ok_entries = 0
    processed = 0

    for start in range(0, len(order), BATCH_SIZE):
        batch_indices = order[start : start + BATCH_SIZE]
        batch = [deduped[i] for i in batch_indices]
        by_file = build_cag_batch(batch)
        for local, entry in enumerate(batch):
            split = assignment[batch_indices[local]]
            results = by_file.get(str(entry["raw_index"]), [])
            ok_results = [r for r in results if r.status == "ok" and r.graph]
            if len(ok_results) > 1:
                multi_ok_entries += 1
            if not ok_results:
                reason = skip_reason(results[0] if results else None)
                skip_counts[reason] += 1
                skip_counts_by_split[split][reason] += 1
                continue
            eligible_available[split] += 1
            if len(selected[split]) >= SPLIT_CAPS[split]:
                skip_counts["CAP"] += 1
                skip_counts_by_split[split]["CAP"] += 1
                continue
            chosen = ok_results[0]
            graph = chosen.graph
            node_count = len(graph.get("nodes", []))
            edge_count = len(graph.get("edges", []))
            graph_nodes[split] += node_count
            graph_edges[split] += edge_count
            selected[split].append(
                {
                    "id": (
                        f"{entry['raw_index']}:"
                        f"{chosen.start_line}:{chosen.function_name}"
                    ),
                    "raw_index": entry["raw_index"],
                    "group": group_key(entry),
                    "project": entry["project"],
                    "commit_id": entry["commit_id"],
                    "target": entry["target"],
                    "function_name": chosen.function_name,
                    "start_line": chosen.start_line,
                    "end_line": chosen.end_line,
                    "raw_sha256": entry["raw_hash"],
                    "normalized_sha256": entry["norm_hash"],
                    "graph": graph,
                }
            )
        processed += len(batch)
        if processed % 2000 < BATCH_SIZE:
            print(f"[preprocess] graphs built for {processed}/{len(order)} entries")

    # Leakage checks across splits.
    split_hashes: dict[str, set[str]] = {}
    split_raw_hashes: dict[str, set[str]] = {}
    split_groups: dict[str, set[str]] = {}
    for name, rows in selected.items():
        split_hashes[name] = {row["normalized_sha256"] for row in rows}
        split_raw_hashes[name] = {row["raw_sha256"] for row in rows}
        split_groups[name] = {row["group"] for row in rows}

    def overlap_count(left: set[str], right: set[str]) -> int:
        return len(left & right)

    pairs = [("train", "validation"), ("train", "test"), ("validation", "test")]
    leakage = {
        "normalized_hash_overlap": {
            f"{a}_vs_{b}": overlap_count(split_hashes[a], split_hashes[b])
            for a, b in pairs
        },
        "raw_hash_overlap": {
            f"{a}_vs_{b}": overlap_count(split_raw_hashes[a], split_raw_hashes[b])
            for a, b in pairs
        },
        "group_overlap": {
            f"{a}_vs_{b}": overlap_count(split_groups[a], split_groups[b])
            for a, b in pairs
        },
        "within_split_duplicate_hashes": {
            name: len(rows) - len(split_hashes[name])
            for name, rows in selected.items()
        },
    }
    all_zero = all(
        value == 0
        for section in leakage.values()
        for value in section.values()
    )
    leakage["passed"] = all_zero
    if not all_zero:
        raise RuntimeError(f"leakage check failed: {leakage}")

    # Write processed split JSONL (git-ignored).
    SPLITS_DIR.mkdir(parents=True, exist_ok=True)
    dataset_paths: dict[str, str] = {}
    split_summaries: dict[str, Any] = {}
    split_manifest_payload: dict[str, Any] = {
        "schema_version": 1,
        "seed": seed,
        "splits": {},
    }
    for name in ("train", "validation", "test"):
        rows = selected[name]
        path = SPLITS_DIR / f"{name}.jsonl"
        with path.open("w", encoding="utf-8", newline="\n") as handle:
            for row in rows:
                handle.write(
                    json.dumps(row, ensure_ascii=False, separators=(",", ":"))
                )
                handle.write("\n")
        dataset_paths[name] = path.relative_to(REPO_ROOT).as_posix()
        positives = sum(row["target"] for row in rows)
        negatives = len(rows) - positives
        split_summaries[name] = {
            "records": len(rows),
            "positives": positives,
            "negatives": negatives,
            "positive_rate": round(positives / len(rows), 6) if rows else 0.0,
            "groups": len(split_groups[name]),
            "projects": dict(
                sorted(Counter(row["project"] for row in rows).items())
            ),
            "avg_nodes": (
                round(graph_nodes[name] / len(rows), 3) if rows else 0.0
            ),
            "avg_edges": (
                round(graph_edges[name] / len(rows), 3) if rows else 0.0
            ),
        }
        split_manifest_payload["splits"][name] = {
            "count": len(rows),
            "positives": positives,
            "negatives": negatives,
            "items": [
                {
                    "id": row["id"],
                    "normalized_sha256": row["normalized_sha256"],
                    "raw_sha256": row["raw_sha256"],
                    "group": row["group"],
                    "target": row["target"],
                }
                for row in rows
            ],
        }
        split_manifest_path = SPLIT_MANIFEST_DIR / f"{name}.json"
        write_json(split_manifest_path, split_manifest_payload["splits"][name])

    eligible = sum(len(rows) for rows in selected.values())
    eligible_available_total = sum(eligible_available.values())
    total_skips = sum(skip_counts.values())
    manifest: dict[str, Any] = {
        "schema_version": 1,
        "seed": seed,
        "raw_file": "ml/data/raw/function.json",
        "graph_builder": {
            "module": "app.analysis.cag.analyze_cpp_files",
            "mode": CAG_DEFAULT_MODE,
            "builder_version": CAG_BUILDER_VERSION,
            "language": "c",
        },
        "normalization": (
            "C/C++ comments stripped (string/char literals preserved), all "
            "whitespace collapsed to single spaces"
        ),
        "caps": {
            "total": TOTAL_CAP,
            "train": SPLIT_CAPS["train"],
            "validation": SPLIT_CAPS["validation"],
            "test": SPLIT_CAPS["test"],
        },
        "counts": {
            "raw": dedupe_stats["raw_records"],
            "deduped": dedupe_stats["deduped_records"],
            "eligible": eligible,
            "skipped": dedupe_stats["deduped_records"] - eligible,
            "train": len(selected["train"]),
            "validation": len(selected["validation"]),
            "test": len(selected["test"]),
        },
        "stages": {
            **dedupe_stats,
            "eligible_available_before_cap": eligible_available_total,
            "eligible_available_by_split": dict(eligible_available),
            "eligible_available_after_cap_by_split": {
                name: len(rows) for name, rows in selected.items()
            },
            "skipped_total": total_skips,
            "skipped_by_reason": dict(sorted(skip_counts.items())),
            "skipped_by_split_and_reason": {
                name: dict(sorted(counter.items()))
                for name, counter in skip_counts_by_split.items()
            },
            "multi_ok_entries_first_graph_used": multi_ok_entries,
        },
        "splits": split_summaries,
        "leakage_checks": leakage,
        "dataset_paths": dataset_paths,
        "split_manifest_paths": {
            name: f"ml/data/manifests/splits/{name}.json"
            for name in ("train", "validation", "test")
        },
        "duration_seconds": round(time.time() - started, 2),
    }
    write_json(MANIFEST_PATH, manifest)
    print(
        f"[preprocess] eligible={eligible} "
        f"(train={len(selected['train'])}, "
        f"validation={len(selected['validation'])}, "
        f"test={len(selected['test'])}) "
        f"skipped={manifest['counts']['skipped']} "
        f"reasons={manifest['stages']['skipped_by_reason']} "
        f"in {manifest['duration_seconds']}s"
    )
    return manifest


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--raw", type=Path, default=RAW_PATH)
    parser.add_argument("--seed", type=int, default=SEED)
    args = parser.parse_args(argv)
    preprocess(args.raw, seed=args.seed)
    return 0


if __name__ == "__main__":
    sys.exit(main())
