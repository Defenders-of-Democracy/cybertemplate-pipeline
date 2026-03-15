"""
Chain of Custody (COC) — Shared Module
========================================
SHA-256 hashing for all input files, before any transformation.
Used by all pipeline phases to enforce forensic integrity.

Usage:
    from coc import stamp_input, stamp_output, log_coc

Every phase script MUST call stamp_input() on every file it reads
before reading it. Output files get stamp_output() after writing.
"""

import hashlib
import json
import os
from datetime import datetime, timezone


def sha256_file(filepath):
    """Compute SHA-256 of a file. Returns hex string or None on error."""
    try:
        h = hashlib.sha256()
        with open(filepath, 'rb') as f:
            for chunk in iter(lambda: f.read(65536), b''):
                h.update(chunk)
        return h.hexdigest()
    except Exception as e:
        return f"ERROR: {e}"


def file_size(filepath):
    """Return file size in bytes, or -1 on error."""
    try:
        return os.path.getsize(filepath)
    except Exception:
        return -1


def stamp_input(filepath, label=None, registry=None):
    """
    Record the SHA-256 and size of an input file BEFORE reading it.
    Returns a dict with path, sha256, size, timestamp.
    If registry (list) is provided, appends the stamp to it.
    """
    stamp = {
        "label": label or os.path.basename(filepath),
        "path": str(filepath),
        "sha256": sha256_file(filepath),
        "size_bytes": file_size(filepath),
        "stamped_at": datetime.now(timezone.utc).isoformat(),
        "type": "input"
    }
    if registry is not None:
        registry.append(stamp)
    return stamp


def stamp_output(filepath, label=None, registry=None):
    """
    Record the SHA-256 and size of an output file AFTER writing it.
    Returns a dict with path, sha256, size, timestamp.
    """
    stamp = {
        "label": label or os.path.basename(filepath),
        "path": str(filepath),
        "sha256": sha256_file(filepath),
        "size_bytes": file_size(filepath),
        "stamped_at": datetime.now(timezone.utc).isoformat(),
        "type": "output"
    }
    if registry is not None:
        registry.append(stamp)
    return stamp


def log_coc(pipeline_log_path, phase_name, agent, input_stamps, output_stamps, summary, stats=None):
    """
    Write a COC log entry to pipeline_log.json.
    Always appends — never overwrites existing entries.
    """
    entry = {
        "phase": phase_name,
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "agent": agent,
        "status": "COMPLETE",
        "input_hashes": input_stamps,
        "output_hashes": output_stamps,
        "summary": summary,
        "stats": stats or {},
    }

    log = []
    if os.path.exists(pipeline_log_path):
        try:
            with open(pipeline_log_path, 'r', encoding='utf-8') as f:
                log = json.load(f)
        except Exception:
            log = []

    log.append(entry)

    with open(pipeline_log_path, 'w', encoding='utf-8') as f:
        json.dump(log, f, indent=2, default=str)

    return entry


def print_stamps(stamps, label=""):
    """Print SHA-256 stamps to stdout for visibility."""
    if label:
        print(f"\n[COC] {label}")
    for s in stamps:
        size_kb = s['size_bytes'] / 1024 if s['size_bytes'] >= 0 else -1
        print(f"  [{s['type'].upper()}] {s['label']}")
        print(f"         SHA-256: {s['sha256']}")
        print(f"         Size:    {size_kb:.1f} KB")
        print(f"         Path:    {s['path']}")
