"""
usage_report.py — Claude API cost savings report
=================================================
Run anytime to see how much token optimization has saved.

Usage:
    python usage_report.py              # last 7 days (default)
    python usage_report.py --days 30   # last 30 days
    python usage_report.py --days 1    # today only
    python usage_report.py --all       # all time

Output: box-drawing summary + per-model breakdown + per-task top-10

Requires: usage_logger.py to have been called at least once
"""

import json
import sys
from collections import defaultdict
from datetime import datetime, timedelta
from pathlib import Path

LOG_PATH = Path.home() / ".claude" / "usage_log.jsonl"


def load_records(days: int | None) -> list[dict]:
    if not LOG_PATH.exists():
        print(f"No log found at {LOG_PATH}")
        print("Run usage_logger.log_usage() after each API call to start tracking.")
        sys.exit(0)

    lines = LOG_PATH.read_text(encoding="utf-8").splitlines()
    records = [json.loads(l) for l in lines if l.strip()]

    if days is not None:
        cutoff = (datetime.now() - timedelta(days=days)).strftime("%Y-%m-%dT%H:%M:%S")
        records = [r for r in records if r.get("ts", "") >= cutoff]

    return records


def fmt_tokens(n: int) -> str:
    if n >= 1_000_000:
        return f"{n/1_000_000:.1f}M"
    if n >= 1_000:
        return f"{n/1_000:.1f}K"
    return str(n)


def main():
    # ── parse args ────────────────────────────────────────────────────────────
    all_time = "--all" in sys.argv
    days = None if all_time else 7
    for i, arg in enumerate(sys.argv):
        if arg == "--days" and i + 1 < len(sys.argv):
            days = int(sys.argv[i + 1])

    period_label = "All time" if all_time else f"Last {days} day{'s' if days != 1 else ''}"

    records = load_records(days)

    if not records:
        print(f"No records found for: {period_label}")
        sys.exit(0)

    # ── aggregate totals ──────────────────────────────────────────────────────
    total_calls   = len(records)
    total_actual  = sum(r["cost_actual"]  for r in records)
    total_nocache = sum(r["cost_nocache"] for r in records)
    total_saved   = sum(r["saved"]        for r in records)
    total_in      = sum(r.get("total_in", r["inp"] + r["cache_read"]) for r in records)
    total_cr      = sum(r["cache_read"]   for r in records)
    total_cw      = sum(r["cache_write"]  for r in records)
    total_out     = sum(r["out"]          for r in records)

    batch_records  = [r for r in records if r.get("batch")]
    batch_saved    = sum(r["saved"] for r in batch_records)
    cache_saved    = total_saved - batch_saved
    overall_pct    = total_saved / total_nocache * 100 if total_nocache else 0
    hit_ratio      = total_cr / total_in * 100 if total_in else 0.0

    # ── main summary box ──────────────────────────────────────────────────────
    W = 56  # box width
    def row(label, value, width=W):
        pad = width - len(label) - len(value) - 4
        return f"|  {label}{' ' * pad}{value}  |"

    print(f"\n+{'=' * W}+")
    print(f"|{'TOKEN OPTIMIZATION PROOF REPORT':^{W}}|")
    print(f"|{period_label:^{W}}|")
    print(f"+{'=' * W}+")
    print(row("API calls logged",      f"{total_calls:,}"))
    print(row("Total input tokens",    fmt_tokens(total_in)))
    print(row("  Cache WRITE tokens",  fmt_tokens(total_cw)))
    print(row("  Cache READ tokens",   fmt_tokens(total_cr)))
    print(row("  Full-price tokens",   fmt_tokens(sum(r["inp"] for r in records))))
    print(row("Output tokens",         fmt_tokens(total_out)))
    print(row("Cache hit ratio",       f"{hit_ratio:.1f}%"))
    print(f"+{'=' * W}+")
    print(row("Cost WITHOUT optimize", f"${total_nocache:.4f}"))
    print(row("Actual cost paid",      f"${total_actual:.4f}"))
    print(f"|{'-' * W}|")
    print(row("TOTAL SAVED",           f"${total_saved:.4f}  ({overall_pct:.0f}% off)"))
    print(row("  -> from cache hits",  f"${cache_saved:.4f}"))
    print(row("  -> from Batch API",   f"${batch_saved:.4f}"))
    print(f"+{'=' * W}+\n")

    # ── per-model breakdown ───────────────────────────────────────────────────
    by_model = defaultdict(lambda: {"calls": 0, "saved": 0.0, "actual": 0.0, "hits": []})
    for r in records:
        m = r["model"]
        by_model[m]["calls"]  += 1
        by_model[m]["saved"]  += r["saved"]
        by_model[m]["actual"] += r["cost_actual"]
        by_model[m]["hits"].append(r["hit_ratio"])

    print("Per-model breakdown:")
    print(f"  {'Model':<28} {'Calls':>6}  {'Saved':>10}  {'Actual':>10}  {'Avg hit':>7}")
    print(f"  {'-'*28} {'-'*6}  {'-'*10}  {'-'*10}  {'-'*7}")
    for model, d in sorted(by_model.items(), key=lambda x: -x[1]["saved"]):
        avg_hit = sum(d["hits"]) / len(d["hits"]) * 100 if d["hits"] else 0
        print(f"  {model:<28} {d['calls']:>6}  ${d['saved']:>9.4f}  ${d['actual']:>9.4f}  {avg_hit:>6.0f}%")

    # ── per-task top-10 ───────────────────────────────────────────────────────
    by_task = defaultdict(lambda: {"calls": 0, "saved": 0.0, "hits": []})
    for r in records:
        t = r.get("task") or "(unlabeled)"
        by_task[t]["calls"]  += 1
        by_task[t]["saved"]  += r["saved"]
        by_task[t]["hits"].append(r["hit_ratio"])

    top_tasks = sorted(by_task.items(), key=lambda x: -x[1]["saved"])[:10]
    if top_tasks:
        print(f"\nTop tasks by savings (top {min(10, len(top_tasks))}):")
        print(f"  {'Task':<30} {'Calls':>6}  {'Saved':>10}  {'Avg hit':>7}")
        print(f"  {'-'*30} {'-'*6}  {'-'*10}  {'-'*7}")
        for task, d in top_tasks:
            avg_hit = sum(d["hits"]) / len(d["hits"]) * 100 if d["hits"] else 0
            label = task[:30]
            print(f"  {label:<30} {d['calls']:>6}  ${d['saved']:>9.4f}  {avg_hit:>6.0f}%")

    # ── trend alert ───────────────────────────────────────────────────────────
    if hit_ratio < 20 and total_calls >= 3:
        print(f"\n[!] Cache hit ratio is only {hit_ratio:.0f}% -- check that stable content")
        print("    has cache_control: ephemeral and isn't changing between requests.")
    elif hit_ratio >= 50:
        print(f"\n[OK] Cache is performing well ({hit_ratio:.0f}% hit ratio).")

    print(f"\nLog: {LOG_PATH}  ({total_calls} records)\n")


if __name__ == "__main__":
    main()
