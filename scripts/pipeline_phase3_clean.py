"""
Pipeline Phase 3: CLEAN
========================
Data-engineer subagent: deduplicate, normalize, flag null-heavy columns.

Reads:
  - scripts/audit_results/tabular_ingestion.json (manifest of 148 tabular files)
  - scripts/audit_results/evidence_metadata.json (1,394 evidence items)
  - Actual tabular files from rawdata/ (CSV, XLSX)

Outputs:
  - scripts/audit_results/cleaned_tabular.json
  - Appends to scripts/audit_results/pipeline_log.json
"""

import json
import os
import sys
import re
import hashlib
import io
from datetime import datetime, timezone
from collections import defaultdict

# Force UTF-8 stdout/stderr on Windows
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8', errors='replace')
sys.stderr = io.TextIOWrapper(sys.stderr.buffer, encoding='utf-8', errors='replace')

# Chain of Custody -- forensic integrity enforcement
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from coc import stamp_input, stamp_output, log_coc, print_stamps

# Paths -- worktree and main repo
BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MAIN_REPO = r'D:\0LOCAL\gitrepos\cybertemplate'
AUDIT_DIR = os.path.join(BASE_DIR, 'scripts', 'audit_results')
MAIN_AUDIT_DIR = os.path.join(MAIN_REPO, 'scripts', 'audit_results')

# Inputs: try worktree first, fall back to main repo
def _find(filename):
    for d in [AUDIT_DIR, MAIN_AUDIT_DIR]:
        p = os.path.join(d, filename)
        if os.path.exists(p):
            return p
    return os.path.join(AUDIT_DIR, filename)  # default

INGESTION_PATH = _find('tabular_ingestion.json')
EVIDENCE_PATH = _find('evidence_metadata.json')

# Outputs: always write to worktree
OUTPUT_PATH = os.path.join(AUDIT_DIR, 'cleaned_tabular.json')
LOG_PATH = os.path.join(AUDIT_DIR, 'pipeline_log.json')
os.makedirs(AUDIT_DIR, exist_ok=True)

# Rawdata search paths (in priority order)
RAWDATA_SEARCH_PATHS = [
    os.path.join(BASE_DIR, 'rawdata'),
    os.path.join(MAIN_REPO, 'rawdata'),
    # nostalgic-feynman worktree has the example-target spreadsheets
    r'D:\0LOCAL\gitrepos\cybertemplate\.claude\worktrees\nostalgic-feynman\rawdata',
    # Example-Target backup
    r'D:\Example-Target-All-Local',
    # ChinaTreasury backup
    r'D:\Example-Target-All-Local\ChinaTreasuryOtherStuffBackups',
]


def find_tabular_files(rawdata_dirs, filenames):
    """Walk rawdata dirs to find actual file paths for the given filenames."""
    file_map = defaultdict(list)  # filename -> [full_paths]
    target_set = set(filenames)

    for rawdata_dir in rawdata_dirs:
        if not os.path.isdir(rawdata_dir):
            continue
        for root, dirs, files in os.walk(rawdata_dir):
            # Skip hidden dirs, node_modules, etc.
            dirs[:] = [d for d in dirs if not d.startswith('.') and d != 'node_modules']
            for f in files:
                if f in target_set:
                    file_map[f].append(os.path.join(root, f))

    return file_map


def read_tabular_file(filepath):
    """Read a CSV or XLSX file and return (columns, rows_as_dicts, row_count)."""
    ext = os.path.splitext(filepath)[1].lower()
    rows = []
    columns = []

    try:
        if ext == '.csv':
            import csv
            with open(filepath, 'r', encoding='utf-8', errors='replace') as f:
                # Sniff delimiter
                sample = f.read(8192)
                f.seek(0)
                try:
                    dialect = csv.Sniffer().sniff(sample, delimiters=',\t;|')
                except csv.Error:
                    dialect = csv.excel
                reader = csv.DictReader(f, dialect=dialect)
                columns = reader.fieldnames or []
                for row in reader:
                    rows.append(row)

        elif ext in ('.xlsx', '.xls'):
            try:
                import openpyxl
                wb = openpyxl.load_workbook(filepath, read_only=True, data_only=True)
                for sheet_name in wb.sheetnames:
                    ws = wb[sheet_name]
                    header = None
                    for i, row in enumerate(ws.iter_rows(values_only=True)):
                        if i == 0:
                            header = [str(c) if c is not None else f'col_{j}' for j, c in enumerate(row)]
                            columns = header
                            continue
                        row_dict = {}
                        for j, val in enumerate(row):
                            col_name = header[j] if j < len(header) else f'col_{j}'
                            row_dict[col_name] = val
                        rows.append(row_dict)
                wb.close()
            except ImportError:
                print(f"  [WARN] openpyxl not available, skipping {filepath}")
                return columns, rows, 0
            except Exception as e:
                print(f"  [WARN] Error reading XLSX {filepath}: {e}")
                return columns, rows, 0

    except Exception as e:
        print(f"  [ERROR] Failed to read {filepath}: {e}")

    return columns, rows, len(rows)


def normalize_column_name(name):
    """Normalize column name: lowercase, underscores, strip whitespace."""
    if name is None:
        return 'unnamed'
    name = str(name).strip().lower()
    # Replace spaces, hyphens, dots with underscores
    name = re.sub(r'[\s\-\.]+', '_', name)
    # Remove non-alphanumeric except underscores
    name = re.sub(r'[^a-z0-9_]', '', name)
    # Collapse multiple underscores
    name = re.sub(r'_+', '_', name)
    # Strip leading/trailing underscores
    name = name.strip('_')
    return name or 'unnamed'


def row_fingerprint(row_dict):
    """Create a content hash for dedup. Ignores key names, just hashes sorted values."""
    vals = []
    for k in sorted(row_dict.keys()):
        v = row_dict[k]
        if v is None:
            vals.append('')
        else:
            vals.append(str(v).strip())
    content = '|'.join(vals)
    return hashlib.md5(content.encode('utf-8', errors='replace')).hexdigest()


def analyze_null_columns(all_rows, all_columns):
    """Find columns that are >80% null across all rows."""
    if not all_rows:
        return {}

    null_counts = defaultdict(int)
    total = len(all_rows)

    for row in all_rows:
        for col in all_columns:
            val = row.get(col)
            if val is None or (isinstance(val, str) and val.strip() in ('', 'None', 'null', 'N/A', 'nan')):
                null_counts[col] += 1

    null_heavy = {}
    for col in all_columns:
        pct = (null_counts[col] / total * 100) if total > 0 else 0
        if pct > 80:
            null_heavy[col] = round(pct, 1)

    return null_heavy


def main():
    print("=" * 70)
    print("PHASE 3: CLEAN -- Data Engineer Subagent")
    print("=" * 70)
    ts_start = datetime.now(timezone.utc)

    input_stamps = []
    output_stamps = []

    # Load manifest
    print(f"\n[1] Loading ingestion manifest: {INGESTION_PATH}")
    stamp_input(INGESTION_PATH, label='tabular_ingestion.json', registry=input_stamps)
    print_stamps(input_stamps[-1:], "Input: tabular_ingestion.json")
    with open(INGESTION_PATH, encoding='utf-8') as f:
        manifest = json.load(f)

    print(f"    Total tabular files listed: {manifest['total_tabular_files']}")
    print(f"    Total rows reported: {manifest['total_rows']}")

    # Collect all tabular filenames from all priority tiers
    all_filenames = set()
    file_priorities = {}  # filename -> priority
    for priority, data in manifest['by_priority'].items():
        for fname in data.get('tabular_files', []):
            all_filenames.add(fname)
            file_priorities[fname] = priority

    print(f"    Unique tabular filenames: {len(all_filenames)}")

    # Load evidence metadata
    print(f"\n[2] Loading evidence metadata: {EVIDENCE_PATH}")
    stamp_input(EVIDENCE_PATH, label='evidence_metadata.json', registry=input_stamps)
    print_stamps(input_stamps[-1:], "Input: evidence_metadata.json")
    with open(EVIDENCE_PATH, encoding='utf-8') as f:
        evidence_meta = json.load(f)
    print(f"    Total evidence items: {evidence_meta['total_items']}")

    # Deduplicate evidence titles
    all_titles = []
    for priority, data in evidence_meta['by_priority'].items():
        for title in data.get('titles', []):
            all_titles.append({'title': title, 'priority': priority})

    unique_titles = {}
    dup_titles = 0
    for item in all_titles:
        key = item['title'].strip().lower()
        if key not in unique_titles:
            unique_titles[key] = item
        else:
            dup_titles += 1
            # Keep higher priority
            existing_p = unique_titles[key]['priority']
            if item['priority'] < existing_p:  # P1 < P2 in string sort
                unique_titles[key] = item

    print(f"    Evidence titles before dedup: {len(all_titles)}")
    print(f"    Duplicate titles removed: {dup_titles}")
    print(f"    Unique evidence titles: {len(unique_titles)}")

    # Find actual files on disk
    print(f"\n[3] Scanning for tabular files on disk...")
    rawdata_dirs = RAWDATA_SEARCH_PATHS
    file_map = find_tabular_files(rawdata_dirs, all_filenames)
    found_count = sum(1 for v in file_map.values() if v)
    print(f"    Files found on disk: {found_count} / {len(all_filenames)}")

    # Read and process tabular files
    print(f"\n[4] Reading tabular files and performing dedup + normalization...")
    all_cleaned_rows = []
    all_columns = set()
    files_processed = 0
    files_skipped = 0
    total_raw_rows = 0
    total_deduped_rows = 0
    seen_fingerprints = set()
    file_stats = []
    null_heavy_global = defaultdict(int)

    # Process by priority: P1 first, then P2, P3
    for priority in ['P1_CRITICAL', 'P2_HIGH', 'P3_SUPPORTING']:
        tier_data = manifest['by_priority'].get(priority, {})
        tier_files = tier_data.get('tabular_files', [])
        processed_in_tier = set()

        for fname in tier_files:
            if fname in processed_in_tier:
                continue  # Skip duplicate filenames within same tier
            processed_in_tier.add(fname)

            paths = file_map.get(fname, [])
            if not paths:
                files_skipped += 1
                continue

            # Use first found path (they should be identical content)
            filepath = paths[0]
            print(f"  [{priority}] {fname}")

            # COC: stamp input before reading
            stamp_input(filepath, label=fname, registry=input_stamps)
            print(f"    SHA-256: {input_stamps[-1]['sha256']}")

            columns, rows, row_count = read_tabular_file(filepath)
            total_raw_rows += row_count

            if not rows:
                files_skipped += 1
                continue

            # Normalize column names
            col_map = {}
            for orig_col in columns:
                normalized = normalize_column_name(orig_col)
                col_map[orig_col] = normalized

            # Process rows
            file_new = 0
            file_dup = 0
            for row in rows:
                # Rename columns
                normalized_row = {}
                for orig_col, val in row.items():
                    new_col = col_map.get(orig_col, normalize_column_name(orig_col))
                    # Convert non-serializable types
                    if val is not None and not isinstance(val, (str, int, float, bool)):
                        val = str(val)
                    normalized_row[new_col] = val
                    all_columns.add(new_col)

                # Dedup by content fingerprint
                fp = row_fingerprint(normalized_row)
                if fp in seen_fingerprints:
                    file_dup += 1
                    continue

                seen_fingerprints.add(fp)
                normalized_row['_source_file'] = fname
                normalized_row['_priority'] = priority
                normalized_row['_fingerprint'] = fp
                all_cleaned_rows.append(normalized_row)
                file_new += 1

            total_deduped_rows += file_dup
            files_processed += 1

            file_stats.append({
                'filename': fname,
                'priority': priority,
                'raw_rows': row_count,
                'new_rows': file_new,
                'duplicates': file_dup,
                'columns': list(col_map.values()),
                'source_path': filepath
            })

    print(f"\n[5] Analyzing null-heavy columns...")
    all_cols_list = sorted(all_columns)
    null_heavy = analyze_null_columns(all_cleaned_rows, all_cols_list)
    print(f"    Columns with >80% null: {len(null_heavy)}")
    for col, pct in sorted(null_heavy.items(), key=lambda x: -x[1])[:20]:
        print(f"      {col}: {pct}% null")

    # Flag null-heavy columns in the output
    for col, pct in null_heavy.items():
        null_heavy_global[col] = pct

    # Build cleaned output
    print(f"\n[6] Building cleaned output...")

    # Deduplicate evidence items
    cleaned_evidence = []
    seen_evidence = set()
    for key, item in unique_titles.items():
        if key not in seen_evidence:
            seen_evidence.add(key)
            cleaned_evidence.append({
                'title': item['title'],
                'priority': item['priority'],
                'normalized_title': key
            })

    output = {
        'clean_date': ts_start.isoformat(),
        'phase': 'CLEAN',
        'stats': {
            'tabular_files_processed': files_processed,
            'tabular_files_skipped': files_skipped,
            'total_raw_rows': total_raw_rows,
            'total_cleaned_rows': len(all_cleaned_rows),
            'duplicates_removed': total_deduped_rows,
            'dedup_rate_pct': round(total_deduped_rows / max(total_raw_rows, 1) * 100, 1),
            'unique_columns': len(all_cols_list),
            'null_heavy_columns_count': len(null_heavy),
            'evidence_items_raw': len(all_titles),
            'evidence_items_cleaned': len(cleaned_evidence),
            'evidence_duplicates_removed': dup_titles,
        },
        'null_heavy_columns': null_heavy,
        'file_stats': file_stats,
        'all_columns': all_cols_list,
        'cleaned_evidence': cleaned_evidence,
        'cleaned_tabular_sample': all_cleaned_rows[:50],  # First 50 rows as sample
        'cleaned_tabular_count': len(all_cleaned_rows),
        'priority_breakdown': {
            'P1_CRITICAL': len([r for r in all_cleaned_rows if r.get('_priority') == 'P1_CRITICAL']),
            'P2_HIGH': len([r for r in all_cleaned_rows if r.get('_priority') == 'P2_HIGH']),
            'P3_SUPPORTING': len([r for r in all_cleaned_rows if r.get('_priority') == 'P3_SUPPORTING']),
        }
    }

    # Write a separate compact file with just the rows for downstream consumption
    # (The full row data could be very large, so we write stats + sample in the main file
    # and a separate file with all rows)
    rows_path = os.path.join(AUDIT_DIR, 'cleaned_tabular_rows.json')
    print(f"    Writing {len(all_cleaned_rows)} cleaned rows to {rows_path}")
    with open(rows_path, 'w', encoding='utf-8') as f:
        json.dump(all_cleaned_rows, f, indent=None, default=str, ensure_ascii=False)
    stamp_output(rows_path, label='cleaned_tabular_rows.json', registry=output_stamps)

    # Write main output
    print(f"    Writing cleaned manifest to {OUTPUT_PATH}")
    with open(OUTPUT_PATH, 'w', encoding='utf-8') as f:
        json.dump(output, f, indent=2, default=str, ensure_ascii=False)
    stamp_output(OUTPUT_PATH, label='cleaned_tabular.json', registry=output_stamps)

    print_stamps(output_stamps, "Phase 3 Output Stamps")

    # Log entry via COC
    ts_end = datetime.now(timezone.utc)
    duration = (ts_end - ts_start).total_seconds()

    summary_text = (
        f"Processed {files_processed} tabular files containing {total_raw_rows} raw rows. "
        f"Removed {total_deduped_rows} duplicate rows ({output['stats']['dedup_rate_pct']}% dedup rate), "
        f"yielding {len(all_cleaned_rows)} clean rows. "
        f"Normalized {len(all_cols_list)} column names to lowercase/underscore format. "
        f"Flagged {len(null_heavy)} columns as >80% null. "
        f"Deduped evidence catalog from {len(all_titles)} to {len(cleaned_evidence)} items "
        f"({dup_titles} title duplicates removed)."
    )

    log_coc(LOG_PATH, 'CLEAN', 'data-engineer', input_stamps, output_stamps,
            summary_text, stats=output['stats'])

    print(f"\n{'=' * 70}")
    print(f"PHASE 3: CLEAN COMPLETE")
    print(f"  Files processed: {files_processed} ({files_skipped} skipped)")
    print(f"  Raw rows: {total_raw_rows}")
    print(f"  Cleaned rows: {len(all_cleaned_rows)}")
    print(f"  Duplicates removed: {total_deduped_rows} ({output['stats']['dedup_rate_pct']}%)")
    print(f"  Null-heavy columns: {len(null_heavy)}")
    print(f"  Evidence items: {len(all_titles)} -> {len(cleaned_evidence)} (deduped {dup_titles})")
    print(f"  Duration: {duration:.1f}s")
    print(f"{'=' * 70}")

    return output


if __name__ == '__main__':
    main()
