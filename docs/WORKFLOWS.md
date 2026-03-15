# Workflows & Script Reference

> Central documentation for all scripts, pipelines, and data ingestion flows.
> Updated: 2026-03-09

---

## Standard Ingestion Pipeline

Every data source follows the same 8-step pipeline. No exceptions.

```
AUDIT -> EXTRACT -> TRANSFORM -> DASHBOARD -> REPORT -> STAT -> ADMIN -> PUBLISH
```

| Step | What | Agent | Output |
|------|------|-------|--------|
| 1. AUDIT | Read-only inventory (file counts, sizes, types, hashes) | data-engineer | `scripts/audit_results/<source>_audit.json` |
| 2. EXTRACT | Run extraction scripts on raw data | data-engineer / ai-engineer | `scripts/audit_results/<source>_extracted.json` |
| 3. TRANSFORM | Dedup, normalize schemas, cross-reference manifest | data-engineer | `scripts/audit_results/<source>_transformed.json` |
| 4. DASHBOARD | Interactive HTML visualization (D3/vanilla) | fullstack-developer | `<source>.html` |
| 5. REPORT | Update investigation reports with findings | report-writer | `report.html`, knowledge-graph sections |
| 6. STAT | Anti-p-hacking statistical analysis (14-test battery) | data-scientist | `docs/<source>-stat-analysis.md` |
| 7. ADMIN | Add admin panel coverage for new features | admin-sync | `admin.html` + `api_server.py` |
| 8. PUBLISH | Pin to IPFS, Bitcoin timestamp, update registry | ipfs-publisher | `guardian_registry.json` |

### Reproducibility Requirements

Every ingestion session MUST:
1. **Log first** — Create FSL-NNN entry in `docs/forensic-script-log.md` BEFORE running any script
2. **Hash inputs** — Record SHA-256 of source files before processing
3. **Script everything** — All code in `scripts/`, no manual transformations
4. **Output JSON** — All intermediate results in `scripts/audit_results/`
5. **Dedup against existing** — Check `evidence_manifest.json` and existing extracted data
6. **Test with subset** — Run on 5-10 items before full batch
7. **Cost estimate** — For any API calls, print cost estimate before proceeding
8. **Git commit** — One commit per completed pipeline step

---

## Evidence Pipeline Scripts

### Core Scripts (always available)

| Script | Purpose | Inputs | Outputs |
|--------|---------|--------|---------|
| `scripts/ingest_rawdata.py` | Scan rawdata/ and create evidence-meta + archives | `rawdata/` | `evidence-meta/*.json`, `archives/` |
| `scripts/build_manifest.py` | Build evidence_manifest.json from evidence-meta | `evidence-meta/` | `evidence_manifest.json` |
| `scripts/api_server.py` | REST API for admin panel (port 8765) | — | HTTP endpoints |
| `scripts/normalize_csv.py` | Normalize CSV columns for viz/ | CSVs | `viz/normalized/*.csv` |
| `scripts/patch_browser.py` | Patch evidence browser HTML | — | Updated HTML |

### Ingestion Scripts (per data source)

| Script | Purpose | Inputs | Outputs |
|--------|---------|--------|---------|
| `scripts/rawdata_audit.ps1` | Directory audit (file counts, types, sizes) | `rawdata/` path | `scripts/audit_results/rawdata_audit_*.json` |
| `scripts/extract_metadata.ps1` | Consolidate metadata.json files | Data subdirectory | `scripts/audit_results/metadata_extract_*.json` |
| `scripts/extract_video_frames.ps1` | Extract frames from screen recordings using ffmpeg | Video files | `scripts/audit_results/frames/<video_id>/*.png` |
| `scripts/vision_extract_tables.py` | Claude Vision API batch extraction from video frames | PNG frames | `scripts/audit_results/vision_results/<video_id>.json` |
| `scripts/merge_to_dashboard.py` | Convert vision results to dashboard format | Vision JSON | TSV + JSON for dashboard import |

### Publishing Scripts

| Script | Purpose | Inputs | Outputs |
|--------|---------|--------|---------|
| `scripts/publish.sh` | Full deploy + release + IPFS publish | Site files | Release directory + IPFS CID |
| `scripts/ipfs_mirror.sh` | Periodic change detection + IPFS sync | Site files | Updated IPFS pins |
| `scripts/quick_pin.sh` | One-command IPFS pin | Site directory | `.ipfs-cid` file |
| `scripts/pin_to_pinata.sh` | Pin to Pinata remote service | CID | Pinata pin |
| `scripts/timestamp_evidence.sh` | OpenTimestamps proof creation | Evidence files | `timestamps/*.ots` |

### Infrastructure Scripts

| Script | Purpose |
|--------|---------|
| `scripts/bootstrap_vps.sh` | Hetzner VPS initial setup (Debian 12, Caddy, IPFS, PostgreSQL) |
| `scripts/download_screenrecordings.ps1` | Download screen recordings from ScreenPal |
| `scripts/download_and_upload_videos.ps1` | Download + upload to B2 storage |
| `scripts/fix_bash_fork.ps1` | Workarounds for Windows MSYS2/Cygwin fork errors |

---

## Video Frame Extraction Pipeline (Example-Target Screen Recordings)

This pipeline extracts database table data from 33 screen recordings of Prisma Studio.

### Step 1: Frame Extraction
```powershell
# Requires: ffmpeg
powershell -ExecutionPolicy Bypass -File scripts/extract_video_frames.ps1
```
- Uses scene detection (`select='gt(scene,0.08)'`) + interval sampling (1/3 fps)
- Deduplicates by file-size bucketing (within 5KB = likely same content)
- Output: `scripts/audit_results/frames/<video_id>/*.png`
- Result: 9,254 raw frames -> 1,266 unique frames

### Step 2: Vision Extraction
```powershell
# Requires: ANTHROPIC_API_KEY, Python 3.13, anthropic + Pillow packages
$env:ANTHROPIC_API_KEY = "sk-ant-..."
powershell -ExecutionPolicy Bypass -File scripts/run_vision_batch.ps1
```
- Sends frames to Claude Haiku Vision API via Batch API (50% cost savings)
- Compresses images: resize to 700px wide, JPEG quality 75
- Splits into ~30MB chunks to avoid HTTP upload timeout
- Supports `--resume` (poll existing batch) and `--results-only` modes
- Output: `scripts/audit_results/vision_results/<video_id>.json`

### Step 3: Merge & Dashboard
```powershell
python scripts/merge_to_dashboard.py
```
- Deduplicates extracted rows by email/id across all videos
- Normalizes roles (CLIENT/STAFF/ADMIN) and boolean fields
- Output: TSV for bulk paste + JSON for localStorage import

### Cost Estimate
```
Frames  : 1,266
Standard: ~$0.75
Batch   : ~$0.38 (50% off)
Est time: ~30 min
```

---

## Extraction Methods by Data Type

| Data Type | Tool | API Cost |
|-----------|------|----------|
| XLSX spreadsheets | `openpyxl` (Python) | $0 (local) |
| CSV files | `pandas` (Python) | $0 (local) |
| HTML archives (Hunchly) | `BeautifulSoup` (Python) | $0 (local) |
| Screen recording frames | Claude Vision Batch API | ~$0.38/1,266 frames |
| PDF documents | Claude PDF API or `pdfplumber` | ~$0.15/30 PDFs |
| Prometheus HTML pages | `BeautifulSoup` (Python) | $0 (local) |

---

## Batch API Usage Pattern

Use for any bulk work with 5+ items. 50% cost reduction, results within ~1 hour.

```python
from anthropic.types.message_create_params import MessageCreateParamsNonStreaming
from anthropic.types.messages.batch_create_params import Request

requests = [
    Request(
        custom_id=f"item-{i}",
        params=MessageCreateParamsNonStreaming(
            model="claude-haiku-4-5",
            max_tokens=2048,
            messages=[{"role": "user", "content": [...]}]
        )
    )
    for i in range(n)
]

batch = client.messages.batches.create(requests=requests)
# Poll: client.messages.batches.retrieve(batch.id)
# Results: client.messages.batches.results(batch.id)
```

**Cost estimate before submitting:**
```
Requests : {N} x avg ~{K}K tokens = ~{total}K input tokens
Standard : ~${std:.2f}  ->  Batch (50% off): ~${batch:.2f}
Savings  : ~${savings:.2f}
```

---

## Windows-Specific Notes

### Python
- Use Python 3.13: `C:\Users\amand\AppData\Local\Programs\Python\Python313\python.exe`
- Python 3.14 has DLL path conflicts with 3.13 — avoid it

### Bash Fork Errors
Windows MSYS2/Cygwin has persistent `cygheap read copy failed` errors. Workaround:
- Write all operations as `.ps1` files
- Execute via `powershell -ExecutionPolicy Bypass -File script.ps1`
- See `scripts/fix_bash_fork.ps1` for other mitigation strategies

### ffmpeg
- Path: `C:\Users\amand\AppData\Local\Microsoft\WinGet\Packages\yt-dlp.FFmpeg_Microsoft.Winget.Source_8wekyb3d8bbwe\ffmpeg-N-123074-g4e32fb4c2a-win64-gpl\bin\ffmpeg.exe`
