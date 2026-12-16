#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
from pathlib import Path
from typing import Any


REPO_ROOT = Path(__file__).resolve().parents[2]
QUEUE_DIR = REPO_ROOT / "outputs" / "storyboard_import_queue"
STATE_JSON = QUEUE_DIR / "state.json"
RUNNER = REPO_ROOT / "video-analysis-v3-web" / "scripts" / "run_storyboard_import_overnight.py"
PUBLISHER = REPO_ROOT / "video-analysis-v3-web" / "scripts" / "publish_exported_jobs.py"
KNOWN_MISSING_SOURCE_IDS: set[str] = set()


def load_json(path: Path) -> Any:
    return json.loads(path.read_text("utf-8"))


def write_json(path: Path, payload: Any) -> None:
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")


def run_command(args: list[str], *, extra_env: dict[str, str] | None = None) -> int:
    env = os.environ.copy()
    if extra_env:
        env.update(extra_env)
    proc = subprocess.run(args, cwd=str(REPO_ROOT), env=env)
    return int(proc.returncode)


def cmd_status(_: argparse.Namespace) -> int:
    state = load_json(STATE_JSON)
    items = [item for item in state.get("items") or [] if isinstance(item, dict)]
    imported = sum(1 for item in items if item.get("imported"))
    materialized = sum(1 for item in items if item.get("materialized"))
    cover_ready = sum(1 for item in items if item.get("cover_ready"))
    payload_ready = sum(1 for item in items if str(item.get("payload_file") or "").strip())
    known_missing = [item for item in items if str(item.get("entry_id") or "") in KNOWN_MISSING_SOURCE_IDS]
    pending_publishable = [
        item for item in items
        if not item.get("imported")
        and str(item.get("payload_file") or "").strip()
        and Path(str(item.get("payload_file") or "")).expanduser().exists()
    ]
    pending_export = [
        item for item in items
        if not item.get("imported")
        and not item.get("missing_source")
        and not str(item.get("payload_file") or "").strip()
    ]
    print(json.dumps({
        "state_json": str(STATE_JSON),
        "total": len(items),
        "imported": imported,
        "materialized": materialized,
        "cover_ready": cover_ready,
        "payload_ready": payload_ready,
        "pending_export": len(pending_export),
        "pending_publishable": len(pending_publishable),
        "known_missing_source": len(known_missing),
        "sample_pending_export": [
            {
                "entry_id": str(item.get("entry_id") or ""),
                "title": str(item.get("title") or "")[:100],
            }
            for item in pending_export[:5]
        ],
        "sample_pending_publishable": [
            {
                "entry_id": str(item.get("entry_id") or ""),
                "title": str(item.get("title") or "")[:100],
            }
            for item in pending_publishable[:5]
        ],
    }, ensure_ascii=False, indent=2))
    return 0


def cmd_mark_missing(_: argparse.Namespace) -> int:
    state = load_json(STATE_JSON)
    changed = 0
    for item in state.get("items") or []:
        if not isinstance(item, dict):
            continue
        entry_id = str(item.get("entry_id") or "")
        if entry_id not in KNOWN_MISSING_SOURCE_IDS:
            continue
        if not item.get("missing_source"):
            item["missing_source"] = True
            changed += 1
        if not str(item.get("last_error") or "").strip():
            item["last_error"] = f"Missing workbook source for {entry_id}"
    write_json(STATE_JSON, state)
    print(json.dumps({"ok": True, "updated_items": changed, "known_missing_source": len(KNOWN_MISSING_SOURCE_IDS)}, ensure_ascii=False, indent=2))
    return 0


def cmd_export(args: argparse.Namespace) -> int:
    command = [
        sys.executable,
        str(RUNNER),
        "--mode",
        "export-only",
        "--chunk-size",
        str(args.chunk_size),
        "--max-passes",
        str(args.max_passes),
    ]
    if args.dry_run:
        command.append("--dry-run")
    if args.max_items:
        command.extend(["--max-items", str(args.max_items)])
    return run_command(command, extra_env={"VIDEO_ANALYSIS_STORYBOARD_LOCAL_ONLY": "1"})


def cmd_publish(args: argparse.Namespace) -> int:
    command = [
        sys.executable,
        str(PUBLISHER),
    ]
    if args.max_items:
        command.extend(["--max-items", str(args.max_items)])
    return run_command(command)


def cmd_all(args: argparse.Namespace) -> int:
    if args.dry_run:
        return cmd_export(args)
    mark_code = cmd_mark_missing(args)
    if mark_code != 0:
        return mark_code
    export_code = cmd_export(args)
    if export_code != 0:
        return export_code
    return cmd_publish(args)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="One entrypoint for the kokocomedy storyboard export/publish pipeline.")
    sub = parser.add_subparsers(dest="command", required=True)

    status = sub.add_parser("status", help="Show queue status.")
    status.set_defaults(func=cmd_status)

    mark_missing = sub.add_parser("mark-missing", help="Mark configured missing-source items in state.json.")
    mark_missing.set_defaults(func=cmd_mark_missing)

    export = sub.add_parser("export", help="Prepare local publish payloads.")
    export.add_argument("--max-items", type=int, default=20)
    export.add_argument("--chunk-size", type=int, default=2)
    export.add_argument("--max-passes", type=int, default=1)
    export.add_argument("--dry-run", action="store_true")
    export.set_defaults(func=cmd_export)

    publish = sub.add_parser("publish", help="Publish already-exported payloads.")
    publish.add_argument("--max-items", type=int, default=20)
    publish.set_defaults(func=cmd_publish)

    all_cmd = sub.add_parser("all", help="Mark missing items, export payloads, then publish them.")
    all_cmd.add_argument("--max-items", type=int, default=20)
    all_cmd.add_argument("--chunk-size", type=int, default=2)
    all_cmd.add_argument("--max-passes", type=int, default=1)
    all_cmd.add_argument("--dry-run", action="store_true")
    all_cmd.set_defaults(func=cmd_all)
    return parser


def main() -> int:
    parser = build_parser()
    args = parser.parse_args()
    return int(args.func(args))


if __name__ == "__main__":
    raise SystemExit(main())
