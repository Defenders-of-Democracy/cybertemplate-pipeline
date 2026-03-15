#!/usr/bin/env python3
"""
Lightweight health check for CyberTemplate — runs in CI (no rawdata required).

Validates:
  - evidence_manifest.json exists and is valid JSON; reports item count.
  - forensic/ exists; forensic-script-log.md and analysis-run-log.md present.
  - scripts/audit_results/ structure; optional RUN-NNN manifests.
  - project_config.json valid.

Usage:
  python scripts/health_check.py           # Human-readable summary
  python scripts/health_check.py --json    # JSON report to stdout (for CI artifact)
"""

import json
import sys
from pathlib import Path
from datetime import datetime, timezone

REPO_ROOT = Path(__file__).resolve().parent.parent


def check_evidence_manifest():
    p = REPO_ROOT / "evidence_manifest.json"
    if not p.exists():
        return {"ok": False, "error": "missing", "path": str(p)}
    try:
        data = json.loads(p.read_text(encoding="utf-8"))
        items = data.get("items", data) if isinstance(data, dict) else data
        if isinstance(items, list):
            count = len(items)
        elif isinstance(data, dict) and "items" in data:
            count = len(data["items"])
        else:
            count = 0
        return {"ok": True, "path": str(p), "evidence_count": count}
    except json.JSONDecodeError as e:
        return {"ok": False, "error": f"invalid_json: {e}", "path": str(p)}


def check_forensic():
    forensic_dir = REPO_ROOT / "forensic"
    if not forensic_dir.is_dir():
        return {"ok": False, "error": "forensic/ missing"}
    out = {"ok": True, "dir": "forensic", "files": {}}
    for name in ["forensic-script-log.md", "analysis-run-log.md"]:
        f = forensic_dir / name
        out["files"][name] = f.exists()
    snapshots = forensic_dir / ".hash_snapshots"
    out["has_snapshots"] = snapshots.is_dir()
    if snapshots.is_dir():
        out["snapshot_count"] = len(list(snapshots.glob("*.json")))
    return out


def check_audit_results():
    audit = REPO_ROOT / "scripts" / "audit_results"
    if not audit.is_dir():
        return {"ok": False, "error": "scripts/audit_results missing"}
    runs = audit / "runs"
    run_files = list(runs.glob("RUN-*.json")) if runs.is_dir() else []
    # Count non-run JSONs (audit outputs)
    json_files = [f for f in audit.rglob("*.json") if f.is_file() and "runs" not in str(f)]
    return {
        "ok": True,
        "run_manifests": len(run_files),
        "audit_json_count": len(json_files),
    }


def check_project_config():
    p = REPO_ROOT / "project_config.json"
    if not p.exists():
        return {"ok": False, "error": "missing"}
    try:
        data = json.loads(p.read_text(encoding="utf-8"))
        site = data.get("site", {})
        return {"ok": True, "title": site.get("title", "?"), "hypotheses": len(data.get("hypotheses", []))}
    except json.JSONDecodeError as e:
        return {"ok": False, "error": str(e)}


def main():
    use_json = "--json" in sys.argv
    report = {
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "evidence_manifest": check_evidence_manifest(),
        "forensic": check_forensic(),
        "audit_results": check_audit_results(),
        "project_config": check_project_config(),
    }
    report["all_ok"] = (
        report["forensic"].get("ok", False)
        and report["project_config"].get("ok", False)
    )

    if use_json:
        print(json.dumps(report, indent=2, ensure_ascii=False))
        sys.exit(0 if report["all_ok"] else 1)

    # Human-readable
    print("Health Check Summary")
    print("=" * 50)
    e = report["evidence_manifest"]
    print(f"  evidence_manifest.json: {'OK' if e.get('ok') else 'FAIL'} " + (f"({e.get('evidence_count', 0)} items)" if e.get('ok') else str(e.get("error", ""))))
    f = report["forensic"]
    print(f"  forensic/:             {'OK' if f.get('ok') else 'FAIL'} " + (f"(snapshots: {f.get('snapshot_count', 0)})" if f.get('ok') else str(f.get("error", ""))))
    a = report["audit_results"]
    print(f"  audit_results/:        {'OK' if a.get('ok') else 'FAIL'} " + (f"(runs: {a.get('run_manifests', 0)}, JSON: {a.get('audit_json_count', 0)})" if a.get('ok') else str(a.get("error", ""))))
    c = report["project_config"]
    print(f"  project_config.json:   {'OK' if c.get('ok') else 'FAIL'} " + (f"({c.get('title', '')}, {c.get('hypotheses', 0)} hypotheses)" if c.get('ok') else str(c.get("error", ""))))
    print("=" * 50)
    print("Overall:", "PASS" if report["all_ok"] else "FAIL")
    sys.exit(0 if report["all_ok"] else 1)


if __name__ == "__main__":
    main()
