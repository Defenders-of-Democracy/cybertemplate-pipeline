"""
usage_logger.py — Claude API usage logger
==========================================
Call log_usage() after every API response to append a JSONL record to
~/.claude/usage_log.jsonl (= D:/0LOCAL/.claude/usage_log.jsonl on this machine).

Usage:
    from usage_logger import log_usage
    response = client.messages.create(...)
    log_usage(response, model="claude-sonnet-4-6", task_label="my-task")
"""

import json
import time
from pathlib import Path

LOG_PATH = Path.home() / ".claude" / "usage_log.jsonl"

# $/1M tokens — standard (non-batch) rates
PRICING = {
    "claude-haiku-4-5":  {"in": 1.00, "cw": 1.25, "cr": 0.10, "out": 5.00},
    "claude-sonnet-4-6": {"in": 3.00, "cw": 3.75, "cr": 0.30, "out": 15.00},
    "claude-opus-4-6":   {"in": 5.00, "cw": 6.25, "cr": 0.50, "out": 25.00},
}


def log_usage(
    response,
    model: str,
    task_label: str = "",
    batch: bool = False,
) -> dict:
    """
    Append one JSON line to ~/.claude/usage_log.jsonl after every API call.

    Parameters
    ----------
    response    : The Anthropic Message response object (has .usage)
    model       : Model string, e.g. "claude-sonnet-4-6"
    task_label  : Short human label for this call (e.g. "classify-ips")
    batch       : Set True if this response came from the Batch API (50% off)

    Returns
    -------
    dict with the logged record (echoes what was written)
    """
    u = response.usage
    p = PRICING.get(model, PRICING["claude-sonnet-4-6"])
    M = 1_000_000

    inp  = getattr(u, "input_tokens", 0)
    cw   = getattr(u, "cache_creation_input_tokens", 0)
    cr   = getattr(u, "cache_read_input_tokens", 0)
    out  = getattr(u, "output_tokens", 0)
    total_in = inp + cr

    # Actual cost with cache rates
    actual = (
        inp * p["in"] / M
        + cw  * p["cw"] / M
        + cr  * p["cr"] / M
        + out * p["out"] / M
    )
    # Hypothetical cost with no cache (everything billed at full input rate)
    nocache = total_in * p["in"] / M + out * p["out"] / M

    if batch:
        actual  *= 0.5
        nocache *= 0.5   # batch = 50% off; compare apples-to-apples

    saved     = nocache - actual
    hit_ratio = cr / total_in if total_in else 0.0

    record = {
        "ts"          : time.strftime("%Y-%m-%dT%H:%M:%S"),
        "model"       : model,
        "task"        : task_label,
        "batch"       : batch,
        "inp"         : inp,
        "cache_write" : cw,
        "cache_read"  : cr,
        "out"         : out,
        "total_in"    : total_in,
        "hit_ratio"   : round(hit_ratio, 4),
        "cost_actual" : round(actual, 6),
        "cost_nocache": round(nocache, 6),
        "saved"       : round(saved, 6),
    }

    LOG_PATH.parent.mkdir(parents=True, exist_ok=True)
    with LOG_PATH.open("a", encoding="utf-8") as f:
        f.write(json.dumps(record) + "\n")

    return record


def print_turn_summary(record: dict) -> None:
    """Print a one-line per-turn proof to stdout."""
    hit = "HIT+" if record["cache_read"] > 0 else "MISS"
    print(
        f"[cache {hit} | "
        f"cr={record['cache_read']:,} cw={record['cache_write']:,} inp={record['inp']:,} out={record['out']:,} | "
        f"cost=${record['cost_actual']:.5f} | saved=${record['saved']:.5f} "
        f"({record['hit_ratio']*100:.0f}% hit) | "
        f"task={record['task'] or '-'}]"
    )


# ── quick self-test ──────────────────────────────────────────────────────────
if __name__ == "__main__":
    # Simulate a response object for testing without a live API key
    class FakeUsage:
        input_tokens = 500
        cache_creation_input_tokens = 4000
        cache_read_input_tokens = 0
        output_tokens = 120

    class FakeResponse:
        usage = FakeUsage()

    class FakeUsage2:
        input_tokens = 0
        cache_creation_input_tokens = 0
        cache_read_input_tokens = 4500
        output_tokens = 120

    class FakeResponse2:
        usage = FakeUsage2()

    print("=== Turn 1 (cold — cache WRITE) ===")
    r1 = log_usage(FakeResponse(), model="claude-sonnet-4-6", task_label="test-cold")
    print_turn_summary(r1)

    print("\n=== Turn 2 (warm — cache READ) ===")
    r2 = log_usage(FakeResponse2(), model="claude-sonnet-4-6", task_label="test-warm")
    print_turn_summary(r2)

    print(f"\nLog written to: {LOG_PATH}")
