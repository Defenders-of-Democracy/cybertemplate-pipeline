#!/usr/bin/env python3
"""
Backfill _run metadata into all existing audit_results JSON files.

Maps each file to the run that produced it and injects a _run block
at the top level of each JSON file. Idempotent — skips files that
already have _run metadata.

This is a one-time migration script for pre-RUN-003 files.
"""

import json
import hashlib
from pathlib import Path
from datetime import datetime, timezone

AUDIT_DIR = Path(__file__).parent / "audit_results"

# Map files to their originating runs
FILE_TO_RUN = {
    # === RUN-001: Initial ingestion (2026-03-09) ===
    "cleaned_tabular.json": {
        "run_id": "RUN-001", "phase": "CLEAN",
        "timestamp": "2026-03-09T20:06:57Z", "git_commit": "690acf2"
    },
    "cleaned_tabular_rows.json": {
        "run_id": "RUN-001", "phase": "CLEAN",
        "timestamp": "2026-03-09T20:06:57Z", "git_commit": "690acf2"
    },
    "dedup_report.json": {
        "run_id": "RUN-001", "phase": "CLEAN",
        "timestamp": "2026-03-09T20:06:57Z", "git_commit": "690acf2"
    },
    "transformed_evidence.json": {
        "run_id": "RUN-001", "phase": "TRANSFORM",
        "timestamp": "2026-03-09T20:07:44Z", "git_commit": "690acf2"
    },
    "transformed_flagged_rows.json": {
        "run_id": "RUN-001", "phase": "TRANSFORM",
        "timestamp": "2026-03-09T20:07:44Z", "git_commit": "690acf2"
    },
    "evidence_tiers/tier1_smoking_gun.json": {
        "run_id": "RUN-001", "phase": "CURATE",
        "timestamp": "2026-03-09T20:08:00Z", "git_commit": "690acf2"
    },
    "evidence_tiers/tier2_strong_support.json": {
        "run_id": "RUN-001", "phase": "CURATE",
        "timestamp": "2026-03-09T20:08:00Z", "git_commit": "690acf2"
    },
    "evidence_tiers/tier3_contextual.json": {
        "run_id": "RUN-001", "phase": "CURATE",
        "timestamp": "2026-03-09T20:08:00Z", "git_commit": "690acf2"
    },
    "evidence_tiers/tier4_raw_catalog.json": {
        "run_id": "RUN-001", "phase": "CURATE",
        "timestamp": "2026-03-09T20:08:00Z", "git_commit": "690acf2"
    },
    "evidence_tiers/bundle_summary.json": {
        "run_id": "RUN-001", "phase": "CURATE",
        "timestamp": "2026-03-09T20:08:00Z", "git_commit": "690acf2"
    },
    "evidence_tiers/promotion_log.json": {
        "run_id": "RUN-001", "phase": "CURATE",
        "timestamp": "2026-03-09T20:08:00Z", "git_commit": "690acf2"
    },

    # === PRE-RUN (ingestion outputs, no run assigned yet) ===
    "tabular_ingestion.json": {
        "run_id": "RUN-001", "phase": "INGEST",
        "timestamp": "2026-03-09T19:00:00Z", "git_commit": "690acf2",
        "note": "Pre-dates run system; assigned to RUN-001 as input/output"
    },
    "evidence_metadata.json": {
        "run_id": "RUN-001", "phase": "INGEST",
        "timestamp": "2026-03-09T19:00:00Z", "git_commit": "690acf2",
        "note": "Pre-dates run system; assigned to RUN-001 as input/output"
    },
    "spreadsheet_audit.json": {
        "run_id": "RUN-001", "phase": "AUDIT",
        "timestamp": "2026-03-09T19:00:00Z", "git_commit": "690acf2",
        "note": "Pre-dates run system; assigned to RUN-001"
    },

    # === RUN-002: Sprint extractions (2026-03-10) ===
    "sprint1_raw_extraction.json": {
        "run_id": "RUN-002", "phase": "EXTRACT_SPRINT1",
        "timestamp": "2026-03-10T01:36:00Z", "git_commit": "4e0ae23"
    },
    "threatassessment_extraction.json": {
        "run_id": "RUN-002", "phase": "EXTRACT_THREATASSESSMENT",
        "timestamp": "2026-03-10T01:49:32Z", "git_commit": "4e0ae23"
    },
    "sprint2_raw_extraction.json": {
        "run_id": "RUN-002", "phase": "EXTRACT_SPRINT2",
        "timestamp": "2026-03-10T18:00:30Z", "git_commit": "4e0ae23"
    },
    "prisma_full_extraction.json": {
        "run_id": "RUN-002", "phase": "EXTRACT",
        "timestamp": "2026-03-10T01:00:00Z", "git_commit": "4e0ae23",
        "note": "Prisma extraction, assigned to RUN-002"
    },
    "user_table_extracted.json": {
        "run_id": "RUN-002", "phase": "EXTRACT",
        "timestamp": "2026-03-10T01:00:00Z", "git_commit": "4e0ae23",
        "note": "User table extraction, assigned to RUN-002"
    },

    # === RUN-003: Orchestration (2026-03-10) ===
    "orchestration_status_2026-03-10.json": {
        "run_id": "RUN-003", "phase": "ORCHESTRATION_AUDIT",
        "timestamp": "2026-03-10T20:30:00Z", "git_commit": "230e623"
    },

    # === PRE-RUN: Example-Foreign metadata extraction ===
    "metadata_extract_March_2025_Example-Host_Russia_2026-03-09_092954.json": {
        "run_id": "RUN-001", "phase": "EXTRACT",
        "timestamp": "2026-03-09T09:29:54Z", "git_commit": "690acf2",
        "note": "Example-Foreign metadata extraction, pre-dates run system"
    },

    # === SPECIAL: Gemini extraction (pre-dates runs, assign to RUN-001) ===
    "gemini_merged_extraction.json": {
        "run_id": "RUN-001", "phase": "EXTRACT_VISION",
        "timestamp": "2026-03-09T12:00:00Z", "git_commit": "52da39a",
        "note": "578-frame Gemini extraction, pre-dates run system"
    },
    "frame_manifest.json": {
        "run_id": "RUN-001", "phase": "EXTRACT_VISION",
        "timestamp": "2026-03-09T12:00:00Z", "git_commit": "52da39a",
        "note": "Frame manifest from Gemini extraction"
    },
}

# Files to skip (not pipeline outputs, or handled separately)
SKIP_FILES = {
    "pipeline_log.json",      # Cross-run log, not owned by one run
    "agent_scratchpad.json",   # Temp agent state
    "gemini_checkpoint.json",  # Mutable checkpoint
    "NAMING_CONVENTION.md",    # Documentation
}

SKIP_DIRS = {"runs", "gemini_results"}


def sha256_file(filepath):
    h = hashlib.sha256()
    with open(filepath, "rb") as f:
        for chunk in iter(lambda: f.read(8192), b""):
            h.update(chunk)
    return h.hexdigest()


def inject_run_metadata(filepath, run_meta):
    """Inject _run block into a JSON file. Handles both dict and list top-levels."""
    try:
        text = filepath.read_text(encoding="utf-8-sig")
        data = json.loads(text)
    except (json.JSONDecodeError, UnicodeDecodeError) as e:
        print(f"  SKIP (parse error): {filepath.name} - {e}")
        return False

    # Already has _run metadata
    if isinstance(data, dict) and "_run" in data:
        print(f"  SKIP (already tagged): {filepath.name} -> {data['_run']['run_id']}")
        return False

    if isinstance(data, dict):
        # Insert _run as first key
        new_data = {"_run": run_meta}
        new_data.update(data)
    elif isinstance(data, list):
        # Wrap list in object
        new_data = {
            "_run": run_meta,
            "_note": "Original data was a JSON array, now wrapped with _run metadata",
            "data": data
        }
    else:
        print(f"  SKIP (unexpected type {type(data).__name__}): {filepath.name}")
        return False

    filepath.write_text(
        json.dumps(new_data, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8"
    )
    print(f"  TAGGED: {filepath.name} -> {run_meta['run_id']}/{run_meta['phase']}")
    return True


def main():
    print("=" * 60)
    print("Backfilling _run metadata into audit_results files")
    print("=" * 60)

    tagged = 0
    skipped = 0
    errors = 0
    unmatched = []

    # Process known files
    for rel_path, run_meta in FILE_TO_RUN.items():
        filepath = AUDIT_DIR / rel_path
        if not filepath.exists():
            print(f"  MISSING: {rel_path}")
            skipped += 1
            continue

        if inject_run_metadata(filepath, run_meta):
            tagged += 1
        else:
            skipped += 1

    # Scan for any unmatched JSON files
    for f in sorted(AUDIT_DIR.glob("*.json")):
        if f.name in SKIP_FILES:
            continue
        rel = f.name
        if rel not in FILE_TO_RUN:
            # Check if already tagged
            try:
                data = json.loads(f.read_text(encoding="utf-8"))
                if isinstance(data, dict) and "_run" in data:
                    continue
            except Exception:
                pass
            unmatched.append(rel)

    # Check evidence_tiers
    tiers_dir = AUDIT_DIR / "evidence_tiers"
    if tiers_dir.exists():
        for f in sorted(tiers_dir.glob("*.json")):
            rel = f"evidence_tiers/{f.name}"
            if rel not in FILE_TO_RUN:
                unmatched.append(rel)

    print()
    print(f"Results: {tagged} tagged, {skipped} skipped")
    if unmatched:
        print(f"\nUnmatched files (need manual assignment):")
        for u in unmatched:
            print(f"  - {u}")
    else:
        print("All files accounted for.")


if __name__ == "__main__":
    main()
