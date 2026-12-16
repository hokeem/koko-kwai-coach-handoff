#!/usr/bin/env python3
from __future__ import annotations

import argparse
import csv
import importlib.util
import json
from pathlib import Path
from typing import Any


REPO_ROOT = Path(__file__).resolve().parents[2]
APP_PATH = REPO_ROOT / "video-analysis-v3-web" / "app.py"


def load_app_module():
    spec = importlib.util.spec_from_file_location("koko_creator_app", APP_PATH)
    if spec is None or spec.loader is None:
        raise RuntimeError(f"Unable to load app module from {APP_PATH}")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def normalize_url(value: Any) -> str:
    return str(value or "").strip()


def load_missing_rows(path: Path) -> list[dict[str, str]]:
    with path.open("r", encoding="utf-8-sig", newline="") as handle:
        reader = csv.DictReader(handle)
        rows: list[dict[str, str]] = []
        for row in reader:
            rows.append({
                "source": str(row.get("source") or "").strip(),
                "script_id": str(row.get("script_id") or "").strip(),
                "video_url": normalize_url(row.get("video_url")),
                "summary": str(row.get("summary") or "").strip(),
            })
        return rows


def parse_scripts_from_excel(app, path: Path) -> list[dict[str, Any]]:
    blob = path.read_bytes()
    return app.parse_creator_script_tables_from_xlsx(blob)


def build_source_index(scripts: list[dict[str, Any]]) -> tuple[dict[str, dict[str, Any]], dict[str, dict[str, Any]]]:
    by_id: dict[str, dict[str, Any]] = {}
    by_url: dict[str, dict[str, Any]] = {}
    for item in scripts:
        item_id = str(item.get("id") or "").strip()
        video_url = normalize_url(item.get("video_url"))
        if item_id:
            by_id[item_id] = item
        if video_url and video_url not in by_url:
            by_url[video_url] = item
    return by_id, by_url


def match_missing_rows(
    missing_rows: list[dict[str, str]],
    main_scripts: list[dict[str, Any]],
    extra_scripts: list[dict[str, Any]],
) -> tuple[list[dict[str, Any]], list[dict[str, str]]]:
    main_by_id, main_by_url = build_source_index(main_scripts)
    extra_by_id, extra_by_url = build_source_index(extra_scripts)
    matched: list[dict[str, Any]] = []
    unmatched: list[dict[str, str]] = []
    seen_ids: set[str] = set()
    for row in missing_rows:
        source = row.get("source") or "main"
        script_id = row.get("script_id") or ""
        video_url = row.get("video_url") or ""
        if source == "new":
            item = extra_by_id.get(script_id) or extra_by_url.get(video_url)
        else:
            item = main_by_id.get(script_id) or main_by_url.get(video_url)
        if not item:
            unmatched.append(row)
            continue
        item_id = str(item.get("id") or "").strip()
        if item_id in seen_ids:
            continue
        seen_ids.add(item_id)
        matched.append(item)
    return matched, unmatched


def slice_records(records: list[dict[str, Any]], *, offset: int, limit: int) -> list[dict[str, Any]]:
    subset = records[offset:]
    if limit > 0:
        subset = subset[:limit]
    return subset


def main() -> int:
    parser = argparse.ArgumentParser(description="Run a Creator import batch from the missing-script CSV and source Excel files.")
    parser.add_argument("--missing-csv", required=True, help="CSV exported from the kokocomedy/library comparison.")
    parser.add_argument("--main-xlsx", required=True, help="Main PT script library workbook.")
    parser.add_argument("--extra-xlsx", required=True, help="Extra workbook with additional PT scripts.")
    parser.add_argument("--offset", type=int, default=0, help="Skip the first N matched missing records.")
    parser.add_argument("--limit", type=int, default=10, help="How many matched missing records to import. Use 0 for all.")
    parser.add_argument("--content-type", default="待分类", help="Manual content type override.")
    parser.add_argument("--report-json", default="", help="Optional path to write the finished import job report.")
    parser.add_argument("--dry-run", action="store_true", help="Only select and summarize the batch. Do not generate storyboard images or write to Creator.")
    args = parser.parse_args()

    app = load_app_module()
    missing_rows = load_missing_rows(Path(args.missing_csv).expanduser())
    main_scripts = parse_scripts_from_excel(app, Path(args.main_xlsx).expanduser())
    extra_scripts = parse_scripts_from_excel(app, Path(args.extra_xlsx).expanduser())
    matched, unmatched = match_missing_rows(missing_rows, main_scripts, extra_scripts)
    selected = slice_records(matched, offset=max(0, args.offset), limit=max(0, args.limit))
    if not selected:
        raise SystemExit("No matched records selected for import.")

    if args.dry_run:
        summary = {
            "dry_run": True,
            "total_missing_rows": len(missing_rows),
            "matched_missing_records": len(matched),
            "unmatched_missing_records": len(unmatched),
            "selected_count": len(selected),
            "selected": [
                {
                    "id": str(item.get("id") or "").strip(),
                    "video_url": normalize_url(item.get("video_url")),
                    "title": str((item.get("script") or {}).get("title") or "").strip(),
                    "summary": str((item.get("script") or {}).get("whole_video_summary") or "").strip(),
                    "sheet": item.get("sheet") or "",
                    "row": item.get("row") or "",
                }
                for item in selected
            ],
        }
        print(json.dumps(summary, ensure_ascii=False, indent=2))
        if args.report_json:
            report_path = Path(args.report_json).expanduser()
            report_path.parent.mkdir(parents=True, exist_ok=True)
            report_path.write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
        return 0

    source_name = f"missing_batch_offset_{max(0, args.offset)}_limit_{max(0, args.limit)}"
    job = app.start_creator_script_imports(
        source_name,
        selected,
        content_type=str(args.content_type or "").strip() or app.DEFAULT_CONTENT_TYPE,
        start_async=False,
    )
    app.process_creator_import_job(job["id"])
    final_job = app.public_creator_import_job(job["id"]) or job
    summary = {
        "job_id": final_job.get("id"),
        "status": final_job.get("status"),
        "total_selected": len(selected),
        "matched_missing_records": len(matched),
        "unmatched_missing_records": len(unmatched),
        "imported_count": final_job.get("imported_count"),
        "failed_count": final_job.get("failed_count"),
        "worker_count": getattr(app, "CREATOR_IMPORT_MAX_WORKERS", 1),
        "results": final_job.get("results") or [],
    }
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    if args.report_json:
        report_path = Path(args.report_json).expanduser()
        report_path.parent.mkdir(parents=True, exist_ok=True)
        report_path.write_text(json.dumps(final_job, ensure_ascii=False, indent=2), encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
