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
    *,
    kwai_only: bool = False,
) -> tuple[list[dict[str, Any]], list[dict[str, str]]]:
    main_by_id, main_by_url = build_source_index(main_scripts)
    extra_by_id, extra_by_url = build_source_index(extra_scripts)
    matched: list[dict[str, Any]] = []
    unmatched: list[dict[str, str]] = []
    seen_ids: set[str] = set()
    for row in missing_rows:
        video_url = row.get("video_url") or ""
        if kwai_only and "kwai.com" not in video_url:
            continue
        source = row.get("source") or "main"
        script_id = row.get("script_id") or ""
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


def clean_rows(rows: list[dict[str, Any]]) -> list[dict[str, str]]:
    cleaned: list[dict[str, str]] = []
    for row in rows:
        time = str(row.get("time") or "").strip()
        visual = str(row.get("visual_content") or row.get("image") or "").strip()
        action = str(row.get("action") or "").strip()
        dialogue = str(row.get("dialogue") or row.get("dialogue_or_audio") or "").strip()
        if "序号" in time:
            continue
        if not any(value and value != "-" for value in [visual, action, dialogue]):
            continue
        cleaned.append({
            "time": time,
            "visual_content": visual,
            "action": action,
            "dialogue": dialogue,
        })
    return cleaned


def slice_records(records: list[dict[str, Any]], *, offset: int, limit: int) -> list[dict[str, Any]]:
    subset = records[offset:]
    if limit > 0:
        subset = subset[:limit]
    return subset


def build_image_prompt(script: dict[str, Any], rows: list[dict[str, str]]) -> str:
    summary = str(script.get("whole_video_summary") or "").strip()
    beats: list[str] = []
    for index, row in enumerate(rows[:9], start=1):
        beats.append(
            f"panel {index}: time {row.get('time','')}; scene {row.get('visual_content','')}; action {row.get('action','')}; dialogue reference {row.get('dialogue','')}"
        )
    if len(beats) < 9:
        for index in range(len(beats) + 1, 10):
            beats.append(f"panel {index}: use a simple transition or environment continuation shot that matches the same story world")
    return (
        "Storyboard sheet for a short comedy skit, square 1:1 composition, white paper background, black and gray pencil line drawing only, "
        "fixed 3x3 equal rectangular storyboard panels, no text, no numbers, no logo, no watermark, non-photo, non-poster. "
        "Keep the sheet readable for creators preparing to film. "
        f"Overall story summary: {summary}. "
        f"Panels: {' '.join(beats)}"
    )


def main() -> int:
    parser = argparse.ArgumentParser(description="Prepare matched missing scripts for image2 storyboard generation and online import.")
    parser.add_argument("--missing-csv", required=True)
    parser.add_argument("--main-xlsx", required=True)
    parser.add_argument("--extra-xlsx", required=True)
    parser.add_argument("--offset", type=int, default=0)
    parser.add_argument("--limit", type=int, default=5)
    parser.add_argument("--kwai-only", action="store_true")
    parser.add_argument("--out-json", required=True)
    args = parser.parse_args()

    app = load_app_module()
    missing_rows = load_missing_rows(Path(args.missing_csv).expanduser())
    main_scripts = parse_scripts_from_excel(app, Path(args.main_xlsx).expanduser())
    extra_scripts = parse_scripts_from_excel(app, Path(args.extra_xlsx).expanduser())
    matched, unmatched = match_missing_rows(missing_rows, main_scripts, extra_scripts, kwai_only=args.kwai_only)
    selected = slice_records(matched, offset=max(0, args.offset), limit=max(0, args.limit))

    prepared: list[dict[str, Any]] = []
    for item in selected:
        item_id = str(item.get("id") or "").strip()
        script = json.loads(json.dumps(item.get("script") or {}, ensure_ascii=False))
        rows = clean_rows(script.get("rows") or [])
        script["rows"] = rows
        out_dir = app.RESULTS_ROOT / item_id
        out_dir.mkdir(parents=True, exist_ok=True)
        variant = app.generate_script_variant_outputs(out_dir, item_id, script, item.get("video_url") or "", locale="pt")
        prepared.append({
            "entry_id": item_id,
            "sheet": item.get("sheet") or "",
            "row": item.get("row") or "",
            "video_url": item.get("video_url") or "",
            "title": script.get("title") or "",
            "summary": script.get("whole_video_summary") or "",
            "script_json_path": str(out_dir / "script_table_pt.json"),
            "html_path": str(out_dir / "script_table_pt.html"),
            "docx_url": variant.get("docx_url") or "",
            "image_prompt": build_image_prompt(script, rows),
        })

    payload = {
        "matched_count": len(matched),
        "unmatched_count": len(unmatched),
        "selected_count": len(prepared),
        "selected": prepared,
    }
    out_path = Path(args.out_json).expanduser()
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(payload, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
