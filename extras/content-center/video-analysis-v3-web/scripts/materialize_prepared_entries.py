#!/usr/bin/env python3
from __future__ import annotations

import argparse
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


def load_manifest(path: Path) -> list[dict[str, Any]]:
    data = json.loads(path.read_text("utf-8"))
    return list(data.get("selected") or [])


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


def main() -> int:
    parser = argparse.ArgumentParser(description="Materialize PT script json/html files for selected entry ids.")
    parser.add_argument("--manifest", required=True)
    parser.add_argument("--main-xlsx", required=True)
    parser.add_argument("--extra-xlsx", required=True)
    parser.add_argument("--entry-id", action="append", default=[])
    parser.add_argument("--from-state", default="", help="Optional queue state.json; materialize all items whose cover exists but script json is missing.")
    args = parser.parse_args()

    app = load_app_module()
    manifest_entries = load_manifest(Path(args.manifest))
    requested_ids = {value.strip() for value in args.entry_id if value.strip()}
    if args.from_state:
        state = json.loads(Path(args.from_state).read_text("utf-8"))
        for item in state.get("items") or []:
            if not isinstance(item, dict):
                continue
            cover_file = Path(str(item.get("cover_file") or ""))
            entry_id = str(item.get("entry_id") or "")
            json_path = app.RESULTS_ROOT / entry_id / "script_table_pt.json"
            if cover_file.exists() and not json_path.exists():
                requested_ids.add(entry_id)
    if not requested_ids:
        raise SystemExit("No entry ids requested.")

    scripts: list[dict[str, Any]] = []
    for source in [Path(args.main_xlsx), Path(args.extra_xlsx)]:
        if source.exists():
            scripts.extend(app.parse_creator_script_tables_from_xlsx(source.read_bytes()))

    by_id = {str(item.get("id") or "").strip(): item for item in scripts if str(item.get("id") or "").strip()}
    materialized: list[str] = []
    missing: list[str] = []

    for entry_id in sorted(requested_ids):
        item = by_id.get(entry_id)
        if not item:
            missing.append(entry_id)
            continue
        script = json.loads(json.dumps(item.get("script") or {}, ensure_ascii=False))
        script["rows"] = clean_rows(script.get("rows") or [])
        out_dir = app.RESULTS_ROOT / entry_id
        out_dir.mkdir(parents=True, exist_ok=True)
        app.generate_script_variant_outputs(out_dir, entry_id, script, item.get("video_url") or "", locale="pt")
        materialized.append(entry_id)

    print(json.dumps({
        "requested": sorted(requested_ids),
        "materialized_count": len(materialized),
        "materialized": materialized,
        "missing_count": len(missing),
        "missing": missing,
    }, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
