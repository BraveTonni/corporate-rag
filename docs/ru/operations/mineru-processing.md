[English](../../en/operations/mineru-processing.md) | Русский

# MinerU: статус и передача работы

> Операционный handoff. Обновлено по состоянию `_run_report.json`
> (`updated_at = 2026-12-11T11:37:01+1200`).

## Текущий статус

- Обработано документов: **27 из 58**.
- Осталось: **31**; все они — сканы PDF без текстового слоя.
- Все 27 готовых документов прошли через `flash`; результат лежит в
  `backend/knowledge/processed/<slug>/mineru/`
  (`markdown.md`, `structured_content.json`, `middle_json.json`, `images/`).
- Оставшиеся 31 документ требуют OCR (`standard` tier), поэтому `flash` их не
  обработает. Прошлая попытка `standard/vulkan` не дала документов и застряла
  на тестах моделей; активных процессов MinerU/Python/VLM сейчас нет.
- Последний отчёт: `backend/knowledge/processed/_run_report.json` (файл
  игнорируется git, но сохраняется на диске).

## Инструменты и пути

MinerU установлен вне репозитория и не входит в `backend/.venv`:

```text
C:\Users\user\AppData\Local\mineru-venv\Scripts\mineru-kit.exe
C:\Users\user\AppData\Local\mineru-venv\Scripts\python.exe
C:\Users\user\AppData\Local\mineru-run\home
C:\Users\user\AppData\Local\mineru-run\models
C:\Users\user\AppData\Local\mineru-run\logs
C:\Users\user\AppData\Local\mineru-run\out
```

- Версия MinerU: `4.4.4`, источник моделей: `MINERU_MODEL_SOURCE=modelscope`.
- Копия batch-runner: `backend/scripts/mineru_batch.py` (оригинал:
  `C:\Users\user\AppData\Local\mineru-run\runner.py`).
- Список оставшихся файлов: `backend/scripts/mineru_pending.txt`.
- Исходники: `backend/knowledge/external/`.
- Результаты и отчёт: `backend/knowledge/processed/`.

## Как продолжить

Из корня репозитория (не запускать `--force`, уже готовые документы будут
пропущены):

```powershell
$py = Join-Path $env:LOCALAPPDATA "mineru-venv\Scripts\python.exe"
$runner = "backend\scripts\mineru_batch.py"
$pending = "backend\scripts\mineru_pending.txt"
& $py $runner --list $pending --tier standard --workers 1 --timeout 7200 --label scanned
```

`standard` требует GPU/OCR и может быть медленным на CPU. На текущей машине
RTX 3050 Laptop (4 GiB); если `standard` падает по памяти — запускать по одному
документу через `--files "имя файла.pdf"`.

Проверка прогресса:

```powershell
Get-Content backend\knowledge\processed\_run_report.json -Raw | ConvertFrom-Json |
  Select-Object -ExpandProperty documents | Select-Object -Last 5
```

## Оставшиеся документы (31)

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

## Что не сделано после MinerU

- Результаты 27 документов ещё **не загружены в БД backend** (нет чанков и
  BM25-индекса). Нужен offline-ingest `structured_content.json`/`markdown.md`
  через `app/knowledge/parser.py`, `chunking.py` и репозиторий.
- Не определено распределение документов по `enterprise_id`; без него
  загружать в БД нельзя, иначе нарушится изоляция предприятий.
- S3-зеркалирование результатов MinerU для этих документов не выполнялось.
- MinerU в Docker-образе (`--profile mineru`) не проверялся; использовалась
  локальная установка.
