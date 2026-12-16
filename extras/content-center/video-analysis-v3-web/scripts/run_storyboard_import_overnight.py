#!/usr/bin/env python3
from __future__ import annotations

import argparse
import importlib.util
import json
import mimetypes
import os
import shutil
import time
from pathlib import Path
from typing import Any


REPO_ROOT = Path(__file__).resolve().parents[2]
APP_PATH = REPO_ROOT / "video-analysis-v3-web" / "app.py"
IMPORTER_PATH = REPO_ROOT / "video-analysis-v3-web" / "scripts" / "import_prepared_cases_online.py"

DEFAULT_STATE_JSON = REPO_ROOT / "outputs" / "storyboard_import_queue" / "state.json"
DEFAULT_CONFIG_JSON = REPO_ROOT / "outputs" / "storyboard_import_queue" / "overnight_config.json"
DEFAULT_REPORT_DIR = REPO_ROOT / "outputs" / "storyboard_import_queue" / "night_runs"
DEFAULT_EXPORT_DIR = REPO_ROOT / "outputs" / "storyboard_import_queue" / "publish_jobs"
DEFAULT_XLSX_PATHS: list[Path] = []


def load_module(path: Path, name: str):
    spec = importlib.util.spec_from_file_location(name, path)
    if spec is None or spec.loader is None:
        raise RuntimeError(f"Unable to load module from {path}")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def load_json(path: Path) -> Any:
    return json.loads(path.read_text("utf-8"))


def write_json(path: Path, payload: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")


def clean_rows(rows: list[dict[str, Any]]) -> list[dict[str, str]]:
    cleaned: list[dict[str, str]] = []
    for row in rows:
        time_value = str(row.get("time") or "").strip()
        visual = str(row.get("visual_content") or row.get("image") or "").strip()
        action = str(row.get("action") or "").strip()
        dialogue = str(row.get("dialogue") or row.get("dialogue_or_audio") or "").strip()
        if "序号" in time_value:
            continue
        if not any(value and value != "-" for value in [visual, action, dialogue]):
            continue
        cleaned.append(
            {
                "time": time_value,
                "visual_content": visual,
                "action": action,
                "dialogue": dialogue,
            }
        )
    return cleaned


def resolve_manifest_path(state: dict[str, Any], state_path: Path) -> Path:
    raw = str(state.get("manifest") or "").strip()
    if not raw:
        raise RuntimeError("state.json does not contain a manifest path.")
    manifest = Path(raw)
    if not manifest.is_absolute():
        manifest = (state_path.parent.parent / manifest.name) if (state_path.parent.parent / manifest.name).exists() else (REPO_ROOT / raw)
    return manifest.resolve()


def existing_xlsx_paths(cli_values: list[str], config_values: list[str]) -> list[Path]:
    chosen = [Path(value).expanduser() for value in (cli_values or config_values or [str(path) for path in DEFAULT_XLSX_PATHS])]
    return [path for path in chosen if path.exists()]


def build_source_index(app, xlsx_paths: list[Path]) -> dict[str, dict[str, Any]]:
    by_id: dict[str, dict[str, Any]] = {}
    for path in xlsx_paths:
        for item in app.parse_creator_script_tables_from_xlsx(path.read_bytes()):
            entry_id = str(item.get("id") or "").strip()
            if entry_id and entry_id not in by_id:
                by_id[entry_id] = item
    return by_id


def ensure_materialized(app, manifest_item: dict[str, Any], source_index: dict[str, dict[str, Any]]) -> tuple[Path, Path]:
    entry_id = str(manifest_item.get("entry_id") or "").strip()
    json_path = Path(str(manifest_item.get("script_json_path") or "")).expanduser()
    html_path = Path(str(manifest_item.get("html_path") or "")).expanduser()
    if json_path.exists() and html_path.exists():
        return json_path, html_path
    source_item = source_index.get(entry_id)
    if not source_item:
        raise RuntimeError(f"Missing workbook source for {entry_id}")
    script = json.loads(json.dumps(source_item.get("script") or {}, ensure_ascii=False))
    script["rows"] = clean_rows(script.get("rows") or [])
    output_dir = app.RESULTS_ROOT / entry_id
    output_dir.mkdir(parents=True, exist_ok=True)
    app.generate_script_variant_outputs(output_dir, entry_id, script, source_item.get("video_url") or "", locale="pt")
    if not json_path.exists():
        json_path = output_dir / "script_table_pt.json"
    if not html_path.exists():
        html_path = output_dir / "script_table_pt.html"
    if not json_path.exists() or not html_path.exists():
        raise RuntimeError(f"Failed to materialize PT outputs for {entry_id}")
    return json_path, html_path


def materialize_batch(
    app,
    queue_chunk: list[dict[str, Any]],
    manifest_lookup: dict[str, dict[str, Any]],
    source_index: dict[str, dict[str, Any]],
) -> list[dict[str, Any]]:
    results: list[dict[str, Any]] = []
    for queue_item in queue_chunk:
        entry_id = str(queue_item.get("entry_id") or "")
        manifest_item = manifest_lookup.get(entry_id)
        if not manifest_item:
            results.append({"entry_id": entry_id, "ok": False, "error": "entry missing from prepared manifest"})
            continue
        try:
            json_path, html_path = ensure_materialized(app, manifest_item, source_index)
            results.append(
                {
                    "entry_id": entry_id,
                    "ok": True,
                    "materialized": True,
                    "script_json_path": str(json_path),
                    "html_path": str(html_path),
                }
            )
        except Exception as exc:
            results.append(
                {
                    "entry_id": entry_id,
                    "ok": False,
                    "materialized": False,
                    "error": str(exc),
                }
            )
    return results


def ensure_cover(app, queue_item: dict[str, Any], script_json: dict[str, Any]) -> Path:
    entry_id = str(queue_item.get("entry_id") or "").strip()
    current_cover = Path(str(queue_item.get("cover_file") or "")).expanduser() if str(queue_item.get("cover_file") or "").strip() else None
    if current_cover and current_cover.exists():
        return current_cover
    output_dir = app.RESULTS_ROOT / entry_id
    output_dir.mkdir(parents=True, exist_ok=True)
    prompt_override = ""
    prompt_file = Path(str(queue_item.get("prompt_file") or "")).expanduser() if str(queue_item.get("prompt_file") or "").strip() else None
    if prompt_file and prompt_file.exists():
        prompt_override = prompt_file.read_text("utf-8").strip()
    assets = app.generate_storyboard_assets(entry_id, output_dir, script_json, prompt_override=prompt_override)
    cover_name = str(assets.get("cover_name") or "").strip()
    if not cover_name:
        raise RuntimeError(f"Storyboard cover was not produced for {entry_id}")
    cover_path = output_dir / cover_name
    if not cover_path.exists():
        raise RuntimeError(f"Storyboard cover file missing for {entry_id}: {cover_path}")
    queue_item["cover_file"] = str(cover_path)
    return cover_path


def guess_mime(path: Path) -> str:
    mime = mimetypes.guess_type(str(path))[0]
    return mime or "image/png"


def build_import_payload(
    importer,
    manifest_item: dict[str, Any],
    script_json: dict[str, Any],
    cover_path: Path,
) -> dict[str, Any]:
    title = str(manifest_item.get("title") or script_json.get("title") or "").strip()
    summary = str(manifest_item.get("summary") or script_json.get("whole_video_summary") or "").strip()
    return {
        "entry_id": str(manifest_item["entry_id"]),
        "video_url": str(manifest_item.get("video_url") or ""),
        "html_content": Path(str(manifest_item["html_path"])).read_text("utf-8"),
        "script_json": script_json,
        "cover_b64": importer.read_b64(cover_path),
        "cover_mime": guess_mime(cover_path),
        "entry": {
            "entry_id": str(manifest_item["entry_id"]),
            "video_url": str(manifest_item.get("video_url") or ""),
            "title": title,
            "whole_video_summary": summary,
            "content_type": importer.guess_content_type(title, summary),
            "content_type_source": "overnight_batch_import",
            "content_type_reasoning": "Imported by overnight storyboard pipeline with generated storyboard cover.",
            "content_type_confidence": "medium",
        },
    }


def export_batch(
    app,
    importer,
    queue_chunk: list[dict[str, Any]],
    manifest_lookup: dict[str, dict[str, Any]],
    source_index: dict[str, dict[str, Any]],
    export_dir: Path,
) -> list[dict[str, Any]]:
    results: list[dict[str, Any]] = []
    export_dir.mkdir(parents=True, exist_ok=True)
    for queue_item in queue_chunk:
        entry_id = str(queue_item.get("entry_id") or "")
        manifest_item = manifest_lookup.get(entry_id)
        if not manifest_item:
            results.append({"entry_id": entry_id, "ok": False, "error": "entry missing from prepared manifest"})
            continue
        try:
            json_path, html_path = ensure_materialized(app, manifest_item, source_index)
            manifest_item = dict(manifest_item)
            manifest_item["script_json_path"] = str(json_path)
            manifest_item["html_path"] = str(html_path)
            script_json = load_json(json_path)
            cover_path = ensure_cover(app, queue_item, script_json)
            payload = build_import_payload(importer, manifest_item, script_json, cover_path)
            payload_path = export_dir / f"{entry_id}.json"
            write_json(payload_path, payload)
            results.append(
                {
                    "entry_id": entry_id,
                    "ok": True,
                    "exported": True,
                    "payload_file": str(payload_path),
                    "cover_file": str(cover_path),
                    "script_json_path": str(json_path),
                    "html_path": str(html_path),
                }
            )
        except Exception as exc:
            results.append(
                {
                    "entry_id": entry_id,
                    "ok": False,
                    "exported": False,
                    "error": str(exc),
                    "cover_file": str(queue_item.get("cover_file") or ""),
                }
            )
    return results


def mark_results_in_state(state: dict[str, Any], results: list[dict[str, Any]], *, mode: str) -> None:
    result_map = {str(item.get("entry_id") or ""): item for item in results}
    imported_count = 0
    remaining_count = 0
    for item in state.get("items") or []:
        if not isinstance(item, dict):
            continue
        entry_id = str(item.get("entry_id") or "")
        result = result_map.get(entry_id)
        if result:
            ok = bool(result.get("ok"))
            item["last_error"] = "" if ok else str(result.get("error") or "step failed")
            if mode == "materialize-only":
                item["materialized"] = ok
                if result.get("script_json_path"):
                    item["script_json_path"] = str(result.get("script_json_path") or "")
                if result.get("html_path"):
                    item["html_path"] = str(result.get("html_path") or "")
            elif mode == "prepare-only":
                item["materialized"] = ok
                item["cover_ready"] = ok
                if result.get("script_json_path"):
                    item["script_json_path"] = str(result.get("script_json_path") or "")
                if result.get("html_path"):
                    item["html_path"] = str(result.get("html_path") or "")
                if result.get("cover_file"):
                    item["cover_file"] = str(result.get("cover_file") or "")
            elif mode == "export-only":
                item["materialized"] = ok
                item["cover_ready"] = ok
                if result.get("script_json_path"):
                    item["script_json_path"] = str(result.get("script_json_path") or "")
                if result.get("html_path"):
                    item["html_path"] = str(result.get("html_path") or "")
                if result.get("cover_file"):
                    item["cover_file"] = str(result.get("cover_file") or "")
                if result.get("payload_file"):
                    item["payload_file"] = str(result.get("payload_file") or "")
                if ok:
                    item["exported_at"] = time.strftime("%Y-%m-%dT%H:%M:%S")
            else:
                item["imported"] = ok
                if ok:
                    item["imported_at"] = result.get("imported_at") or time.strftime("%Y-%m-%dT%H:%M:%S")
                    item["share_url"] = str(result.get("share_url") or "")
                    item["cover_ready"] = True
                    item["materialized"] = True
                if result.get("cover_file"):
                    item["cover_file"] = str(result["cover_file"])
        if item.get("imported"):
            imported_count += 1
        else:
            remaining_count += 1
    state["completed"] = imported_count
    state["remaining"] = remaining_count


def pending_items(state: dict[str, Any], *, include_failed: bool = True) -> list[dict[str, Any]]:
    items = []
    for item in state.get("items") or []:
        if not isinstance(item, dict):
            continue
        if item.get("imported"):
            continue
        if item.get("missing_source"):
            continue
        if not include_failed and str(item.get("last_error") or "").strip():
            continue
        items.append(item)
    return items


def material_manifest_lookup(manifest: dict[str, Any]) -> dict[str, dict[str, Any]]:
    return {str(item.get("entry_id") or ""): item for item in manifest.get("selected") or [] if str(item.get("entry_id") or "").strip()}


def run_batch(
    app,
    importer,
    opener,
    base_url: str,
    queue_chunk: list[dict[str, Any]],
    manifest_lookup: dict[str, dict[str, Any]],
    source_index: dict[str, dict[str, Any]],
) -> list[dict[str, Any]]:
    results: list[dict[str, Any]] = []
    for queue_item in queue_chunk:
        entry_id = str(queue_item.get("entry_id") or "")
        manifest_item = manifest_lookup.get(entry_id)
        if not manifest_item:
            results.append({"entry_id": entry_id, "ok": False, "error": "entry missing from prepared manifest"})
            continue
        try:
            json_path, html_path = ensure_materialized(app, manifest_item, source_index)
            manifest_item = dict(manifest_item)
            manifest_item["script_json_path"] = str(json_path)
            manifest_item["html_path"] = str(html_path)
            script_json = load_json(json_path)
            cover_path = ensure_cover(app, queue_item, script_json)
            payload = build_import_payload(importer, manifest_item, script_json, cover_path)
            response = importer.post_json(opener, f"{base_url.rstrip('/')}/api/admin/scripts/import", payload)
            results.append(
                {
                    "entry_id": entry_id,
                    "ok": bool(response.get("ok")),
                    "share_url": response.get("share_url") or "",
                    "response": response,
                    "cover_file": str(cover_path),
                    "imported_at": time.strftime("%Y-%m-%dT%H:%M:%S"),
                }
            )
        except Exception as exc:
            results.append(
                {
                    "entry_id": entry_id,
                    "ok": False,
                    "error": str(exc),
                    "cover_file": str(queue_item.get("cover_file") or ""),
                }
            )
    return results


def prepare_batch(
    app,
    queue_chunk: list[dict[str, Any]],
    manifest_lookup: dict[str, dict[str, Any]],
    source_index: dict[str, dict[str, Any]],
) -> list[dict[str, Any]]:
    results: list[dict[str, Any]] = []
    for queue_item in queue_chunk:
        entry_id = str(queue_item.get("entry_id") or "")
        manifest_item = manifest_lookup.get(entry_id)
        if not manifest_item:
            results.append({"entry_id": entry_id, "ok": False, "error": "entry missing from prepared manifest"})
            continue
        try:
            json_path, html_path = ensure_materialized(app, manifest_item, source_index)
            manifest_item = dict(manifest_item)
            manifest_item["script_json_path"] = str(json_path)
            manifest_item["html_path"] = str(html_path)
            script_json = load_json(json_path)
            cover_path = ensure_cover(app, queue_item, script_json)
            results.append(
                {
                    "entry_id": entry_id,
                    "ok": True,
                    "prepared": True,
                    "cover_file": str(cover_path),
                    "script_json_path": str(json_path),
                    "html_path": str(html_path),
                }
            )
        except Exception as exc:
            results.append(
                {
                    "entry_id": entry_id,
                    "ok": False,
                    "prepared": False,
                    "error": str(exc),
                    "cover_file": str(queue_item.get("cover_file") or ""),
                }
            )
    return results


def chunked(items: list[dict[str, Any]], size: int) -> list[list[dict[str, Any]]]:
    size = max(1, int(size or 1))
    return [items[index:index + size] for index in range(0, len(items), size)]


def main() -> int:
    parser = argparse.ArgumentParser(description="Overnight resumable importer for storyboard-based Creator scripts.")
    parser.add_argument("--state-json", default=str(DEFAULT_STATE_JSON))
    parser.add_argument("--config-json", default=str(DEFAULT_CONFIG_JSON))
    parser.add_argument("--xlsx", action="append", default=[])
    parser.add_argument("--base-url", default="")
    parser.add_argument("--password", default="")
    parser.add_argument("--chunk-size", type=int, default=3)
    parser.add_argument("--max-items", type=int, default=0, help="Maximum number of pending items to process in this run. 0 means all.")
    parser.add_argument("--max-passes", type=int, default=1, help="How many passes across the queue to attempt.")
    parser.add_argument("--sleep-sec", type=float, default=3.0)
    parser.add_argument("--report-dir", default=str(DEFAULT_REPORT_DIR))
    parser.add_argument("--export-dir", default=str(DEFAULT_EXPORT_DIR))
    parser.add_argument("--mode", choices=["materialize-only", "prepare-only", "export-only", "import-only", "full"], default="full")
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()

    state_path = Path(args.state_json).expanduser().resolve()
    config_path = Path(args.config_json).expanduser().resolve()
    report_dir = Path(args.report_dir).expanduser().resolve()
    export_dir = Path(args.export_dir).expanduser().resolve()
    report_dir.mkdir(parents=True, exist_ok=True)
    export_dir.mkdir(parents=True, exist_ok=True)

    config = load_json(config_path) if config_path.exists() else {}
    base_url = str(args.base_url or config.get("base_url") or os.environ.get("KOKO_CREATOR_BASE_URL") or "http://127.0.0.1:10000").strip()
    password = str(args.password or config.get("password_env") and os.environ.get(str(config.get("password_env"))) or os.environ.get("KOKO_CREATOR_ADMIN_PASSWORD") or "").strip()
    xlsx_paths = existing_xlsx_paths(args.xlsx, list(config.get("xlsx_paths") or []))
    if not xlsx_paths:
        raise SystemExit("No source workbook paths found. Pass --xlsx or update overnight_config.json.")

    app = load_module(APP_PATH, "koko_creator_app")
    importer = load_module(IMPORTER_PATH, "koko_creator_importer")

    state = load_json(state_path)
    manifest_path = resolve_manifest_path(state, state_path)
    manifest = load_json(manifest_path)
    manifest_lookup = material_manifest_lookup(manifest)
    source_index = build_source_index(app, xlsx_paths)

    all_pending = pending_items(state)
    if args.max_items > 0:
        all_pending = all_pending[: args.max_items]
    if args.dry_run:
        preview = []
        for item in all_pending[:10]:
            entry_id = str(item.get("entry_id") or "")
            manifest_item = manifest_lookup.get(entry_id) or {}
            preview.append(
                {
                    "entry_id": entry_id,
                    "title": manifest_item.get("title") or "",
                    "has_cover": Path(str(item.get("cover_file") or "")).expanduser().exists(),
                    "has_materialized_json": Path(str(manifest_item.get("script_json_path") or "")).expanduser().exists(),
                }
            )
        print(json.dumps({"pending": len(all_pending), "xlsx_paths": [str(path) for path in xlsx_paths], "preview": preview}, ensure_ascii=False, indent=2))
        return 0

    opener = None
    if args.mode in {"import-only", "full"}:
        opener = importer.build_opener()
        login = importer.post_json(opener, f"{base_url.rstrip('/')}/api/admin/login", {"password": password})
        if not login.get("ok"):
            raise SystemExit(f"Login failed: {login}")

    total_results: list[dict[str, Any]] = []
    for pass_index in range(1, max(1, args.max_passes) + 1):
        current_pending = pending_items(state)
        if args.max_items > 0:
            already_attempted = len(total_results)
            remaining_budget = max(0, args.max_items - already_attempted)
            if remaining_budget <= 0:
                break
            current_pending = current_pending[:remaining_budget]
        if not current_pending:
            break

        batches = chunked(current_pending, int(args.chunk_size or 1))
        for batch_index, queue_chunk in enumerate(batches, start=1):
            if args.mode == "materialize-only":
                batch_results = materialize_batch(app, queue_chunk, manifest_lookup, source_index)
            elif args.mode == "prepare-only":
                batch_results = prepare_batch(app, queue_chunk, manifest_lookup, source_index)
            elif args.mode == "export-only":
                batch_results = export_batch(app, importer, queue_chunk, manifest_lookup, source_index, export_dir)
            elif args.mode == "import-only":
                ready_chunk = []
                skipped_chunk = []
                for item in queue_chunk:
                    entry_id = str(item.get("entry_id") or "")
                    manifest_item = manifest_lookup.get(entry_id) or {}
                    cover_file = Path(str(item.get("cover_file") or "")).expanduser()
                    json_path = Path(str(manifest_item.get("script_json_path") or "")).expanduser()
                    html_path = Path(str(manifest_item.get("html_path") or "")).expanduser()
                    if cover_file.exists() and json_path.exists() and html_path.exists():
                        ready_chunk.append(item)
                    else:
                        skipped_chunk.append(
                            {
                                "entry_id": entry_id,
                                "ok": False,
                                "skipped": True,
                                "error": "missing prepared assets for import-only mode",
                            }
                        )
                batch_results = skipped_chunk + run_batch(app, importer, opener, base_url, ready_chunk, manifest_lookup, source_index)
            else:
                batch_results = run_batch(app, importer, opener, base_url, queue_chunk, manifest_lookup, source_index)
            total_results.extend(batch_results)
            mark_results_in_state(state, batch_results, mode=args.mode)
            write_json(state_path, state)
            report_path = report_dir / f"run_{time.strftime('%Y%m%d_%H%M%S')}_pass{pass_index:02d}_batch{batch_index:03d}.json"
            write_json(
                report_path,
                {
                    "base_url": base_url,
                    "mode": args.mode,
                    "pass_index": pass_index,
                    "batch_index": batch_index,
                    "chunk_size": len(queue_chunk),
                    "success_count": sum(1 for item in batch_results if item.get("ok")),
                    "failed_count": sum(1 for item in batch_results if not item.get("ok")),
                    "results": batch_results,
                },
            )
            if args.sleep_sec > 0:
                time.sleep(args.sleep_sec)

        if not any(not result.get("ok") for result in total_results[-len(current_pending):]):
            break

    summary = {
        "base_url": base_url,
        "mode": args.mode,
        "xlsx_paths": [str(path) for path in xlsx_paths],
        "attempted": len(total_results),
        "success_count": sum(1 for item in total_results if item.get("ok")),
        "failed_count": sum(1 for item in total_results if not item.get("ok")),
        "remaining_after_run": state.get("remaining"),
        "completed_after_run": state.get("completed"),
        "report_dir": str(report_dir),
        "export_dir": str(export_dir),
        "results": total_results,
    }
    write_json(report_dir / f"summary_{time.strftime('%Y%m%d_%H%M%S')}.json", summary)
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
