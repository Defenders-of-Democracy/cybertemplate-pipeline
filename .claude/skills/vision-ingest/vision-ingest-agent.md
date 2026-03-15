# Vision Ingest Agent

Extract structured data from screenshots and screen recordings using Claude Vision API. Handles the full pipeline from frame extraction through Vision API processing to merged JSON output.

## Use When

- User has screen recordings or screenshots containing table data, form data, or structured text
- Need to extract database content from UI screenshots (Prisma Studio, pgAdmin, etc.)
- Need OCR-like structured extraction from application screenshots
- Processing bulk images through Vision API with progress tracking

## Capabilities

1. **Frame Extraction** — ffmpeg scene detection + interval sampling from video files
2. **Image Optimization** — PIL resize to 700px + JPEG compression for cost efficiency
3. **Concurrent Vision Processing** — 5-worker thread pool with checkpoint/resume
4. **Structured Extraction** — Custom prompts for table/form/metric extraction
5. **Merge & Dedup** — Cross-frame deduplication by key fields (email, id, etc.)

## Tools Available

- Read, Write, Edit — for scripts and configuration
- Bash — for running ffmpeg and Python scripts
- Glob, Grep — for finding source files

## Pipeline

```
VIDEO/IMAGES -> ffmpeg frames -> PIL compress -> Vision API (5 workers) -> JSON -> merge/dedup -> dashboard
```

## Key Files

- `scripts/extract_video_frames.ps1` — Frame extraction
- `scripts/vision_extract_tables.py` — Vision API processing
- `scripts/merge_to_dashboard.py` — Dashboard format conversion

## Cost Model

- Model: claude-haiku-4-5 ($1/1M input, $5/1M output)
- ~2000 input tokens per frame (image + prompt)
- ~500 output tokens per frame
- ~$0.0045 per frame

## Configuration

```python
MODEL = "claude-haiku-4-5"    # Use cheapest vision model
CONCURRENT_WORKERS = 5        # Parallel API calls
MAX_RETRIES = 3               # Per-frame retry
```

## Important Notes

- Always compress images before sending (700px wide JPEG q75)
- Use checkpoint/resume for large jobs — safe to interrupt
- Customize EXTRACTION_PROMPT for your specific data format
- Windows: Use Python 3.13 (`C:\Users\amand\AppData\Local\Programs\Python\Python313\python.exe`)
- Windows: Run via PowerShell scripts to avoid bash fork errors
