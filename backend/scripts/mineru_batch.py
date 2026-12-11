"""MinerU batch runner for hackaton knowledge base.

Processes documents from knowledge/external with the locally installed
MinerU 4.4.4 (``mineru-kit parse --format zip``), extracts result ZIPs into
``knowledge/processed/<slug>/mineru/`` and maintains a run report.

Runs outside the repository: only writes generated artifacts into
``knowledge/processed`` and temp/log files under the local mineru-run dir.
"""

from __future__ import annotations

import argparse
import concurrent.futures
import json
import os
import re
import subprocess
import sys
import time
import zipfile
from pathlib import Path

BACKEND = Path(r"C:\Users\user\Desktop\Code\hackaton\backend")
EXTERNAL = BACKEND / "knowledge" / "external"
PROCESSED = BACKEND / "knowledge" / "processed"
RUN_DIR = Path(r"C:\Users\user\AppData\Local\mineru-run")
KIT = Path(r"C:\Users\user\AppData\Local\mineru-venv\Scripts\mineru-kit.exe")
REPORT = PROCESSED / "_run_report.json"
DOC_EXT = {".pdf", ".docx", ".xlsx", ".xls", ".doc", ".pptx", ".ppt"}


def slugify(name: str) -> str:
    """Build a filesystem-safe human-readable slug from a file stem."""
    stem = Path(name).stem
    slug = re.sub(r'[<>:"/\\|?*\x00-\x1f]', "_", stem)
    slug = re.sub(r"\s+", "_", slug.strip())
    slug = re.sub(r"_{2,}", "_", slug).strip("._")
    return slug or "document"


def load_report() -> dict:
    if REPORT.exists():
        try:
            return json.loads(REPORT.read_text(encoding="utf-8"))
        except Exception:
            return {}
    return {}


def save_report(report: dict) -> None:
    report.setdefault("documents", {})
    tmp = REPORT.with_suffix(".tmp")
    tmp.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    tmp.replace(REPORT)


def extract_zip_safely(zip_path: Path, target: Path) -> list[str]:
    """Extract a MinerU ZIP, rejecting path traversal; flatten single root dir."""
    target.mkdir(parents=True, exist_ok=True)
    target_res = target.resolve()
    names: list[str] = []
    with zipfile.ZipFile(zip_path) as zf:
        members = [m for m in zf.infolist() if not m.is_dir()]
        if not members:
            raise RuntimeError("empty zip")
        roots = {m.filename.split("/", 1)[0] for m in members}
        strip_prefix = ""
        if len(roots) == 1:
            root = next(iter(roots))
            if all("/" in m.filename for m in members) and root not in {"images"}:
                strip_prefix = root + "/"
        for m in members:
            name = m.filename
            if strip_prefix and name.startswith(strip_prefix):
                name = name[len(strip_prefix) :]
            dest = (target / name).resolve()
            if dest != target_res and target_res not in dest.parents:
                raise RuntimeError(f"path traversal in zip: {m.filename}")
            dest.parent.mkdir(parents=True, exist_ok=True)
            with zf.open(m) as src, open(dest, "wb") as out:
                out.write(src.read())
            names.append(name)
    return names


def text_stats(out_dir: Path) -> dict:
    """Collect lightweight output statistics for the report."""
    stats: dict = {}
    md = out_dir / "markdown.md"
    if md.exists():
        text = md.read_text(encoding="utf-8", errors="replace")
        stats["markdown_chars"] = len(text)
        stats["cyrillic_chars"] = sum(1 for ch in text if "\u0400" <= ch <= "\u04ff")
    for fname in ("structured_content.json", "content_list.json", "middle_json.json"):
        f = out_dir / fname
        if f.exists():
            stats[fname] = f.stat().st_size
    return stats


def process_one(
    entry: dict,
    tier: str,
    timeout: int,
    force: bool,
    env_extra: dict | None = None,
    pages: str | None = None,
) -> dict:
    src = Path(entry["source"])
    slug = entry["slug"]
    doc_dir = PROCESSED / slug
    out_dir = doc_dir / "mineru"
    log_path = RUN_DIR / "logs" / f"{slug}.log"
    zip_path = RUN_DIR / "zips" / f"{slug}.zip"
    log_path.parent.mkdir(parents=True, exist_ok=True)
    zip_path.parent.mkdir(parents=True, exist_ok=True)

    result = {
        "source": src.name,
        "source_rel": str(src.relative_to(EXTERNAL)),
        "slug": slug,
        "tier": tier,
        "status": "pending",
        "elapsed_s": None,
        "exit_code": None,
        "log": str(log_path),
        "error": None,
    }

    if (
        not force
        and (out_dir / "markdown.md").exists()
        and (out_dir / "structured_content.json").exists()
    ):
        result["status"] = "skipped_done"
        result["outputs"] = text_stats(out_dir)
        return result

    env = dict(os.environ)
    env.update(
        {
            "MINERU_HOME": r"C:\Users\user\AppData\Local\mineru-run\home",
            "MINERU_MODEL_SOURCE": "modelscope",
            "MINERU_UPDATE_CHECK_ENABLED": "false",
            "PYTHONIOENCODING": "utf-8",
        }
    )
    if env_extra:
        env.update(env_extra)
    cmd = [
        str(KIT),
        "parse",
        str(src),
        "-o",
        str(zip_path),
        "--format",
        "zip",
        "--tier",
        tier,
    ]
    if pages:
        cmd += ["--pages", pages]
    started = time.time()
    try:
        with open(log_path, "w", encoding="utf-8", errors="replace") as log:
            proc = subprocess.run(
                cmd,
                stdout=log,
                stderr=subprocess.STDOUT,
                timeout=timeout,
                env=env,
            )
        result["exit_code"] = proc.returncode
        if proc.returncode != 0:
            result["status"] = "failed"
            result["error"] = f"mineru-kit exit {proc.returncode}"
            tail = log_path.read_text(encoding="utf-8", errors="replace")[-1500:]
            result["error_tail"] = tail
            return result
        if not zip_path.exists():
            result["status"] = "failed"
            result["error"] = "no zip produced"
            return result
        if out_dir.exists():
            for old in out_dir.rglob("*"):
                if old.is_file():
                    old.unlink()
        names = extract_zip_safely(zip_path, out_dir)
        stats = text_stats(out_dir)
        result["outputs"] = stats
        result["files"] = names
        if "structured_content.json" not in names or "markdown.md" not in names:
            result["status"] = "failed"
            result["error"] = "missing required outputs in zip"
            return result
        result["status"] = "done"
        zip_path.unlink(missing_ok=True)
        return result
    except subprocess.TimeoutExpired:
        result["status"] = "failed"
        result["error"] = f"timeout after {timeout}s"
        return result
    except Exception as exc:  # noqa: BLE001 - report any failure
        result["status"] = "failed"
        result["error"] = f"{type(exc).__name__}: {exc}"
        return result
    finally:
        result["elapsed_s"] = round(time.time() - started, 2)


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--files", nargs="*", default=None, help="explicit file names")
    parser.add_argument("--list", default=None, help="text file with one file name per line")
    parser.add_argument("--tier", required=True)
    parser.add_argument("--workers", type=int, default=2)
    parser.add_argument("--timeout", type=int, default=3600)
    parser.add_argument("--force", action="store_true")
    parser.add_argument("--label", default="run")
    parser.add_argument("--env", action="append", default=[], metavar="KEY=VALUE")
    parser.add_argument("--pages", default=None, help="page range passed to mineru-kit")
    args = parser.parse_args()

    report = load_report()
    report.setdefault("documents", {})
    report["mineru_version"] = "4.4.4"
    report["updated_at"] = time.strftime("%Y-%m-%dT%H:%M:%S%z")

    if args.files:
        sources = [EXTERNAL / f for f in args.files]
    elif args.list:
        names = [
            line.strip()
            for line in Path(args.list).read_text(encoding="utf-8").splitlines()
            if line.strip() and not line.startswith("#")
        ]
        sources = [EXTERNAL / n for n in names]
    else:
        sources = sorted(
            p for p in EXTERNAL.iterdir() if p.is_file() and p.suffix.lower() in DOC_EXT
        )
    entries = [{"source": str(p), "slug": slugify(p.name)} for p in sources]
    print(f"[{args.label}] {len(entries)} documents, tier={args.tier}, workers={args.workers}")
    save_report(report)

    done = failed = skipped = 0
    with concurrent.futures.ThreadPoolExecutor(max_workers=args.workers) as pool:
        futures = {
            pool.submit(process_one, e, args.tier, args.timeout, args.force): e for e in entries
        }
        for fut in concurrent.futures.as_completed(futures):
            e = futures[fut]
            try:
                res = fut.result()
            except Exception as exc:  # noqa: BLE001
                res = {
                    "source": Path(e["source"]).name,
                    "slug": e["slug"],
                    "tier": args.tier,
                    "status": "failed",
                    "error": f"{type(exc).__name__}: {exc}",
                }
            key = e["slug"]
            report["documents"][key] = res
            save_report(report)
            if res["status"] == "done":
                done += 1
            elif res["status"] == "skipped_done":
                skipped += 1
            else:
                failed += 1
            print(
                f"  {res['status']:13s} {res.get('elapsed_s', '?')}s {key}"
                + (f"  ERR: {res.get('error')}" if res["status"] == "failed" else "")
            )

    print(f"[{args.label}] done={done} skipped={skipped} failed={failed}")
    return 0 if failed == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
