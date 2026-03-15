"""
FSL-020: Merge vision extraction results into Example-Target dashboard format
Operator: Claude Code
Purpose: Convert vision_merged_extraction.json into dashboard-compatible JSON
         that can be pasted into example-target-customers.html via bulk import
Input: scripts/audit_results/vision_merged_extraction.json
Output: scripts/audit_results/dashboard_import.json (paste-ready for dashboard)
        scripts/audit_results/dashboard_import.tsv (for bulk paste into table)

Also generates per-table exports for non-User tables (ProxMoxVM, ApiKey, etc.)
"""

import json
import csv
import io
from pathlib import Path
from collections import defaultdict

VISION_RESULTS = Path(r"D:\0LOCAL\gitrepos\cybertemplate\.claude\worktrees\nostalgic-feynman\scripts\audit_results\vision_merged_extraction.json")
EXISTING_USERS = Path(r"D:\0LOCAL\gitrepos\cybertemplate\.claude\worktrees\nostalgic-feynman\scripts\audit_results\user_table_extracted.json")
OUTPUT_DIR = Path(r"D:\0LOCAL\gitrepos\cybertemplate\.claude\worktrees\nostalgic-feynman\scripts\audit_results")

# Dashboard User table columns (must match example-target-customers.html)
USER_COLUMNS = [
    "name", "email", "role", "phoneNumber", "billing_verified",
    "emailVerified", "identityVerified", "hashed_password", "source"
]


def load_existing_users() -> dict:
    """Load already-extracted users, keyed by email."""
    existing = {}
    if EXISTING_USERS.exists():
        with open(EXISTING_USERS, encoding="utf-8") as f:
            users = json.load(f)
        for u in users:
            email = u.get("email", "").strip().lower()
            if email:
                existing[email] = u
    print(f"Existing users loaded: {len(existing)}")
    return existing


def normalize_role(role_str: str) -> str:
    """Normalize role values."""
    if not role_str:
        return ""
    r = role_str.strip().upper()
    if r in ("CLIENT", "STAFF", "ADMIN"):
        return r
    if "admin" in role_str.lower():
        return "ADMIN"
    if "staff" in role_str.lower():
        return "STAFF"
    if "client" in role_str.lower():
        return "CLIENT"
    return role_str


def normalize_bool(val) -> str:
    """Normalize boolean-like values."""
    if isinstance(val, bool):
        return "true" if val else "false"
    if isinstance(val, str):
        v = val.strip().lower()
        if v in ("true", "yes", "1"):
            return "true"
        if v in ("false", "no", "0", "null", "none", ""):
            return "false"
    return "false"


def merge_users(vision_data: dict, existing: dict) -> list[dict]:
    """Merge vision-extracted users with existing, dedup by email."""
    merged = dict(existing)  # Start with existing

    user_rows = vision_data.get("by_table", {}).get("User", [])
    new_count = 0

    for row in user_rows:
        email = row.get("email", "").strip().lower()
        if not email or email in merged:
            continue

        # Map vision extraction fields to dashboard format
        user = {
            "name": row.get("name", ""),
            "email": row.get("email", ""),
            "role": normalize_role(row.get("role", "")),
            "phoneNumber": row.get("phoneNumber", row.get("phone", "")),
            "billing_verified": normalize_bool(row.get("billing_verified", "")),
            "emailVerified": normalize_bool(row.get("emailVerified", "")),
            "identityVerified": normalize_bool(row.get("identityVerified", "")),
            "hashed_password": row.get("hashed_password", ""),
            "source": f"vision:{row.get('_source_video', 'unknown')}",
            "id": row.get("id", ""),
        }
        merged[email] = user
        new_count += 1

    print(f"New users from vision: {new_count}")
    print(f"Total merged users: {len(merged)}")
    return list(merged.values())


def generate_tsv(users: list[dict]) -> str:
    """Generate TSV for bulk paste into dashboard table."""
    output = io.StringIO()
    writer = csv.writer(output, delimiter="\t")
    # Header
    writer.writerow(USER_COLUMNS)
    for u in users:
        writer.writerow([u.get(col, "") for col in USER_COLUMNS])
    return output.getvalue()


def export_other_tables(vision_data: dict):
    """Export non-User tables as separate JSON files."""
    by_table = vision_data.get("by_table", {})
    for table_name, rows in by_table.items():
        if table_name == "User" or not rows:
            continue
        out_path = OUTPUT_DIR / f"vision_{table_name.lower()}_rows.json"
        with open(out_path, "w", encoding="utf-8") as f:
            json.dump({
                "table": table_name,
                "row_count": len(rows),
                "rows": rows,
            }, f, indent=2, ensure_ascii=False)
        print(f"  {table_name}: {len(rows)} rows -> {out_path.name}")


def generate_stats(all_users: list[dict], vision_data: dict) -> dict:
    """Generate summary statistics."""
    role_counts = defaultdict(int)
    for u in all_users:
        role_counts[u.get("role", "unknown")] += 1

    source_counts = defaultdict(int)
    for u in all_users:
        src = u.get("source", "unknown")
        # Group by source type
        if src.startswith("vision:"):
            source_counts["video_frames"] += 1
        elif src in ("html_extraction", "screenshot"):
            source_counts[src] += 1
        else:
            source_counts["other"] += 1

    tables_found = list(vision_data.get("by_table", {}).keys())

    return {
        "total_users": len(all_users),
        "target_total": 269,
        "coverage_pct": round(len(all_users) / 269 * 100, 1),
        "role_distribution": dict(role_counts),
        "source_distribution": dict(source_counts),
        "tables_extracted": tables_found,
        "total_rows_all_tables": sum(
            len(rows) for rows in vision_data.get("by_table", {}).values()
        ),
    }


def main():
    if not VISION_RESULTS.exists():
        print(f"ERROR: Vision results not found: {VISION_RESULTS}")
        print("Run vision_extract_tables.py first!")
        print("\nOr if you want to generate dashboard import from existing data only:")

        existing = load_existing_users()
        if existing:
            users = list(existing.values())
            # Generate TSV for bulk paste
            tsv = generate_tsv(users)
            tsv_path = OUTPUT_DIR / "dashboard_import.tsv"
            with open(tsv_path, "w", encoding="utf-8") as f:
                f.write(tsv)
            print(f"\nGenerated TSV from existing data: {tsv_path}")
            print(f"Users: {len(users)}")
            print("Paste into dashboard's 'Bulk Paste' feature")
        return

    with open(VISION_RESULTS, encoding="utf-8") as f:
        vision_data = json.load(f)

    print(f"Vision extraction loaded: {vision_data.get('total_unique_rows', 0)} total rows")

    # Load existing users
    existing = load_existing_users()

    # Merge
    all_users = merge_users(vision_data, existing)

    # Generate dashboard import JSON
    dashboard_json = {
        "users": all_users,
        "import_format": "example-target_dashboard_v1",
        "column_order": USER_COLUMNS,
    }
    json_path = OUTPUT_DIR / "dashboard_import.json"
    with open(json_path, "w", encoding="utf-8") as f:
        json.dump(dashboard_json, f, indent=2, ensure_ascii=False)
    print(f"\nDashboard JSON: {json_path}")

    # Generate TSV for bulk paste
    tsv = generate_tsv(all_users)
    tsv_path = OUTPUT_DIR / "dashboard_import.tsv"
    with open(tsv_path, "w", encoding="utf-8") as f:
        f.write(tsv)
    print(f"Dashboard TSV: {tsv_path}")

    # Export other tables
    print("\nOther tables:")
    export_other_tables(vision_data)

    # Stats
    stats = generate_stats(all_users, vision_data)
    stats_path = OUTPUT_DIR / "extraction_stats.json"
    with open(stats_path, "w", encoding="utf-8") as f:
        json.dump(stats, f, indent=2)

    print(f"\n=== Pipeline Summary ===")
    print(f"  Users extracted: {stats['total_users']} / {stats['target_total']} ({stats['coverage_pct']}%)")
    print(f"  Roles: {stats['role_distribution']}")
    print(f"  Sources: {stats['source_distribution']}")
    print(f"  Tables found: {', '.join(stats['tables_extracted'])}")
    print(f"\n  To import into dashboard:")
    print(f"    1. Open example-target-customers.html")
    print(f"    2. Go to User Table tab")
    print(f"    3. Click 'Bulk Paste'")
    print(f"    4. Paste contents of: {tsv_path}")
    print(f"    5. Or use browser console: localStorage.setItem('example-target_users_v1', JSON.stringify(data))")


if __name__ == "__main__":
    main()
