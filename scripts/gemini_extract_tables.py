"""
Vision-based table extraction using Gemini Flash via REST API.
Supports two backends:
  1. Google Gemini direct (free tier) — set GEMINI_API_KEY
  2. OpenRouter (paid, very cheap) — set OPENROUTER_API_KEY

No SDK dependency — uses raw HTTP requests. Works with any Python 3.x.

Usage:
  python gemini_extract_tables.py              # process all unprocessed frames
  python gemini_extract_tables.py --merge-only # re-merge existing results without API calls
"""

import base64
import json
import os
import sys
import time
import urllib.request
import urllib.error
from io import BytesIO
from pathlib import Path
from collections import defaultdict

try:
    from PIL import Image
    HAS_PIL = True
except ImportError:
    HAS_PIL = False
    print("WARNING: Pillow not installed. Frames won't be compressed. Install: pip install Pillow")

# ─── Configuration ───
_SCRIPT_DIR = Path(__file__).resolve().parent
_AUDIT_DIR = _SCRIPT_DIR / "audit_results"

FRAMES_DIR = _AUDIT_DIR / "frames"
RESULTS_DIR = _AUDIT_DIR / "gemini_results"
MERGED_OUTPUT = _AUDIT_DIR / "gemini_merged_extraction.json"
CHECKPOINT_FILE = _AUDIT_DIR / "gemini_checkpoint.json"

# Fallback: check nostalgic-feynman worktree for frames
if not FRAMES_DIR.exists():
    _ALT = Path(r"D:\0LOCAL\gitrepos\cybertemplate\.claude\worktrees\nostalgic-feynman\scripts\audit_results\frames")
    if _ALT.exists():
        FRAMES_DIR = _ALT
        print(f"[INFO] Using frames from: {FRAMES_DIR}")

# Backend detection: OpenRouter takes priority if set
OPENROUTER_KEY = os.environ.get("OPENROUTER_API_KEY", "")
GEMINI_KEY = os.environ.get("GEMINI_API_KEY", "")
USE_OPENROUTER = bool(OPENROUTER_KEY)

# Model IDs per backend
GEMINI_MODEL = "gemini-2.0-flash"
OPENROUTER_MODEL = "google/gemini-2.0-flash-001"

GEMINI_API_URL = f"https://generativelanguage.googleapis.com/v1beta/models/{GEMINI_MODEL}:generateContent"
OPENROUTER_API_URL = "https://openrouter.ai/api/v1/chat/completions"

RPM_LIMIT = 10
REQUEST_DELAY = 60 / RPM_LIMIT + 1.0  # ~7s between requests (conservative)
MAX_RETRIES = 5
RETRY_DELAY = 30  # longer backoff on rate limit
CHECKPOINT_EVERY = 10

EXTRACTION_PROMPT = """You are analyzing a screenshot from Prisma Studio, a database browser interface.
Your job is to extract ALL visible table data from this screenshot.

IMPORTANT RULES:
1. Extract EVERY visible row of data - do not skip any
2. Identify which database table is being shown (User, OAuthAccount, ProxMoxVM, ApiKey, Author, Project, Session, FirewallPort, Attack, HypervisorStorage, CartItem, AddressGroup, IPv4Address, Service, Activity, VirtualMachineNetworkInterface, or other)
3. For each row, extract all visible column values
4. If text is partially cut off, include what you can read followed by "..."
5. Note the column headers visible at the top
6. If multiple tables or popups are visible, extract from ALL of them

Return ONLY valid JSON in this exact format (no markdown, no code fences):
{
  "table_name": "User",
  "columns_visible": ["id", "name", "email", "role"],
  "rows": [
    {"id": "abc123", "name": "John Doe", "email": "john@example.com", "role": "CLIENT"}
  ],
  "total_rows_indicated": null,
  "rows_visible": 1,
  "notes": "any relevant observations about the data",
  "tab_or_popup": "main_table or popup_relation",
  "scroll_position": "top/middle/bottom if determinable"
}

If the screenshot does NOT show a database table (e.g., it shows a login page, dashboard, or non-table UI), return:
{"table_name": null, "rows": [], "notes": "description of what is shown"}

If MULTIPLE tables are visible (e.g., a popup over the main table), return an array of table objects.

Extract everything you can read. Every name, email, ID, date, IP address matters."""


def load_frame_as_base64(frame_path: Path) -> tuple:
    """Load frame, compress if possible, return (base64_data, mime_type)."""
    if HAS_PIL:
        img = Image.open(frame_path)
        if img.width > 700:
            ratio = 700 / img.width
            img = img.resize((700, int(img.height * ratio)), Image.LANCZOS)
        if img.mode == "RGBA":
            img = img.convert("RGB")
        buf = BytesIO()
        img.save(buf, format="JPEG", quality=75)
        data = base64.standard_b64encode(buf.getvalue()).decode("utf-8")
        return data, "image/jpeg"
    else:
        with open(frame_path, "rb") as f:
            data = base64.standard_b64encode(f.read()).decode("utf-8")
        return data, "image/png"


def get_all_frames() -> list:
    """Scan frames directory and return list of frame metadata."""
    frames = []
    if not FRAMES_DIR.exists():
        print(f"ERROR: Frames directory not found: {FRAMES_DIR}")
        print("Run extract_video_frames.ps1 first!")
        sys.exit(1)

    for video_dir in sorted(FRAMES_DIR.iterdir()):
        if not video_dir.is_dir() or video_dir.name.startswith("_"):
            continue
        video_id = video_dir.name
        for frame_file in sorted(video_dir.glob("*.png")):
            if "_duplicates" in str(frame_file):
                continue
            frames.append({
                "video_id": video_id,
                "frame_path": str(frame_file),
                "frame_name": frame_file.name,
                "custom_id": f"{video_id}__{frame_file.stem}",
            })

    return frames


def load_checkpoint() -> set:
    if not CHECKPOINT_FILE.exists():
        return set()
    try:
        with open(CHECKPOINT_FILE) as f:
            data = json.load(f)
        return set(data.get("processed", []))
    except Exception:
        return set()


def save_checkpoint(processed: set):
    with open(CHECKPOINT_FILE, "w") as f:
        json.dump({"processed": sorted(processed), "count": len(processed)}, f)


def extract_json_from_response(text: str):
    """Parse JSON from Gemini response, handling markdown fences."""
    text = text.strip()
    if text.startswith("```"):
        lines = text.split("\n")
        lines = lines[1:]
        if lines and lines[-1].strip() == "```":
            lines = lines[:-1]
        text = "\n".join(lines).strip()

    try:
        return json.loads(text)
    except json.JSONDecodeError:
        # Try to find JSON object
        start = text.find("{")
        end = text.rfind("}") + 1
        if start >= 0 and end > start:
            try:
                return json.loads(text[start:end])
            except json.JSONDecodeError:
                pass
        # Try array
        start = text.find("[")
        end = text.rfind("]") + 1
        if start >= 0 and end > start:
            try:
                return json.loads(text[start:end])
            except json.JSONDecodeError:
                pass
    return None


def call_gemini_direct(api_key: str, b64_data: str, mime_type: str, prompt: str) -> str:
    """Call Google Gemini REST API directly. Returns response text."""
    url = f"{GEMINI_API_URL}?key={api_key}"

    payload = {
        "contents": [{
            "parts": [
                {"text": prompt},
                {"inline_data": {"mime_type": mime_type, "data": b64_data}},
            ]
        }],
        "generationConfig": {
            "maxOutputTokens": 4096,
            "temperature": 0.1,
        }
    }

    data = json.dumps(payload).encode("utf-8")
    req = urllib.request.Request(
        url,
        data=data,
        headers={"Content-Type": "application/json"},
        method="POST",
    )

    with urllib.request.urlopen(req, timeout=60) as resp:
        result = json.loads(resp.read().decode("utf-8"))

    candidates = result.get("candidates", [])
    if not candidates:
        return ""
    parts = candidates[0].get("content", {}).get("parts", [])
    if not parts:
        return ""
    return parts[0].get("text", "")


def call_openrouter(api_key: str, b64_data: str, mime_type: str, prompt: str) -> str:
    """Call OpenRouter API (OpenAI-compatible). Returns response text."""
    payload = {
        "model": OPENROUTER_MODEL,
        "max_tokens": 4096,
        "temperature": 0.1,
        "messages": [{
            "role": "user",
            "content": [
                {"type": "text", "text": prompt},
                {"type": "image_url", "image_url": {
                    "url": f"data:{mime_type};base64,{b64_data}"
                }},
            ]
        }]
    }

    data = json.dumps(payload).encode("utf-8")
    req = urllib.request.Request(
        OPENROUTER_API_URL,
        data=data,
        headers={
            "Content-Type": "application/json",
            "Authorization": f"Bearer {api_key}",
            "HTTP-Referer": "https://github.com/goodoleusa/cybertemplate",
        },
        method="POST",
    )

    with urllib.request.urlopen(req, timeout=120) as resp:
        result = json.loads(resp.read().decode("utf-8"))

    choices = result.get("choices", [])
    if not choices:
        return ""
    return choices[0].get("message", {}).get("content", "")


def call_vision_api(api_key: str, b64_data: str, mime_type: str, prompt: str) -> str:
    """Route to the correct backend."""
    if USE_OPENROUTER:
        return call_openrouter(api_key, b64_data, mime_type, prompt)
    return call_gemini_direct(api_key, b64_data, mime_type, prompt)


def process_frame(api_key: str, frame: dict):
    """Send one frame to Gemini and extract table data."""
    frame_path = Path(frame["frame_path"])
    if not frame_path.exists():
        print(f"  SKIP: {frame['custom_id']} (file not found)")
        return None

    b64_data, mime_type = load_frame_as_base64(frame_path)

    for attempt in range(MAX_RETRIES):
        try:
            response_text = call_vision_api(api_key, b64_data, mime_type, EXTRACTION_PROMPT)

            if not response_text:
                print(f"  WARN: Empty response for {frame['custom_id']}")
                return None

            parsed = extract_json_from_response(response_text)
            if parsed is None:
                print(f"  WARN: Could not parse JSON for {frame['custom_id']}")
                print(f"         Response: {response_text[:200]}...")
                return None

            return {
                "custom_id": frame["custom_id"],
                "video_id": frame["video_id"],
                "frame_name": frame["frame_name"],
                "data": parsed,
            }

        except urllib.error.HTTPError as e:
            body = ""
            try:
                body = e.read().decode("utf-8", errors="replace")
            except Exception:
                pass

            if e.code == 429:
                wait = RETRY_DELAY * (attempt + 2)
                print(f"  RATE LIMITED: waiting {wait}s (attempt {attempt+1}/{MAX_RETRIES})")
                time.sleep(wait)
            elif e.code >= 500:
                wait = RETRY_DELAY * (attempt + 1)
                print(f"  SERVER ERROR {e.code}: waiting {wait}s (attempt {attempt+1}/{MAX_RETRIES})")
                time.sleep(wait)
            else:
                print(f"  HTTP ERROR {e.code} on {frame['custom_id']}: {body[:200]}")
                if attempt == MAX_RETRIES - 1:
                    return None
                time.sleep(RETRY_DELAY)

        except Exception as e:
            print(f"  ERROR on {frame['custom_id']}: {e}")
            if attempt == MAX_RETRIES - 1:
                return None
            time.sleep(RETRY_DELAY)

    return None


def merge_results():
    """Merge all per-video result files into unified extraction."""
    if not RESULTS_DIR.exists():
        print("No results directory found.")
        return

    by_table = defaultdict(list)
    seen_keys = defaultdict(set)
    total_frames = 0
    null_frames = 0

    for result_file in sorted(RESULTS_DIR.glob("*.json")):
        try:
            results = json.loads(result_file.read_text())
        except Exception as e:
            print(f"  WARN: Could not read {result_file.name}: {e}")
            continue

        for result in results:
            total_frames += 1
            data = result.get("data", {})

            if isinstance(data, list):
                tables = data
            else:
                tables = [data]

            for table_data in tables:
                if not isinstance(table_data, dict):
                    continue
                table_name = table_data.get("table_name")
                if not table_name:
                    null_frames += 1
                    continue

                rows = table_data.get("rows", [])
                for row in rows:
                    key = row.get("id") or row.get("email") or json.dumps(row, sort_keys=True)
                    if key not in seen_keys[table_name]:
                        seen_keys[table_name].add(key)
                        by_table[table_name].append(row)

    merged = {
        "extraction_date": time.strftime("%Y-%m-%dT%H:%M:%SZ"),
        "model": OPENROUTER_MODEL if USE_OPENROUTER else GEMINI_MODEL,
        "total_frames_processed": total_frames,
        "non_table_frames": null_frames,
        "total_unique_rows": sum(len(rows) for rows in by_table.values()),
        "tables_found": sorted(by_table.keys()),
        "by_table": {
            table: {
                "row_count": len(rows),
                "columns": sorted(set(k for row in rows for k in row.keys())),
                "rows": rows,
            }
            for table, rows in sorted(by_table.items())
        },
    }

    with open(MERGED_OUTPUT, "w") as f:
        json.dump(merged, f, indent=2)

    print(f"\n{'='*60}")
    print(f"  MERGE COMPLETE")
    print(f"{'='*60}")
    print(f"  Frames processed : {total_frames}")
    print(f"  Non-table frames : {null_frames}")
    print(f"  Tables found     : {len(by_table)}")
    for table, rows in sorted(by_table.items()):
        print(f"    {table:30s} : {len(rows)} unique rows")
    print(f"  Total unique rows: {merged['total_unique_rows']}")
    print(f"  Output           : {MERGED_OUTPUT}")
    print(f"{'='*60}")

    return merged


def main():
    merge_only = "--merge-only" in sys.argv

    if merge_only:
        print("Merge-only mode: combining existing results...")
        merge_results()
        return

    api_key = OPENROUTER_KEY or GEMINI_KEY
    if not api_key:
        print("ERROR: Set OPENROUTER_API_KEY or GEMINI_API_KEY environment variable")
        print('  export OPENROUTER_API_KEY="sk-or-v1-..."')
        print('  or: $env:GEMINI_API_KEY = "AIza..."')
        sys.exit(1)

    backend = "OpenRouter" if USE_OPENROUTER else "Gemini Direct"
    model = OPENROUTER_MODEL if USE_OPENROUTER else GEMINI_MODEL
    print(f"Backend: {backend} ({model})")

    # Get frames
    all_frames = get_all_frames()
    print(f"Total frames found: {len(all_frames)}")

    # Load checkpoint
    processed = load_checkpoint()
    remaining = [f for f in all_frames if f["custom_id"] not in processed]
    print(f"Already processed: {len(processed)}")
    print(f"Remaining: {len(remaining)}")

    if not remaining:
        print("All frames already processed! Running merge...")
        merge_results()
        return

    est_minutes = len(remaining) * REQUEST_DELAY / 60
    print(f"\nEstimated time: ~{est_minutes:.0f} minutes ({REQUEST_DELAY:.1f}s per frame)")
    print(f"Rate limit: {RPM_LIMIT} RPM (free tier)")
    print(f"Model: {model}")
    cost_note = "~$0.15 via OpenRouter" if USE_OPENROUTER else "$0.00 (free tier)"
    print(f"Cost: {cost_note}")
    print()

    RESULTS_DIR.mkdir(parents=True, exist_ok=True)

    # Group by video
    by_video = defaultdict(list)
    for frame in remaining:
        by_video[frame["video_id"]].append(frame)

    total_processed = 0
    total_rows = 0
    errors = 0
    start_time = time.time()

    for video_id, video_frames in sorted(by_video.items()):
        print(f"\n--- Processing {video_id} ({len(video_frames)} frames) ---")

        video_results = []
        result_file = RESULTS_DIR / f"{video_id}.json"
        if result_file.exists():
            try:
                video_results = json.loads(result_file.read_text())
            except Exception:
                video_results = []

        for i, frame in enumerate(video_frames):
            if total_processed > 0:
                time.sleep(REQUEST_DELAY)

            elapsed = time.time() - start_time
            if total_processed > 0:
                rate = total_processed / elapsed * 60
                eta = (len(remaining) - total_processed) / rate if rate > 0 else 0
                print(f"  [{total_processed+1}/{len(remaining)}] {frame['frame_name']} "
                      f"({rate:.1f}/min, ETA {eta:.0f}min)", end="", flush=True)
            else:
                print(f"  [{total_processed+1}/{len(remaining)}] {frame['frame_name']}", end="", flush=True)

            result = process_frame(api_key, frame)

            if result:
                video_results.append(result)
                row_count = 0
                data = result["data"]
                if isinstance(data, list):
                    row_count = sum(len(t.get("rows", [])) for t in data if isinstance(t, dict))
                elif isinstance(data, dict):
                    row_count = len(data.get("rows", []))
                total_rows += row_count
                table_name = data.get("table_name", "?") if isinstance(data, dict) else "multi"
                print(f" -> {table_name}: {row_count} rows")
            else:
                errors += 1
                print(f" -> ERROR")

            processed.add(frame["custom_id"])
            total_processed += 1

            if total_processed % CHECKPOINT_EVERY == 0:
                save_checkpoint(processed)
                with open(result_file, "w") as f:
                    json.dump(video_results, f, indent=2)

        with open(result_file, "w") as f:
            json.dump(video_results, f, indent=2)

    save_checkpoint(processed)

    elapsed = time.time() - start_time
    print(f"\n{'='*60}")
    print(f"  EXTRACTION COMPLETE")
    print(f"{'='*60}")
    print(f"  Frames processed : {total_processed}")
    print(f"  Total rows found : {total_rows}")
    print(f"  Errors           : {errors}")
    print(f"  Time             : {elapsed/60:.1f} minutes")
    print(f"  Rate             : {total_processed/elapsed*60:.1f} frames/min")
    print(f"  Cost             : {cost_note}")
    print(f"{'='*60}")

    print("\nMerging results...")
    merge_results()


if __name__ == "__main__":
    main()
