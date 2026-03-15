"""
FSL-020: Spreadsheet Audit & Extraction
Operator: Claude Code
Purpose: Audit all XLSX/CSV files in rawdata/example-target-spreadsheets, extract schemas + sample data
Input: rawdata/example-target-spreadsheets/**/*.{xlsx,csv,json}
Output: scripts/audit_results/spreadsheet_audit.json

Step 1 of AUDIT -> EXTRACT -> TRANSFORM -> DASHBOARD pipeline
"""

import json
import os
import sys
import hashlib
from pathlib import Path

# Fix Windows console encoding
if sys.stdout.encoding != 'utf-8':
    sys.stdout.reconfigure(encoding='utf-8', errors='replace')
    sys.stderr.reconfigure(encoding='utf-8', errors='replace')
from datetime import datetime

# Try imports
try:
    import openpyxl
    HAS_OPENPYXL = True
except ImportError:
    HAS_OPENPYXL = False

try:
    import csv as csv_module
    HAS_CSV = True
except ImportError:
    HAS_CSV = False

# Configuration
BASE_DIR = Path(r"D:\0LOCAL\gitrepos\cybertemplate\.claude\worktrees\nostalgic-feynman")
RAWDATA_DIR = BASE_DIR / "rawdata" / "example-target-spreadsheets"
OUTPUT_DIR = BASE_DIR / "scripts" / "audit_results"
OUTPUT_FILE = OUTPUT_DIR / "spreadsheet_audit.json"

def hash_file(path, algo="sha256"):
    """Compute hash of a file with specified algorithm."""
    try:
        h = hashlib.new(algo)
        with open(path, "rb") as f:
            for chunk in iter(lambda: f.read(8192), b""):
                h.update(chunk)
        return h.hexdigest()
    except (PermissionError, OSError) as e:
        return f"ERROR: {e}"


def detect_hash_algo(hash_str):
    """Detect hash algorithm from string length."""
    length = len(hash_str.strip())
    if length == 32:
        return "md5"
    elif length == 40:
        return "sha1"
    elif length == 64:
        return "sha256"
    elif length == 128:
        return "sha512"
    return None


def load_preexisting_hashes(base_dir):
    """Load all pre-existing hashes and build a lookup by filename.
    Returns dict: {filename: [{"hash": ..., "algo": ..., "source": ...}]}
    """
    lookup = {}

    for hash_dir in base_dir.rglob(".hash_snapshots"):
        if not hash_dir.is_dir():
            continue
        for f in hash_dir.glob("*.json"):
            try:
                with open(f, "r", encoding="utf-8", errors="replace") as fh:
                    data = json.load(fh)

                # Handle different formats: dict of {filename: hash}, list of {file, hash}, etc.
                if isinstance(data, dict):
                    for key, val in data.items():
                        if isinstance(val, str) and detect_hash_algo(val):
                            fname = os.path.basename(key)
                            if fname not in lookup:
                                lookup[fname] = []
                            lookup[fname].append({
                                "hash": val.strip(),
                                "algo": detect_hash_algo(val),
                                "source_file": str(f.relative_to(base_dir)),
                                "original_key": key,
                            })
                        elif isinstance(val, dict):
                            # Nested: {filename: {sha256: ..., md5: ...}}
                            for algo_name, hash_val in val.items():
                                if isinstance(hash_val, str) and detect_hash_algo(hash_val):
                                    fname = os.path.basename(key)
                                    if fname not in lookup:
                                        lookup[fname] = []
                                    lookup[fname].append({
                                        "hash": hash_val.strip(),
                                        "algo": algo_name.lower().replace("-", ""),
                                        "source_file": str(f.relative_to(base_dir)),
                                        "original_key": key,
                                    })
                elif isinstance(data, list):
                    for item in data:
                        if isinstance(item, dict):
                            fname = item.get("file", item.get("filename", item.get("name", "")))
                            hash_val = item.get("hash", item.get("sha256", item.get("md5", item.get("checksum", ""))))
                            if fname and hash_val and detect_hash_algo(hash_val):
                                bname = os.path.basename(fname)
                                if bname not in lookup:
                                    lookup[bname] = []
                                lookup[bname].append({
                                    "hash": hash_val.strip(),
                                    "algo": detect_hash_algo(hash_val),
                                    "source_file": str(f.relative_to(base_dir)),
                                    "original_key": fname,
                                })
            except Exception:
                pass

    return lookup

def audit_xlsx(filepath):
    """Audit a single XLSX file: extract sheet names, columns, row counts, sample rows."""
    if not HAS_OPENPYXL:
        return {"error": "openpyxl not installed"}

    try:
        # Use non-read_only mode for reliable row counts (fine for audit)
        wb = openpyxl.load_workbook(filepath, data_only=True)
        sheets = []
        for sheet_name in wb.sheetnames:
            ws = wb[sheet_name]

            # Get all values row by row
            all_rows = []
            for row in ws.iter_rows(values_only=True):
                all_rows.append(row)
                if len(all_rows) > 500:  # Cap at 500 for audit (just need count + sample)
                    break

            if not all_rows:
                sheets.append({"name": sheet_name, "rows": 0, "columns": [], "sample": []})
                continue

            # First row as headers
            headers = [str(c).strip() if c else f"col_{i}" for i, c in enumerate(all_rows[0])]

            # Count total rows (max_row is reliable in non-read_only mode)
            total_rows = ws.max_row - 1 if ws.max_row else 0

            # Sample data (up to 5 rows after header)
            sample = []
            for row in all_rows[1:6]:
                row_dict = {}
                for i, val in enumerate(row):
                    if i < len(headers):
                        row_dict[headers[i]] = str(val) if val is not None else None
                sample.append(row_dict)

            sheets.append({
                "name": sheet_name,
                "rows": total_rows,
                "columns": headers,
                "column_count": len(headers),
                "sample": sample,
            })

        wb.close()
        return {"sheets": sheets, "sheet_count": len(sheets)}

    except Exception as e:
        return {"error": str(e)}

def audit_csv(filepath):
    """Audit a single CSV file: extract columns, row count, sample rows."""
    try:
        # Detect encoding
        with open(filepath, "rb") as f:
            raw = f.read(4096)

        encoding = "utf-8"
        for enc in ["utf-8", "utf-8-sig", "latin-1", "cp1252"]:
            try:
                raw.decode(enc)
                encoding = enc
                break
            except (UnicodeDecodeError, LookupError):
                continue

        with open(filepath, "r", encoding=encoding, errors="replace") as f:
            # Try to detect delimiter
            sample_text = f.read(4096)
            f.seek(0)

            delimiter = ","
            if sample_text.count("\t") > sample_text.count(","):
                delimiter = "\t"
            elif sample_text.count("|") > sample_text.count(","):
                delimiter = "|"

            reader = csv_module.reader(f, delimiter=delimiter)
            rows = []
            for i, row in enumerate(reader):
                rows.append(row)
                if i >= 5:  # header + 5 sample rows
                    break

            if not rows:
                return {"rows": 0, "columns": [], "sample": []}

            headers = [str(c).strip() for c in rows[0]]

            # Count total rows
            f.seek(0)
            total_rows = sum(1 for _ in f) - 1  # minus header

            # Sample data
            sample = []
            for row in rows[1:]:
                row_dict = {}
                for i, val in enumerate(row):
                    if i < len(headers):
                        row_dict[headers[i]] = val.strip() if val else None
                sample.append(row_dict)

            return {
                "rows": total_rows,
                "columns": headers,
                "column_count": len(headers),
                "delimiter": delimiter,
                "encoding": encoding,
                "sample": sample,
            }

    except Exception as e:
        return {"error": str(e)}

def audit_json_file(filepath):
    """Audit a single JSON file: extract top-level keys, record count, sample."""
    try:
        with open(filepath, "r", encoding="utf-8", errors="replace") as f:
            data = json.load(f)

        if isinstance(data, list):
            record_count = len(data)
            if data and isinstance(data[0], dict):
                columns = list(data[0].keys())
                sample = data[:3]
            else:
                columns = []
                sample = data[:3]
            return {
                "type": "array",
                "records": record_count,
                "columns": columns,
                "sample": sample,
            }
        elif isinstance(data, dict):
            return {
                "type": "object",
                "top_keys": list(data.keys())[:20],
                "key_count": len(data.keys()),
                "sample_values": {k: str(v)[:200] for k, v in list(data.items())[:5]},
            }
        else:
            return {"type": type(data).__name__, "value": str(data)[:500]}

    except Exception as e:
        return {"error": str(e)}


def discover_hash_snapshots(base_dir):
    """Find all existing hash snapshot files that came with the source data.
    These are separate from our ingest-time SHA-256 hashes.
    Returns dict mapping relative paths to their pre-existing hash data."""
    hash_snapshots = {}

    # Look for .hash_snapshots directories and hash files
    for hash_dir in base_dir.rglob(".hash_snapshots"):
        if hash_dir.is_dir():
            for f in hash_dir.glob("*.json"):
                try:
                    with open(f, "r", encoding="utf-8", errors="replace") as fh:
                        data = json.load(fh)
                    hash_snapshots[str(f.relative_to(base_dir))] = {
                        "source": str(f.relative_to(base_dir)),
                        "type": "pre-existing hash snapshot",
                        "data": data if isinstance(data, dict) else {"records": len(data) if isinstance(data, list) else 1},
                    }
                except Exception:
                    pass

    # Look for files with "hash" or "checksum" in name
    for pattern in ["*hash*", "*checksum*", "*sha256*", "*md5*"]:
        for f in base_dir.rglob(pattern):
            if f.is_file() and f.suffix in [".json", ".txt", ".csv"]:
                rel = str(f.relative_to(base_dir))
                if rel not in hash_snapshots:
                    try:
                        with open(f, "r", encoding="utf-8", errors="replace") as fh:
                            content = fh.read(4096)
                        hash_snapshots[rel] = {
                            "source": rel,
                            "type": "discovered hash file",
                            "preview": content[:500],
                        }
                    except Exception:
                        pass

    return hash_snapshots


def main():
    print(f"\n=== Sprint 1: Spreadsheet Audit ===")
    print(f"Source: {RAWDATA_DIR}")
    print(f"Output: {OUTPUT_FILE}")

    if not HAS_OPENPYXL:
        print("\nWARNING: openpyxl not installed. Install with:")
        print('  pip install openpyxl')
        print("XLSX files will be skipped.\n")

    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

    # Discover pre-existing hash snapshots
    print("Discovering pre-existing hash snapshots...")
    hash_snapshots = discover_hash_snapshots(RAWDATA_DIR)
    preexisting_hashes = load_preexisting_hashes(RAWDATA_DIR)
    if hash_snapshots:
        print(f"  Found {len(hash_snapshots)} pre-existing hash snapshot files")
    if preexisting_hashes:
        print(f"  Loaded pre-existing hashes for {len(preexisting_hashes)} files")
    if not hash_snapshots and not preexisting_hashes:
        print("  No pre-existing hash snapshots found")

    audit = {
        "audit_date": datetime.now().isoformat(),
        "source_dir": str(RAWDATA_DIR),
        "hash_note": "Each file has 'ingest_sha256' (computed at audit time) and optionally 'pre_existing_hashes' (from source data hash snapshots)",
        "pre_existing_hash_snapshots": hash_snapshots,
        "files": [],
        "summary": {
            "xlsx": 0,
            "csv": 0,
            "json": 0,
            "total_rows": 0,
            "errors": 0,
        }
    }

    # Find all files (skip directories that happen to have .json extension)
    all_files = []
    for ext in ["*.xlsx", "*.csv", "*.json"]:
        for f in RAWDATA_DIR.rglob(ext):
            if f.is_file():
                all_files.append(f)

    all_files.sort(key=lambda p: p.name)
    print(f"Found {len(all_files)} files to audit\n")

    for i, filepath in enumerate(all_files):
        rel_path = str(filepath.relative_to(RAWDATA_DIR))
        file_size = filepath.stat().st_size

        # Compute our ingest-time SHA-256 (chain of custody)
        ingest_sha256 = hash_file(filepath, "sha256")

        # Check for pre-existing hashes and verify with matching algorithm
        filename = filepath.name
        pre_hashes = preexisting_hashes.get(filename, [])
        hash_verification = []
        for ph in pre_hashes:
            # Compute SAME algorithm to compare apples-to-apples
            our_hash = hash_file(filepath, ph["algo"])
            match = (our_hash == ph["hash"])
            hash_verification.append({
                "algo": ph["algo"],
                "pre_existing_hash": ph["hash"],
                "our_computed_hash": our_hash,
                "match": match,
                "source_file": ph["source_file"],
            })
            if not match:
                print(f" HASH MISMATCH ({ph['algo']})!", end="", flush=True)

        ext = filepath.suffix.lower()

        print(f"  [{i+1}/{len(all_files)}] {rel_path} ({file_size:,} bytes)", end="", flush=True)

        if ext == ".xlsx":
            result = audit_xlsx(filepath)
            audit["summary"]["xlsx"] += 1
            if "sheets" in result:
                for s in result["sheets"]:
                    audit["summary"]["total_rows"] += s.get("rows", 0)
        elif ext == ".csv":
            result = audit_csv(filepath)
            audit["summary"]["csv"] += 1
            audit["summary"]["total_rows"] += result.get("rows", 0)
        elif ext == ".json":
            result = audit_json_file(filepath)
            audit["summary"]["json"] += 1
            if "records" in result:
                audit["summary"]["total_rows"] += result["records"]
        else:
            result = {"error": f"Unknown extension: {ext}"}

        if "error" in result:
            audit["summary"]["errors"] += 1
            print(f" ERROR: {result['error']}")
        else:
            # Get row count from various result structures
            rows = result.get("rows", 0)
            if not rows and "records" in result:
                rows = result["records"]
            if not rows and "sheets" in result:
                rows = sum(s.get("rows", 0) for s in result["sheets"])
            print(f" -> {rows} rows")

        file_entry = {
            "path": rel_path,
            "size_bytes": file_size,
            "ingest_sha256": ingest_sha256,
            "type": ext.lstrip("."),
            "pre_existing_hashes": hash_verification if hash_verification else None,
            "audit": result,
        }
        audit["files"].append(file_entry)

    # Write output
    with open(OUTPUT_FILE, "w", encoding="utf-8") as f:
        json.dump(audit, f, indent=2, ensure_ascii=False, default=str)

    print(f"\n=== Audit Summary ===")
    print(f"  XLSX files: {audit['summary']['xlsx']}")
    print(f"  CSV files:  {audit['summary']['csv']}")
    print(f"  JSON files: {audit['summary']['json']}")
    print(f"  Total rows: {audit['summary']['total_rows']:,}")
    print(f"  Errors:     {audit['summary']['errors']}")
    print(f"\n  Output: {OUTPUT_FILE}")
    print(f"  Size: {OUTPUT_FILE.stat().st_size:,} bytes")

if __name__ == "__main__":
    main()
