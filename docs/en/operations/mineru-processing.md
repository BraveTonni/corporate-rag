English | [Русский](../../ru/operations/mineru-processing.md)

# MinerU: status and work handoff

> Operational handoff. Updated per the state of `_run_report.json`
> (`updated_at = 2026-12-11T11:37:01+1200`).

## Current status

- Processed documents: **27 of 58**.
- Remaining: **31**; all of them are PDF scans without a text layer.
- All 27 finished documents went through `flash`; the result lies in
  `backend/knowledge/processed/<slug>/mineru/`
  (`markdown.md`, `structured_content.json`, `middle_json.json`, `images/`).
- The remaining 31 documents need OCR (`standard` tier), so `flash` will not
  process them. The previous `standard/vulkan` attempt produced no documents
  and got stuck on model tests; there are no active MinerU/Python/VLM processes
  now.
- Latest report: `backend/knowledge/processed/_run_report.json` (the file is
  git-ignored but kept on disk).

## Tools and paths

MinerU is installed outside the repository and is not part of
`backend/.venv`:

```text
C:\Users\user\AppData\Local\mineru-venv\Scripts\mineru-kit.exe
C:\Users\user\AppData\Local\mineru-venv\Scripts\python.exe
C:\Users\user\AppData\Local\mineru-run\home
C:\Users\user\AppData\Local\mineru-run\models
C:\Users\user\AppData\Local\mineru-run\logs
C:\Users\user\AppData\Local\mineru-run\out
```

- MinerU version: `4.4.4`, model source: `MINERU_MODEL_SOURCE=modelscope`.
- A copy of the batch runner: `backend/scripts/mineru_batch.py` (original:
  `C:\Users\user\AppData\Local\mineru-run\runner.py`).
- The list of remaining files: `backend/scripts/mineru_pending.txt`.
- Sources: `backend/knowledge/external/`.
- Results and the report: `backend/knowledge/processed/`.

## How to continue

From the repo root (do not run `--force`; already-finished documents will be
skipped):

```powershell
$py = Join-Path $env:LOCALAPPDATA "mineru-venv\Scripts\python.exe"
$runner = "backend\scripts\mineru_batch.py"
$pending = "backend\scripts\mineru_pending.txt"
& $py $runner --list $pending --tier standard --workers 1 --timeout 7200 --label scanned
```

`standard` requires GPU/OCR and can be slow on CPU. On the current machine,
RTX 3050 Laptop (4 GiB); if `standard` fails on memory — process one document
at a time via `--files "filename.pdf"`.

Checking progress:

```powershell
Get-Content backend\knowledge\processed\_run_report.json -Raw | ConvertFrom-Json |
  Select-Object -ExpandProperty documents | Select-Object -Last 5
```

## Remaining documents (31)

1. `SCAN_202406070000_116681С-А_001.pdf`
2. `SCAN_202407080000_127313ПО_001.pdf`
3. `SCAN_202407290000_128896МО_001.pdf`
4. `SCAN_202408060000_129206С-А_001.pdf`
5. `SCAN_202408090000_129381ПО_001.pdf`
6. `SCAN_202408090000_129383МО_001.pdf`
7. `SCAN_202408130000_130413С-А_001.pdf`
8. `SCAN_202408280000_280824_001.pdf`
9. `SCAN_202411140000_137692ПО_006.pdf`
10. `SCAN_202411200000_18-1124_001.pdf`
11. `SCAN_202412030000_138252ПО_001.pdf`
12. `SCAN_202412030000_138254МО_009.pdf`
13. `SCAN_202412050000_138346ПО_001.pdf`
14. `SCAN_202412050000_138348МО_001.pdf`
15. `SCAN_202412110000_138616ПО_001.pdf`
16. `SCAN_202412110000_138618МО_001.pdf`
17. `SCAN_202412120000_138638ПО_001.pdf`
18. `SCAN_202412120000_138640МО_008.pdf`
19. `SCAN_202412120000_138642С-А_001.pdf`
20. `Дог_201903130000_19-471_021.pdf`
21. `Дог_202108010000_1.1293_005.pdf`
22. `Дог_202406070000_116657МО_009.pdf`
23. `Дог_202406070000_116663ПО_006.pdf`
24. `Дог_202407080000_127315МО_008.pdf`
25. `Дог_202408090000_129359ПО_004.pdf`
26. `Дог_202408090000_129361МО_006.pdf`
27. `Дог_202411010000_4115С-А-_009.pdf`
28. `Дог_202411010000_4115С-А-_010.pdf`
29. `Дог_202411130000_137673С-А_011.pdf`
30. `Дог_202411140000_137694МО_009.pdf`
31. `Дог_202412030000_138254МО_006.pdf`

## What is not done after MinerU

- The results of the 27 documents have **not been loaded into the backend DB**
  (no chunks or BM25 index). An offline ingest of
  `structured_content.json`/`markdown.md` via `app/knowledge/parser.py`,
  `chunking.py` and the repository is needed.
- The distribution of documents across `enterprise_id` is not defined; without
  it, loading into the DB is not possible, otherwise enterprise isolation
  breaks.
- S3 mirroring of the MinerU results for these documents was not done.
- MinerU in the Docker image (`--profile mineru`) was not verified; a local
  installation was used.
