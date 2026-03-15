---
name: vision-ingest
description: Full pipeline for extracting structured data from screen recordings or screenshot directories. Use when the user invokes /vision-ingest or asks to process video frames, deduplicate screenshots, compress images, extract data via Vision API, or prepare frames for batch processing. Covers the entire flow from raw video to structured JSON — ffmpeg extraction, perceptual hash dedup (dHash), resize/compress to JPEG, Vision API processing, merge & dedup results. Steps 1-3 are free and local.
---

# Vision Ingest Pipeline: Extract → Dedup → Compress → Process → Merge

Full local-first pipeline to go from raw screen recordings or screenshot directories to structured JSON data. Steps 1-3 are completely free and local. Step 4 uses Vision API (paid) or free alternatives.

## When to Use

- Processing screen recordings into structured data (Prisma Studio, pgAdmin, dashboards)
- Deduplicating a directory of screenshots before expensive API processing
- Extracting table data, form data, or metrics from application screenshots
- Any workflow: video/images → structured JSON

## Full Pipeline

```
RAW VIDEO / SCREENSHOTS
    ↓ Step 1: EXTRACT (ffmpeg)
FRAMES (PNG, full resolution)
    ↓ Step 2: DEDUP (dHash perceptual hashing)
UNIQUE FRAMES (duplicates moved to _duplicates/)
    ↓ Step 3: COMPRESS (PIL resize + JPEG)
COMPRESSED FRAMES (700px wide, JPEG q75)
    ↓ Step 4: PROCESS (Vision API or free alternative)
STRUCTURED JSON (per-frame extractions)
    ↓ Step 5: MERGE & DEDUP
FINAL OUTPUT (merged, deduplicated JSON)
```

---

## Step 1: Extract Frames from Video

Requires: `ffmpeg`

```powershell
# Extract key frames using scene detection + interval sampling
$videos = Get-ChildItem -Path $InputDir -Filter "*.mp4"
foreach ($video in $videos) {
    $videoId = $video.BaseName
    $outDir = Join-Path $OutputDir $videoId
    New-Item -ItemType Directory -Force -Path $outDir | Out-Null

    # Scene detection (captures tab switches, scrolls, popups)
    & ffmpeg -i $video.FullName -vf "select='gt(scene,0.08)'" -vsync vfr "$outDir/scene_%04d.png" -y

    # Interval sampling every 3 seconds (catches slow scrolls)
    & ffmpeg -i $video.FullName -vf "fps=1/3" "$outDir/interval_%04d.png" -y
}
```

**Key parameters:**
| Parameter | Value | Why |
|-----------|-------|-----|
| Scene threshold | 0.08 | Low threshold for screen recordings (UI changes are subtle) |
| Interval | 1/3 fps | One frame every 3 seconds catches slow scrolling |
| Format | PNG | Lossless extraction before compression step |

---

## Step 2: Deduplicate (Local, Free)

Uses perceptual hashing (dHash) — no API calls needed. Typically removes 40-70% of frames.

```python
from PIL import Image
from pathlib import Path
from collections import defaultdict
import json, shutil, time

HASH_SIZE = 8           # 64-bit hash
HAMMING_THRESHOLD = 5   # Max bit diff for "duplicate" (0=exact, 5=moderate, 10=aggressive)

def dhash(image_path, hash_size=HASH_SIZE):
    """Compute 64-bit perceptual difference hash."""
    img = Image.open(image_path).convert("L")  # grayscale
    img = img.resize((hash_size + 1, hash_size), Image.LANCZOS)
    pixels = list(img.getdata())
    hash_val = 0
    for row in range(hash_size):
        for col in range(hash_size):
            offset = row * (hash_size + 1) + col
            bit = 1 if pixels[offset] < pixels[offset + 1] else 0
            hash_val = (hash_val << 1) | bit
    return hash_val

def hamming_distance(h1, h2):
    return bin(h1 ^ h2).count("1")

def dedup_directory(frames_dir, threshold=HAMMING_THRESHOLD, apply=False):
    """Scan directory, find duplicates, optionally move them."""
    frames = []
    for img_file in sorted(Path(frames_dir).rglob("*.png")):
        frames.append({
            "path": img_file,
            "hash": dhash(img_file),
            "size": img_file.stat().st_size,
            "group": img_file.parent.name,
        })

    # Group by exact hash, then check near-matches
    hash_buckets = defaultdict(list)
    for f in frames:
        if f["hash"] is not None:
            hash_buckets[f["hash"]].append(f)

    to_remove = []
    for h, group in hash_buckets.items():
        if len(group) > 1:
            sorted_group = sorted(group, key=lambda f: f["size"], reverse=True)
            to_remove.extend(sorted_group[1:])

    # Near-duplicate check within same subdirectory
    by_group = defaultdict(list)
    for f in frames:
        by_group[f["group"]].append(f)

    used = set()
    for group_name, group_frames in by_group.items():
        for i, fa in enumerate(group_frames):
            if id(fa) in used: continue
            for j, fb in enumerate(group_frames[i+1:], i+1):
                if id(fb) in used: continue
                if fa["hash"] and fb["hash"] and hamming_distance(fa["hash"], fb["hash"]) <= threshold:
                    smaller = fb if fb["size"] <= fa["size"] else fa
                    if smaller not in to_remove:
                        to_remove.append(smaller)
                        used.add(id(smaller))

    unique_count = len(frames) - len(to_remove)
    print(f"Original: {len(frames)} | Duplicates: {len(to_remove)} | Unique: {unique_count} | Reduction: {len(to_remove)/len(frames)*100:.0f}%")

    if apply:
        for f in to_remove:
            dup_dir = f["path"].parent / "_duplicates"
            dup_dir.mkdir(exist_ok=True)
            shutil.move(str(f["path"]), str(dup_dir / f["path"].name))
        print(f"Moved {len(to_remove)} duplicates to _duplicates/ subfolders")

    return unique_count, to_remove
```

**Typical reductions:**
| Source type | Reduction |
|-------------|-----------|
| Screen recordings (DB browsers) | 50-70% |
| Scrolling page captures | 40-60% |
| Dashboard screenshots | 30-50% |
| Mixed UI recordings | 45-65% |

---

## Step 3: Compress & Normalize

Resize and convert to JPEG for API processing (reduces upload size ~4x, no quality loss for text extraction).

```python
from PIL import Image
from pathlib import Path
from io import BytesIO
import base64

def compress_frame(image_path, max_width=700, jpeg_quality=75):
    """Resize and compress to JPEG. Returns (base64_data, media_type, compressed_size)."""
    img = Image.open(image_path)
    if img.width > max_width:
        ratio = max_width / img.width
        img = img.resize((max_width, int(img.height * ratio)), Image.LANCZOS)
    buf = BytesIO()
    img.convert("RGB").save(buf, format="JPEG", quality=jpeg_quality)
    data = buf.getvalue()
    b64 = base64.standard_b64encode(data).decode("utf-8")
    return b64, "image/jpeg", len(data)

def compress_directory(frames_dir, output_dir=None, max_width=700, quality=75):
    """Compress all PNGs in directory to JPEGs."""
    frames_dir = Path(frames_dir)
    if output_dir:
        out = Path(output_dir)
        out.mkdir(parents=True, exist_ok=True)

    total_original = 0
    total_compressed = 0

    for png in sorted(frames_dir.rglob("*.png")):
        if "_duplicates" in str(png):
            continue

        img = Image.open(png)
        if img.width > max_width:
            ratio = max_width / img.width
            img = img.resize((max_width, int(img.height * ratio)), Image.LANCZOS)

        if output_dir:
            jpg_path = out / png.relative_to(frames_dir).with_suffix(".jpg")
            jpg_path.parent.mkdir(parents=True, exist_ok=True)
            img.convert("RGB").save(str(jpg_path), format="JPEG", quality=quality)
            total_compressed += jpg_path.stat().st_size

        total_original += png.stat().st_size

    ratio = total_compressed / total_original * 100 if total_original else 0
    print(f"Compressed: {total_original/1024/1024:.1f}MB → {total_compressed/1024/1024:.1f}MB ({ratio:.0f}%)")
```

**Compression settings:**
| Setting | Value | Rationale |
|---------|-------|-----------|
| Max width | 700px | Vision APIs read text fine at this size |
| JPEG quality | 75 | Good tradeoff — text stays crisp, file ~4x smaller |
| Color mode | RGB | Required for JPEG (converts from RGBA if needed) |

---

## Step 4: Process — Vision API Options

### Option A: Claude Vision API (Paid — Best Accuracy)

```python
import anthropic

client = anthropic.Anthropic()

response = client.messages.create(
    model="claude-haiku-4-5",
    max_tokens=2048,
    messages=[{
        "role": "user",
        "content": [
            {"type": "image", "source": {"type": "base64", "media_type": "image/jpeg", "data": b64_data}},
            {"type": "text", "text": EXTRACTION_PROMPT},
        ],
    }],
)
```

| Frames | Model | Est. Cost | Batch (50% off) |
|--------|-------|-----------|-----------------|
| 100 | Haiku | ~$0.45 | ~$0.23 |
| 500 | Haiku | ~$2.25 | ~$1.13 |
| 1,000 | Haiku | ~$4.50 | ~$2.25 |

### Option B: Free Local — Ollama + LLaVA (Best Free Option)

```bash
# Install Ollama: https://ollama.com
ollama pull llava:13b   # or llava:7b for faster/less VRAM
```

```python
import ollama, base64, json

def extract_with_ollama(image_path, prompt, model="llava:13b"):
    with open(image_path, "rb") as f:
        img_b64 = base64.b64encode(f.read()).decode()
    response = ollama.chat(model=model, messages=[{
        "role": "user",
        "content": prompt,
        "images": [img_b64],
    }])
    return response["message"]["content"]
```

| Model | VRAM | Speed | Quality |
|-------|------|-------|---------|
| llava:7b | ~5GB | ~3s/frame | Good for simple tables |
| llava:13b | ~8GB | ~6s/frame | Good for complex tables |
| llava:34b | ~20GB | ~15s/frame | Best free option |

### Option C: Free Cloud — Google Gemini Flash

```python
import google.generativeai as genai
from PIL import Image

genai.configure(api_key="your-free-api-key")  # Free tier: 15 RPM, 1M tokens/day
model = genai.GenerativeModel("gemini-2.0-flash")

img = Image.open(image_path)
response = model.generate_content([EXTRACTION_PROMPT, img])
```

Free tier limits: 15 requests/minute, 1,500 requests/day, 1M tokens/day.

### Option D: Free Cloud — OpenRouter Free Models

```python
import openai  # openai-compatible

client = openai.OpenAI(
    base_url="https://openrouter.ai/api/v1",
    api_key="your-openrouter-key",  # Free tier available
)

response = client.chat.completions.create(
    model="google/gemini-2.0-flash-exp:free",  # or meta-llama/llama-4-scout:free
    messages=[{
        "role": "user",
        "content": [
            {"type": "image_url", "image_url": {"url": f"data:image/jpeg;base64,{b64_data}"}},
            {"type": "text", "text": EXTRACTION_PROMPT},
        ],
    }],
)
```

---

## Step 5: Merge & Deduplicate Results

```python
import json
from collections import defaultdict

def merge_extractions(results_dir):
    """Merge per-frame JSON results into unified dataset."""
    by_table = defaultdict(list)
    seen_keys = defaultdict(set)

    for result_file in sorted(Path(results_dir).glob("*.json")):
        data = json.loads(result_file.read_text())
        table = data.get("table_name", "unknown")
        for row in data.get("rows", []):
            # Deduplicate by id or email
            key = row.get("id") or row.get("email") or json.dumps(row, sort_keys=True)
            if key not in seen_keys[table]:
                seen_keys[table].add(key)
                by_table[table].append(row)

    merged = {
        "total_unique_rows": sum(len(rows) for rows in by_table.values()),
        "by_table": dict(by_table),
    }
    return merged
```

---

## Required Output Format

Every Vision API call (regardless of provider) must produce this JSON structure:

```json
{
  "table_name": "User",
  "columns_visible": ["id", "name", "email", "role", "createdAt"],
  "rows": [
    {"id": "abc123", "name": "John Doe", "email": "john@example.com", "role": "CLIENT", "createdAt": "2025-02-18"},
    {"id": "def456", "name": "Jane Smith", "email": "jane@example.com", "role": "ADMIN", "createdAt": "2025-02-19"}
  ],
  "total_rows_indicated": 269,
  "rows_visible": 25,
  "notes": "showing rows 1-25 of 269, scrolled to top",
  "tab_or_popup": "main_table",
  "scroll_position": "top"
}
```

**Fields:**
| Field | Required | Description |
|-------|----------|-------------|
| table_name | Yes | Database table name shown in UI (e.g., "User", "OAuthAccount") |
| columns_visible | Yes | Column headers visible in the screenshot |
| rows | Yes | Array of row objects with column:value pairs |
| total_rows_indicated | No | Total row count if shown (e.g., "269 records") |
| rows_visible | No | How many rows are visible in this frame |
| notes | No | Pagination info, filters active, scroll position |
| tab_or_popup | No | Which tab/popup/view is shown |
| scroll_position | No | Approximate scroll position (top/middle/bottom) |

---

## Extraction Prompt Template

Use this prompt (or adapt it) for any Vision API provider:

```
You are extracting structured data from a screenshot of a database management UI (Prisma Studio).

Look at the image and extract:
1. The table name (shown in tab or header)
2. All visible column headers
3. Every visible data row as a JSON object
4. Any row count or pagination info

Return ONLY valid JSON matching this schema:
{
  "table_name": "string",
  "columns_visible": ["col1", "col2"],
  "rows": [{"col1": "val1", "col2": "val2"}],
  "total_rows_indicated": number_or_null,
  "rows_visible": number,
  "notes": "string"
}

Known table names: User, OAuthAccount, ProxMoxVM, ApiKey, Author, Session, Account,
VerificationToken, AdminAction, AuditLog, SystemConfig, Permission, Role, Team,
Invitation, Notification, ActivityLog, ErrorLog.

Be precise with emails, UUIDs, dates, and enum values. If text is partially cut off,
include what's visible with a trailing "..." to indicate truncation.
```

---

## Backup / Upload

### Backup to B2 via restic

```powershell
# Requires: restic, B2 credentials in .env.restic
$env:B2_ACCOUNT_ID = "your-key-id"
$env:B2_ACCOUNT_KEY = "your-app-key"
$env:RESTIC_REPOSITORY = "b2:your-bucket"
$env:RESTIC_PASSWORD = "your-password"

restic backup $FramesDir --tag "frames" --tag (Get-Date -Format "yyyy-MM-dd") --verbose
```

---

## Cost Estimation

Always estimate before running Vision extraction:

```python
def estimate_vision_cost(n_frames, model="claude-haiku-4-5"):
    pricing = {"claude-haiku-4-5": {"in": 1.00, "out": 5.00}}  # per 1M tokens
    avg_in, avg_out = 2000, 500  # tokens per frame
    p = pricing[model]
    standard = (n_frames * avg_in / 1e6) * p["in"] + (n_frames * avg_out / 1e6) * p["out"]
    batch = standard * 0.50
    print(f"Frames: {n_frames}")
    print(f"Standard: ${standard:.2f} | Batch (50% off): ${batch:.2f}")
    return standard, batch
```

---

## Dependencies

- **ffmpeg** — frame extraction (Step 1)
- **PIL/Pillow** — dedup + compress (Steps 2-3), `pip install Pillow`
- **restic** — B2 backup (optional)
- **anthropic** — Claude Vision API (Step 4a), `pip install anthropic`
- **ollama** — local LLaVA (Step 4b), `pip install ollama` + install Ollama app
- **google-generativeai** — Gemini free tier (Step 4c), `pip install google-generativeai`

Steps 1-3 are completely free and local. Step 4 has free options (Ollama, Gemini free tier).

---

## Quick Reference

```
/vision-ingest                 # Full pipeline overview
/vision-ingest --extract       # Step 1: extract frames from videos
/vision-ingest --dedup         # Step 2: deduplicate frames (dHash)
/vision-ingest --compress      # Step 3: compress/normalize frames
/vision-ingest --process       # Step 4: run Vision API extraction
/vision-ingest --merge         # Step 5: merge & dedup results
```
