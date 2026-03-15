#!/usr/bin/env python3
"""
build_viz_index.py — Scan viz/normalized/, read *_meta.json sidecars, output index.json.
Usage: python scripts/build_viz_index.py
Output: viz/normalized/index.json
"""
import os
import sys
import json
import hashlib
import re
from pathlib import Path
from datetime import datetime

REPO_ROOT = Path(__file__).resolve().parent.parent
NORMALIZED_DIR = REPO_ROOT / "viz" / "normalized"
OUTPUT_PATH = NORMALIZED_DIR / "index.json"

# Category detection from filename patterns
CATEGORY_PATTERNS = [
    (r"treasury|treas", "treasury"),
    (r"shodan", "shodan"),
    (r"censys", "censys"),
    (r"prometheus|node_network", "prometheus"),
    (r"fema", "fema"),
    (r"azuregov|azure_gov", "azure_gov"),
    (r"example-network|russia", "russia"),
    (r"china|ali.?baba", "china"),
    (r"example", "example"),
    (r"example-target", "example-target"),
    (r"heritage|bgp", "bgp"),
    (r"akamai", "akamai"),
    (r"committee|legislat", "congress"),
    (r"timeline|chronolog", "timeline"),
    (r"graphcommons", "network"),
    (r"bookmark|buzzstream", "media"),
    (r"ukraine|ukr", "ukraine"),
    (r"sql|postgre|rdp|smb", "infrastructure"),
    (r"satods", "satellite"),
]

# Hypothesis detection from filename
HYPOTHESIS_PATTERNS = [
    (r"treasury|treas|ldap", ["H1", "H3"]),
    (r"china|ali.?baba|82198797", ["H4"]),
    (r"russia|example-network|aeza", ["H4"]),
    (r"example", ["H1"]),
    (r"example-target", ["H2"]),
    (r"fema", ["H3"]),
    (r"azuregov|azure_gov|rdp", ["H3"]),
    (r"censys", ["H3", "H4"]),
    (r"prometheus", ["H2"]),
    (r"heritage|bgp", ["H2"]),
]


def detect_category(filename: str) -> str:
    lower = filename.lower()
    for pattern, category in CATEGORY_PATTERNS:
        if re.search(pattern, lower):
            return category
    return "other"


def detect_hypotheses(filename: str) -> list:
    lower = filename.lower()
    hyps = set()
    for pattern, hypothesis_list in HYPOTHESIS_PATTERNS:
        if re.search(pattern, lower):
            hyps.update(hypothesis_list)
    return sorted(hyps) if hyps else []


def build_index():
    if not NORMALIZED_DIR.exists():
        print(f"ERROR: {NORMALIZED_DIR} does not exist")
        sys.exit(1)

    csv_files = sorted(NORMALIZED_DIR.glob("*.csv"))
    print(f"Scanning {len(csv_files)} CSV files in {NORMALIZED_DIR}")

    index = []
    meta_found = 0
    meta_missing = 0

    for csv_path in csv_files:
        filename = csv_path.name
        entry = {
            "file": filename,
            "category": detect_category(filename),
            "hypothesis": detect_hypotheses(filename),
        }

        # Try to find companion meta JSON
        # Patterns: filename_meta.json or filename.csv -> filename_meta.json
        stem = csv_path.stem
        meta_candidates = [
            NORMALIZED_DIR / f"{stem}_meta.json",
            NORMALIZED_DIR / f"{stem.replace('_normalized', '_normalized_meta')}.json",
        ]

        meta_path = None
        for candidate in meta_candidates:
            if candidate.exists():
                meta_path = candidate
                break

        if meta_path:
            meta_found += 1
            try:
                with open(meta_path, "r", encoding="utf-8") as f:
                    meta = json.load(f)

                # Extract from meta
                src = meta.get("source", {})
                norm = meta.get("normalization", {})
                out = meta.get("output", {})

                entry["rows"] = norm.get("rows_output", src.get("total_rows", 0))
                entry["columns"] = norm.get("columns_output", src.get("columns", []))
                entry["format"] = norm.get("format_label", norm.get("detected_format", ""))
                entry["sha256"] = out.get("sha256", src.get("sha256", ""))
                entry["size"] = out.get("size", 0)
                entry["source_file"] = src.get("filename", "")
                entry["dataset_id"] = meta.get("dataset_id", "")
                entry["normalized_at"] = norm.get("timestamp", "")
            except (json.JSONDecodeError, KeyError) as e:
                print(f"  WARNING: Could not parse {meta_path.name}: {e}")
        else:
            meta_missing += 1
            # Fall back to file stats
            try:
                stat = csv_path.stat()
                entry["size"] = stat.st_size
                # Count rows by reading first line for columns
                with open(csv_path, "r", encoding="utf-8", errors="replace") as f:
                    header = f.readline().strip()
                    if header:
                        entry["columns"] = [c.strip().strip('"') for c in header.split(",")]
                    row_count = sum(1 for _ in f)
                    entry["rows"] = row_count
                # Compute hash
                h = hashlib.sha256()
                with open(csv_path, "rb") as f:
                    for chunk in iter(lambda: f.read(65536), b""):
                        h.update(chunk)
                entry["sha256"] = h.hexdigest()
            except Exception as e:
                print(f"  WARNING: Could not read {filename}: {e}")
                entry["rows"] = 0
                entry["columns"] = []

        index.append(entry)

    # Sort by category then filename
    index.sort(key=lambda x: (x["category"], x["file"]))

    # Write output
    output = {
        "generated": datetime.utcnow().isoformat() + "Z",
        "total_datasets": len(index),
        "meta_found": meta_found,
        "meta_missing": meta_missing,
        "categories": sorted(set(e["category"] for e in index)),
        "datasets": index,
    }

    with open(OUTPUT_PATH, "w", encoding="utf-8") as f:
        json.dump(output, f, indent=2)

    print(f"Wrote {OUTPUT_PATH}")
    print(f"  Total datasets: {len(index)}")
    print(f"  With metadata: {meta_found}")
    print(f"  Without metadata: {meta_missing}")
    print(f"  Categories: {', '.join(output['categories'])}")


if __name__ == "__main__":
    build_index()
