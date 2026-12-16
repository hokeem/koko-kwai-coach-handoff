#!/usr/bin/env python3
from __future__ import annotations

import argparse
import importlib.util
import json
import os
import time
from pathlib import Path
from typing import Any


REPO_ROOT = Path(__file__).resolve().parents[2]
IMPORTER_PATH = REPO_ROOT / "video-analysis-v3-web" / "scripts" / "import_prepared_cases_online.py"
DEFAULT_STATE_JSON = REPO_ROOT / "outputs" / "storyboard_import_queue" / "state.json"
DEFAULT_EXPORT_DIR = REPO_ROOT / "outputs" / "storyboard_import_queue" / "publish_jobs"
DEFAULT_REPORT_DIR = REPO_ROOT / "outputs" / "storyboard_import_queue" / "publish_reports"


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


def pending_exported_items(state: dict[str, Any]) -> list[dict[str, Any]]:
    items: list[dict[str, Any]] = []
    for item in state.get("items") or []:
        if not isinstance(item, dict):
            continue
        if item.get("imported"):
            continue
        payload_file = str(item.get("payload_file") or "").strip()
        if not payload_file:
            continue
        if not Path(payload_file).expanduser().exists():
            continue
        items.append(item)
    return items


def main() -> int:
    parser = argparse.ArgumentParser(description="Publish pre-exported kokocomedy import payloads.")
    parser.add_argument("--state-json", default=str(DEFAULT_STATE_JSON))
    parser.add_argument("--export-dir", default=str(DEFAULT_EXPORT_DIR))
    parser.add_argument("--report-dir", default=str(DEFAULT_REPORT_DIR))
    parser.add_argument("--base-url", default=os.environ.get("KOKO_CREATOR_BASE_URL", "http://127.0.0.1:10000"))
    parser.add_argument("--password", default=os.environ.get("KOKO_CREATOR_ADMIN_PASSWORD", ""))
    parser.add_argument("--max-items", type=int, default=0)
    args = parser.parse_args()

    importer = load_module(IMPORTER_PATH, "koko_creator_importer")
    state_path = Path(args.state_json).expanduser().resolve()
    state = load_json(state_path)
    report_dir = Path(args.report_dir).expanduser().resolve()
    report_dir.mkdir(parents=True, exist_ok=True)

    pending = pending_exported_items(state)
    if args.max_items > 0:
        pending = pending[: args.max_items]
    if not pending:
        print(json.dumps({"ok": True, "message": "No exported jobs pending publish."}, ensure_ascii=False, indent=2))
        return 0

    opener = importer.build_opener()
    login = importer.post_json(opener, f"{args.base_url.rstrip('/')}/api/admin/login", {"password": args.password})
    if not login.get("ok"):
        raise SystemExit(f"Login failed: {login}")

    results: list[dict[str, Any]] = []
    result_map: dict[str, dict[str, Any]] = {}
    for item in pending:
        entry_id = str(item.get("entry_id") or "")
        payload_file = Path(str(item.get("payload_file") or "")).expanduser()
        try:
            payload = load_json(payload_file)
            response = importer.post_json(opener, f"{args.base_url.rstrip('/')}/api/admin/scripts/import", payload)
            result = {
                "entry_id": entry_id,
                "ok": bool(response.get("ok")),
                "share_url": response.get("share_url") or "",
                "response": response,
                "payload_file": str(payload_file),
            }
        except Exception as exc:
            result = {
                "entry_id": entry_id,
                "ok": False,
                "error": str(exc),
                "payload_file": str(payload_file),
            }
        results.append(result)
        result_map[entry_id] = result

    for item in state.get("items") or []:
        if not isinstance(item, dict):
            continue
        entry_id = str(item.get("entry_id") or "")
        result = result_map.get(entry_id)
        if not result:
            continue
        item["imported"] = bool(result.get("ok"))
        if result.get("ok"):
            item["imported_at"] = time.strftime("%Y-%m-%dT%H:%M:%S")
            item["share_url"] = str(result.get("share_url") or "")
            item["last_error"] = ""
        else:
            item["last_error"] = str(result.get("error") or "publish failed")

    state["completed"] = sum(1 for item in state.get("items") or [] if isinstance(item, dict) and item.get("imported"))
    state["remaining"] = sum(1 for item in state.get("items") or [] if isinstance(item, dict) and not item.get("imported"))
    write_json(state_path, state)

    report = {
        "base_url": args.base_url,
        "attempted": len(results),
        "success_count": sum(1 for item in results if item.get("ok")),
        "failed_count": sum(1 for item in results if not item.get("ok")),
        "results": results,
    }
    write_json(report_dir / f"publish_{time.strftime('%Y%m%d_%H%M%S')}.json", report)
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
