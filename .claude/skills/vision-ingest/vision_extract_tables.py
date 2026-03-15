"""
FSL-019: Vision-based table extraction from Example-Target screen recording frames
Operator: Claude Code
Purpose: Send extracted video frames to Claude Vision API to read Prisma Studio table data
Input: scripts/audit_results/frames/<video_id>/*.png
Output: scripts/audit_results/vision_results/<video_id>.json + vision_merged_extraction.json

Uses standard (streaming) API with concurrent workers and checkpoint/resume.
"""

import anthropic
import base64
import json
import os
import sys
import time
import concurrent.futures
from io import BytesIO
from pathlib import Path
from threading import Lock

try:
    from PIL import Image
    HAS_PIL = True
except ImportError:
    HAS_PIL = False

# ─── Configuration ───
# Resolve paths relative to this script, works from any worktree
_SCRIPT_DIR = Path(__file__).resolve().parent
_AUDIT_DIR = _SCRIPT_DIR / "audit_results"

FRAMES_DIR = _AUDIT_DIR / "frames"
RESULTS_DIR = _AUDIT_DIR / "vision_results"
MERGED_OUTPUT = _AUDIT_DIR / "vision_merged_extraction.json"
CHECKPOINT_FILE = _AUDIT_DIR / "vision_checkpoint.json"

# Fallback: if frames aren't in this worktree, check nostalgic-feynman
if not FRAMES_DIR.exists():
    _ALT = Path(r"D:\0LOCAL\gitrepos\cybertemplate\.claude\worktrees\nostalgic-feynman\scripts\audit_results\frames")
    if _ALT.exists():
        FRAMES_DIR = _ALT
        print(f"[INFO] Using frames from nostalgic-feynman worktree: {FRAMES_DIR}")

MODEL = "claude-haiku-4-5"
MAX_TOKENS = 2048
CONCURRENT_WORKERS = 5  # Parallel API calls
MAX_RETRIES = 3
RETRY_DELAY = 5  # seconds

# Prisma Studio table schemas we're looking for
EXTRACTION_PROMPT = """You are analyzing a screenshot from Prisma Studio, a database browser interface.
Your job is to extract ALL visible table data from this screenshot.

IMPORTANT RULES:
1. Extract EVERY visible row of data - do not skip any
2. Identify which database table is being shown (User, OAuthAccount, ProxMoxVM, ApiKey, Author, Project, Session, FirewallPort, Attack, HypervisorStorage, CartItem, AddressGroup, IPv4Address, Service, Activity, VirtualMachineNetworkInterface, or other)
3. For each row, extract all visible column values
4. If text is partially cut off, include what you can read followed by "..."
5. Note the column headers visible at the top
6. If multiple tables or popups are visible, extract from ALL of them

Return valid JSON in this exact format:
{
  "table_name": "User",
  "columns_visible": ["id", "name", "email", "role"],
  "rows": [
    {"id": "abc123", "name": "John Doe", "email": "john@example.com", "role": "CLIENT"},
  ],
  "notes": "any relevant observations about the data",
  "tab_or_popup": "main_table or popup_relation",
  "scroll_position": "top/middle/bottom if determinable"
}

If the screenshot does NOT show a database table (e.g., it shows a login page, dashboard, or non-table UI), return:
{"table_name": null, "rows": [], "notes": "description of what is shown"}

If MULTIPLE tables are visible (e.g., a popup over the main table), return an array of table objects.

Extract everything you can read. Every name, email, ID, date, IP address matters."""


def load_frame_as_base64(frame_path: Path) -> tuple[str, str]:
    """Load a frame, compress if needed, return (base64_data, media_type)."""
    if HAS_PIL:
        img = Image.open(frame_path)
        if img.width > 700:
            ratio = 700 / img.width
            img = img.resize((700, int(img.height * ratio)), Image.LANCZOS)
        buf = BytesIO()
        img.convert("RGB").save(buf, format="JPEG", quality=75)
        data = base64.standard_b64encode(buf.getvalue()).decode("utf-8")
        return data, "image/jpeg"
    else:
        with open(frame_path, "rb") as f:
            data = base64.standard_b64encode(f.read()).decode("utf-8")
        return data, "image/png"


def get_all_frames() -> list[dict]:
    """Scan frames directory and return list of frame metadata."""
    frames = []
    if not FRAMES_DIR.exists():
        print(f"ERROR: Frames directory not found: {FRAMES_DIR}")
        print("Run extract_video_frames.ps1 first!")
        sys.exit(1)

    for video_dir in sorted(FRAMES_DIR.iterdir()):
        if not video_dir.is_dir():
            continue
        video_id = video_dir.name
        for frame_file in sorted(video_dir.glob("*.png")):
            frames.append({
                "video_id": video_id,
                "frame_path": str(frame_file),
                "frame_name": frame_file.name,
                "custom_id": f"{video_id}__{frame_file.stem}",
            })

    return frames


def load_checkpoint() -> set:
    """Load set of already-processed custom_ids from checkpoint."""
    if not CHECKPOINT_FILE.exists():
        return set()
    try:
        with open(CHECKPOINT_FILE) as f:
            data = json.load(f)
        return set(data.get("completed", []))
    except (json.JSONDecodeError, KeyError):
        return set()


def save_checkpoint(completed: set):
    """Save checkpoint of completed custom_ids."""
    CHECKPOINT_FILE.parent.mkdir(parents=True, exist_ok=True)
    with open(CHECKPOINT_FILE, "w") as f:
        json.dump({"completed": list(completed), "updated": time.strftime("%Y-%m-%dT%H:%M:%SZ")}, f)


# Thread-safe result storage
results_lock = Lock()
checkpoint_lock = Lock()
completed_ids = set()
all_results = {}
error_count = 0
success_count = 0


def process_frame(client: anthropic.Anthropic, frame: dict) -> dict:
    """Process a single frame through the Vision API. Returns result dict."""
    global error_count, success_count

    custom_id = frame["custom_id"]
    video_id = frame["video_id"]

    for attempt in range(MAX_RETRIES):
        try:
            img_data, media_type = load_frame_as_base64(Path(frame["frame_path"]))

            response = client.messages.create(
                model=MODEL,
                max_tokens=MAX_TOKENS,
                messages=[{
                    "role": "user",
                    "content": [
                        {
                            "type": "image",
                            "source": {
                                "type": "base64",
                                "media_type": media_type,
                                "data": img_data,
                            },
                        },
                        {
                            "type": "text",
                            "text": EXTRACTION_PROMPT,
                        },
                    ],
                }],
            )

            text = response.content[0].text

            # Parse JSON from response
            try:
                json_start = text.find("{")
                json_end = text.rfind("}") + 1
                if json_start == -1:
                    json_start = text.find("[")
                    json_end = text.rfind("]") + 1
                parsed = json.loads(text[json_start:json_end])
            except (json.JSONDecodeError, ValueError):
                parsed = {"raw_text": text, "parse_error": True}

            # Store result
            with results_lock:
                if video_id not in all_results:
                    all_results[video_id] = []
                all_results[video_id].append({
                    "custom_id": custom_id,
                    "data": parsed,
                })
                success_count += 1

            # Update checkpoint
            with checkpoint_lock:
                completed_ids.add(custom_id)
                # Save checkpoint every 10 frames
                if len(completed_ids) % 10 == 0:
                    save_checkpoint(completed_ids)

            return {"status": "success", "custom_id": custom_id}

        except anthropic.RateLimitError:
            wait = 30 * (attempt + 1)
            print(f"  Rate limited on {custom_id}, waiting {wait}s...", flush=True)
            time.sleep(wait)
        except anthropic.APIConnectionError as e:
            wait = RETRY_DELAY * (attempt + 1)
            print(f"  Connection error on {custom_id} (attempt {attempt+1}): {e}", flush=True)
            time.sleep(wait)
        except anthropic.InternalServerError as e:
            wait = RETRY_DELAY * (attempt + 1)
            print(f"  Server error on {custom_id} (attempt {attempt+1}): {e}", flush=True)
            time.sleep(wait)
        except Exception as e:
            if attempt < MAX_RETRIES - 1:
                wait = RETRY_DELAY * (attempt + 1)
                print(f"  Error on {custom_id} (attempt {attempt+1}): {e}", flush=True)
                time.sleep(wait)
            else:
                print(f"  FAILED {custom_id} after {MAX_RETRIES} attempts: {e}", flush=True)
                with results_lock:
                    error_count += 1
                return {"status": "error", "custom_id": custom_id, "error": str(e)}

    # All retries exhausted
    with results_lock:
        error_count += 1
    return {"status": "error", "custom_id": custom_id, "error": "max retries exhausted"}


def estimate_cost(n_frames: int) -> dict:
    """Estimate standard API cost."""
    avg_in = 2000
    avg_out = 500
    pricing = {"in": 1.00, "out": 5.00}  # Haiku pricing per 1M tokens
    std = (n_frames * avg_in / 1e6) * pricing["in"] + (n_frames * avg_out / 1e6) * pricing["out"]
    return {
        "cost": round(std, 4),
        "frames": n_frames,
    }


def merge_all_results_from_dict(results: dict) -> list[dict]:
    """Merge all extracted rows, dedup by email/id."""
    all_rows = []
    seen_emails = set()
    seen_ids = set()

    for video_id, frames_data in results.items():
        for frame in frames_data:
            data = frame["data"]
            if isinstance(data, list):
                tables = data
            elif isinstance(data, dict) and data.get("table_name"):
                tables = [data]
            else:
                continue

            for table in tables:
                if not isinstance(table, dict):
                    continue
                table_name = table.get("table_name")
                if not table_name:
                    continue

                for row in table.get("rows", []):
                    if not isinstance(row, dict):
                        continue

                    row["_source_video"] = video_id
                    row["_source_table"] = table_name
                    row["_source_frame"] = frame["custom_id"]

                    email = row.get("email", "")
                    row_id = row.get("id", "")

                    if email and email in seen_emails:
                        continue
                    if row_id and row_id in seen_ids:
                        continue

                    if email:
                        seen_emails.add(email)
                    if row_id:
                        seen_ids.add(row_id)

                    all_rows.append(row)

    # Build output
    output = {
        "extraction_date": time.strftime("%Y-%m-%dT%H:%M:%SZ"),
        "total_unique_rows": len(all_rows),
        "by_table": {},
    }

    for row in all_rows:
        table = row.get("_source_table", "unknown")
        if table not in output["by_table"]:
            output["by_table"][table] = []
        output["by_table"][table].append(row)

    print("\n=== Merged Extraction Summary ===")
    for table_name, rows in output["by_table"].items():
        print(f"  {table_name}: {len(rows)} unique rows")
    print(f"  TOTAL: {len(all_rows)} unique rows")

    MERGED_OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    with open(MERGED_OUTPUT, "w", encoding="utf-8") as f:
        json.dump(output, f, indent=2, ensure_ascii=False)
    print(f"\nMerged output: {MERGED_OUTPUT}")

    return all_rows


def main():
    global completed_ids, all_results

    api_key = os.environ.get("ANTHROPIC_API_KEY")
    if not api_key:
        print("ERROR: Set ANTHROPIC_API_KEY environment variable")
        print('  $env:ANTHROPIC_API_KEY = "sk-ant-..."')
        sys.exit(1)

    client = anthropic.Anthropic(api_key=api_key)

    # Check for merge-only mode
    if len(sys.argv) > 1 and sys.argv[1] == "--merge-only":
        print("Merge-only mode: loading existing results...")
        if RESULTS_DIR.exists():
            for f in RESULTS_DIR.glob("*.json"):
                if f.name == "errors.json":
                    continue
                video_id = f.stem
                with open(f) as fh:
                    all_results[video_id] = json.load(fh)
        merge_all_results_from_dict(all_results)
        return

    # Get all frames
    frames = get_all_frames()
    if not frames:
        print("No frames found. Run extract_video_frames.ps1 first!")
        sys.exit(1)

    # Load checkpoint for resume
    completed_ids = load_checkpoint()
    remaining = [f for f in frames if f["custom_id"] not in completed_ids]

    # Also load any existing results
    if RESULTS_DIR.exists():
        for f in RESULTS_DIR.glob("*.json"):
            if f.name == "errors.json":
                continue
            video_id = f.stem
            try:
                with open(f) as fh:
                    all_results[video_id] = json.load(fh)
            except json.JSONDecodeError:
                pass

    if not remaining:
        print(f"All {len(frames)} frames already processed! Running merge...")
        merge_all_results_from_dict(all_results)
        return

    # Cost estimate
    est = estimate_cost(len(remaining))
    print(f"\n>> Vision extraction (streaming mode)")
    print(f"  Total frames : {len(frames)}")
    print(f"  Already done : {len(completed_ids)}")
    print(f"  Remaining    : {len(remaining)}")
    print(f"  Workers      : {CONCURRENT_WORKERS}")
    print(f"  Est. cost    : ${est['cost']:.4f}")
    print(f"  Est. time    : ~{len(remaining) // CONCURRENT_WORKERS // 2} min\n")

    # Process with thread pool
    start_time = time.time()
    print(f"Starting {CONCURRENT_WORKERS} concurrent workers...", flush=True)

    with concurrent.futures.ThreadPoolExecutor(max_workers=CONCURRENT_WORKERS) as executor:
        futures = {
            executor.submit(process_frame, client, frame): frame
            for frame in remaining
        }

        for i, future in enumerate(concurrent.futures.as_completed(futures)):
            result = future.result()
            elapsed = time.time() - start_time
            done = len(completed_ids)
            total = len(frames)
            rate = done / elapsed if elapsed > 0 else 0
            eta = (len(remaining) - (i + 1)) / rate if rate > 0 else 0

            if (i + 1) % 20 == 0 or (i + 1) == len(remaining):
                print(
                    f"  [{i+1}/{len(remaining)}] "
                    f"done={done}/{total} | "
                    f"ok={success_count} err={error_count} | "
                    f"{rate:.1f}/s | "
                    f"ETA {int(eta)}s",
                    flush=True,
                )

    # Final checkpoint
    save_checkpoint(completed_ids)

    # Save per-video results
    RESULTS_DIR.mkdir(parents=True, exist_ok=True)
    for video_id, frames_data in all_results.items():
        out_path = RESULTS_DIR / f"{video_id}.json"
        with open(out_path, "w", encoding="utf-8") as f:
            json.dump(frames_data, f, indent=2, ensure_ascii=False)

    # Merge
    merge_all_results_from_dict(all_results)

    elapsed = time.time() - start_time
    print(f"\n[OK] Pipeline complete in {int(elapsed)}s!")
    print(f"  Succeeded: {success_count}")
    print(f"  Errors: {error_count}")
    print(f"  Per-video results: {RESULTS_DIR}")
    print(f"  Merged extraction: {MERGED_OUTPUT}")
    print(f"  Feed into dashboard: run merge_to_dashboard.py next")


if __name__ == "__main__":
    main()
