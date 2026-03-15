"""
Batch ingestion of ALL tabular data (XLSX + CSV) from rawdata/.
Extracts schema, row counts, sample rows, and column stats.
Outputs a single prioritized inventory JSON.

No API calls — all local Python processing.

Usage:
  python scripts/ingest_tabular.py
"""

import csv
import hashlib
import json
import os
import sys
import time
from collections import defaultdict
from pathlib import Path

try:
    from openpyxl import load_workbook
    HAS_OPENPYXL = True
except ImportError:
    HAS_OPENPYXL = False
    print("WARNING: openpyxl not installed. XLSX files will be skipped.")
    print("  Install: pip install openpyxl")

SCRIPT_DIR = Path(__file__).resolve().parent
PROJECT_ROOT = SCRIPT_DIR.parent
RAWDATA_DIR = PROJECT_ROOT / "rawdata"
OUTPUT_DIR = SCRIPT_DIR / "audit_results"
OUTPUT_FILE = OUTPUT_DIR / "tabular_ingestion.json"

# Investigation priority mapping
PRIORITY_KEYWORDS = {
    "P1_CRITICAL": [
        "treasury", "ldap", "fema", "china", "cert", "korea", "ukraine",
    ],
    "P2_HIGH": [
        "prometheus", "example-target", "shodan", "example", "network", "example-network",
        "node_network", "container", "kube_pod", "apiserver",
    ],
    "P3_SUPPORTING": [
        "bookmark", "spiderfoot", "crawl", "console_log", "perplexity",
        "media", "websock",
    ],
}

# Hypothesis mapping
HYPOTHESIS_KEYWORDS = {
    "H1_insider": ["example", "admin", "access", "fema", "ldap", "permission"],
    "H2_pipeline": ["example-target", "prometheus", "network", "container", "node", "kube", "transmit", "receive"],
    "H3_breach": ["treasury", "cert", "china", "korea", "example-vendor", "citrix"],
    "H4_handoff": ["russia", "example-network", "china", "ukraine", "shodan", "example"],
    "H5_payoff": ["grok", "starlink", "contract", "spacex"],
}

MAX_SAMPLE_ROWS = 5
MAX_CELL_LEN = 200


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(8192), b""):
            h.update(chunk)
    return h.hexdigest()


def classify_priority(filename: str) -> str:
    fname = filename.lower()
    for priority, keywords in PRIORITY_KEYWORDS.items():
        if any(kw in fname for kw in keywords):
            return priority
    return "P3_SUPPORTING"


def classify_hypotheses(filename: str) -> list:
    fname = filename.lower()
    matches = []
    for hyp, keywords in HYPOTHESIS_KEYWORDS.items():
        if any(kw in fname for kw in keywords):
            matches.append(hyp)
    return matches or ["unclassified"]


def truncate(val, max_len=MAX_CELL_LEN):
    s = str(val) if val is not None else ""
    return s[:max_len] + "..." if len(s) > max_len else s


def extract_xlsx(filepath: Path) -> list:
    """Extract all sheets from an XLSX file."""
    if not HAS_OPENPYXL:
        return [{"error": "openpyxl not installed"}]

    sheets = []
    try:
        wb = load_workbook(filepath, read_only=True, data_only=True)
        for sheet_name in wb.sheetnames:
            ws = wb[sheet_name]
            rows_data = []
            headers = None
            row_count = 0

            for i, row in enumerate(ws.iter_rows(values_only=True)):
                if i == 0:
                    headers = [truncate(c) for c in row]
                    continue
                row_count += 1
                if row_count <= MAX_SAMPLE_ROWS:
                    row_dict = {}
                    for j, val in enumerate(row):
                        col_name = headers[j] if j < len(headers) else f"col_{j}"
                        row_dict[col_name] = truncate(val)
                    rows_data.append(row_dict)

            sheets.append({
                "sheet_name": sheet_name,
                "columns": headers or [],
                "column_count": len(headers) if headers else 0,
                "row_count": row_count,
                "sample_rows": rows_data,
            })

        wb.close()
    except Exception as e:
        sheets.append({"error": str(e)})

    return sheets


def extract_csv(filepath: Path) -> dict:
    """Extract schema and sample from a CSV file."""
    # Try different encodings
    for encoding in ["utf-8", "utf-8-sig", "latin-1", "cp1252"]:
        try:
            with open(filepath, "r", encoding=encoding, errors="replace") as f:
                # Sniff delimiter
                sample = f.read(4096)
                f.seek(0)

                # Detect delimiter
                if "\t" in sample and sample.count("\t") > sample.count(","):
                    delimiter = "\t"
                else:
                    delimiter = ","

                reader = csv.DictReader(f, delimiter=delimiter)
                headers = reader.fieldnames or []

                rows_data = []
                row_count = 0
                for row in reader:
                    row_count += 1
                    if row_count <= MAX_SAMPLE_ROWS:
                        rows_data.append({k: truncate(v) for k, v in row.items()})

                return {
                    "columns": headers,
                    "column_count": len(headers),
                    "row_count": row_count,
                    "sample_rows": rows_data,
                    "delimiter": delimiter,
                    "encoding": encoding,
                }
        except UnicodeDecodeError:
            continue

    return {"error": "Could not decode file with any encoding"}


def find_all_tabular_files(root: Path) -> list:
    """Recursively find all XLSX and CSV files."""
    files = []
    for ext in ["*.xlsx", "*.csv"]:
        for f in root.rglob(ext):
            # Skip temp/hidden files
            if f.name.startswith("~") or f.name.startswith("."):
                continue
            files.append(f)
    return sorted(files)


def ingest_evidence_metadata(root: Path) -> list:
    """Scan for Bookmark/WebArchive metadata.json + hashes.json evidence items."""
    evidence = []
    for meta_path in root.rglob("metadata.json"):
        try:
            with open(meta_path, "r", encoding="utf-8") as f:
                meta = json.load(f)
        except Exception:
            continue

        # Check for companion hashes.json
        hashes_path = meta_path.parent / "hashes.json"
        file_hashes = {}
        if hashes_path.exists():
            try:
                with open(hashes_path, "r", encoding="utf-8") as f:
                    file_hashes = json.load(f)
            except Exception:
                pass

        rel_dir = meta_path.parent.relative_to(PROJECT_ROOT)
        tags = meta.get("tags", [])
        title = meta.get("title", "")
        url = meta.get("url", "")

        # Classify
        combined = (title + " " + " ".join(tags) + " " + url).lower()
        priority = "P3_SUPPORTING"
        for p, keywords in PRIORITY_KEYWORDS.items():
            if any(kw in combined for kw in keywords):
                priority = p
                break

        hyps = []
        for h, keywords in HYPOTHESIS_KEYWORDS.items():
            if any(kw in combined for kw in keywords):
                hyps.append(h)

        # Count archived HTML files
        html_files = list(meta_path.parent.glob("*.html"))
        png_files = list(meta_path.parent.glob("*.png"))
        jpg_files = list(meta_path.parent.glob("*.jpg"))

        evidence.append({
            "directory": str(rel_dir).replace("\\", "/"),
            "bookmark_id": meta.get("bookmark_id"),
            "title": title,
            "url": url,
            "domain": meta.get("domain", ""),
            "tags": tags,
            "created": meta.get("created", ""),
            "collection_path": meta.get("collection_path", ""),
            "priority": priority,
            "hypotheses": hyps or ["unclassified"],
            "file_hashes": file_hashes,
            "archived_html_count": len(html_files),
            "screenshot_count": len(png_files) + len(jpg_files),
        })

    # Sort by priority
    priority_order = {"P1_CRITICAL": 0, "P2_HIGH": 1, "P3_SUPPORTING": 2}
    evidence.sort(key=lambda x: (priority_order.get(x["priority"], 9), x.get("title", "")))
    return evidence


def main():
    if not RAWDATA_DIR.exists():
        print(f"ERROR: rawdata/ not found at {RAWDATA_DIR}")
        sys.exit(1)

    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

    print(f"Scanning {RAWDATA_DIR} for XLSX and CSV files...")
    files = find_all_tabular_files(RAWDATA_DIR)
    print(f"Found {len(files)} tabular files\n")

    results = []
    total_rows = 0

    for filepath in files:
        rel_path = filepath.relative_to(PROJECT_ROOT)
        size = filepath.stat().st_size
        ext = filepath.suffix.lower()
        priority = classify_priority(filepath.name)
        hypotheses = classify_hypotheses(filepath.name)

        safe_path = str(rel_path).encode("ascii", "replace").decode("ascii")
        print(f"  [{priority}] {safe_path} ({size:,} bytes)", end="", flush=True)

        file_hash = sha256_file(filepath)

        entry = {
            "file": str(rel_path).replace("\\", "/"),
            "filename": filepath.name,
            "format": ext,
            "size_bytes": size,
            "sha256": file_hash,
            "priority": priority,
            "hypotheses": hypotheses,
            "parent_dir": filepath.parent.name,
        }

        if ext == ".xlsx":
            sheets = extract_xlsx(filepath)
            entry["sheets"] = sheets
            rows = sum(s.get("row_count", 0) for s in sheets if "error" not in s)
            entry["total_rows"] = rows
            total_rows += rows
            print(f" -> {len(sheets)} sheets, {rows} rows")
        elif ext == ".csv":
            csv_data = extract_csv(filepath)
            entry["data"] = csv_data
            rows = csv_data.get("row_count", 0)
            entry["total_rows"] = rows
            total_rows += rows
            print(f" -> {rows} rows, {csv_data.get('column_count', '?')} cols")
        else:
            print(f" -> skipped")
            continue

        results.append(entry)

    # Sort by priority then by row count
    priority_order = {"P1_CRITICAL": 0, "P2_HIGH": 1, "P3_SUPPORTING": 2}
    results.sort(key=lambda x: (priority_order.get(x["priority"], 9), -x.get("total_rows", 0)))

    # Summary
    by_priority = defaultdict(list)
    for r in results:
        by_priority[r["priority"]].append(r)

    # --- Bookmark/WebArchive evidence metadata ---
    print(f"\nScanning for Bookmark/WebArchive evidence metadata...")
    evidence = ingest_evidence_metadata(RAWDATA_DIR)
    evidence_by_priority = defaultdict(list)
    for e in evidence:
        evidence_by_priority[e["priority"]].append(e)
    print(f"Found {len(evidence)} evidence items")

    EVIDENCE_FILE = OUTPUT_DIR / "evidence_metadata.json"
    evidence_output = {
        "ingestion_date": time.strftime("%Y-%m-%dT%H:%M:%SZ"),
        "total_items": len(evidence),
        "by_priority": {
            p: {
                "count": len(items),
                "titles": [i["title"] for i in items],
            }
            for p, items in sorted(evidence_by_priority.items())
        },
        "items": evidence,
    }
    with open(EVIDENCE_FILE, "w", encoding="utf-8") as f:
        json.dump(evidence_output, f, indent=2, ensure_ascii=False)

    # --- Combined output ---
    output = {
        "ingestion_date": time.strftime("%Y-%m-%dT%H:%M:%SZ"),
        "rawdata_dir": str(RAWDATA_DIR),
        "total_tabular_files": len(results),
        "total_rows": total_rows,
        "total_evidence_items": len(evidence),
        "by_priority": {
            p: {
                "tabular_count": len(items),
                "total_rows": sum(i.get("total_rows", 0) for i in items),
                "tabular_files": [i["filename"] for i in items],
                "evidence_count": len(evidence_by_priority.get(p, [])),
                "evidence_titles": [i["title"] for i in evidence_by_priority.get(p, [])],
            }
            for p, items in sorted(by_priority.items())
        },
        "files": results,
    }

    with open(OUTPUT_FILE, "w", encoding="utf-8") as f:
        json.dump(output, f, indent=2, ensure_ascii=False)

    print(f"\n{'='*60}")
    print(f"  INGESTION COMPLETE")
    print(f"{'='*60}")
    print(f"  Tabular files    : {len(results)}")
    print(f"  Total rows       : {total_rows:,}")
    print(f"  Evidence items   : {len(evidence)}")
    for p in sorted(set(list(by_priority.keys()) + list(evidence_by_priority.keys()))):
        tab_items = by_priority.get(p, [])
        ev_items = evidence_by_priority.get(p, [])
        rows = sum(i.get("total_rows", 0) for i in tab_items)
        print(f"  {p:16s} : {len(tab_items)} tabular ({rows:,} rows), {len(ev_items)} evidence")
    print(f"  Tabular output   : {OUTPUT_FILE}")
    print(f"  Evidence output  : {EVIDENCE_FILE}")
    print(f"{'='*60}")


if __name__ == "__main__":
    main()
