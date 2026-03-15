# Database Reconstruction Workflow

Reconstruct database tables from Example-Target Prisma Studio screen recordings.
End-to-end pipeline: frames → vision extraction → merge → dashboard.

## Prerequisites
- Deduplicated frames in `scripts/audit_results/frames/` (or worktree fallback)
- API key: `OPENROUTER_API_KEY` or `GEMINI_API_KEY` env var set
- Python 3.x with Pillow (`pip install Pillow`)

## Pipeline Steps

### Phase 1: Frame Audit
Check what frames are available and what's already been processed.

```
python -c "
import json, os
from pathlib import Path

frames_dir = Path('scripts/audit_results/frames')
if not frames_dir.exists():
    frames_dir = Path('.claude/worktrees/nostalgic-feynman/scripts/audit_results/frames')

total = sum(1 for _ in frames_dir.rglob('*.png'))
checkpoint = Path('scripts/audit_results/gemini_checkpoint.json')
processed = len(json.loads(checkpoint.read_text())['processed']) if checkpoint.exists() else 0

print(f'Total frames: {total}')
print(f'Processed:    {processed}')
print(f'Remaining:    {total - processed}')
"
```

### Phase 2: Run Extraction (if needed)
Only run if Phase 1 shows remaining frames > 0.

```bash
cd scripts
python gemini_extract_tables.py
```

Options:
- `--merge-only` — skip API calls, just re-merge existing result JSONs
- Checkpoint auto-resumes from last processed frame
- Rate limited to 10 RPM (adjustable in script)

### Phase 3: Merge Results
If extraction ran incrementally, re-merge to get complete output:

```bash
cd scripts
python gemini_extract_tables.py --merge-only
```

Output: `scripts/audit_results/gemini_merged_extraction.json`

### Phase 4: Validate
Check the merged extraction for completeness and quality:

```
python -c "
import json
d = json.load(open('scripts/audit_results/gemini_merged_extraction.json'))
print(f'Tables: {len(d[\"tables_found\"])}')
print(f'Rows:   {d[\"total_unique_rows\"]}')
print(f'Frames: {d[\"total_frames_processed\"]}')
for t, info in sorted(d['by_table'].items(), key=lambda x: -x[1]['row_count'])[:10]:
    print(f'  {t:30s} {info[\"row_count\"]:>5d} rows')
"
```

### Phase 5: Dashboard
Open `database-reconstruction.html` in browser. It auto-loads the merged extraction JSON.

Key tabs:
- **Overview** — summary stats, table distribution
- **Schema Browser** — all 36 tables with column inventory
- **Admin Accounts** — User table analysis (batch-creation patterns)
- **VM Infrastructure** — ProxMox VM inventory
- **Activity Log** — operational history
- **Credentials** — API keys, SSH keys, OAuth
- **Table Explorer** — browse any table with search/filter/export

### Phase 6: Export
Each tab has CSV export buttons. Use the Table Explorer for ad-hoc exports.

## Naming Convention for Outputs

All pipeline outputs go in `scripts/audit_results/` with this naming:

```
{source}_{phase}_{descriptor}.json

Examples:
  gemini_merged_extraction.json     — Gemini vision extraction (merged)
  gemini_checkpoint.json            — Gemini processing checkpoint
  gemini_results/{videoId}.json     — Per-video raw extraction results
  vision_merged_extraction.json     — Claude Vision extraction (merged)
  vision_checkpoint.json            — Claude Vision checkpoint
  cleaned_tabular.json              — Phase 3 cleaned tabular data
  transformed_evidence.json         — Phase 4 transformed evidence
  pipeline_log.json                 — Full pipeline audit log
  evidence_tiers/                   — Curated evidence tiers (T1-T4)
```

## Troubleshooting

- **No frames found**: Check `.claude/worktrees/nostalgic-feynman/scripts/audit_results/frames/`
- **API errors**: Verify `OPENROUTER_API_KEY` or `GEMINI_API_KEY` is set
- **Incomplete merge**: Run `--merge-only` to re-aggregate
- **Dashboard blank**: Ensure `gemini_merged_extraction.json` path is correct relative to HTML
