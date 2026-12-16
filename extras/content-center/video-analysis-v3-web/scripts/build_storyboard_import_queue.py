#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any


def load_json(path: Path) -> Any:
    return json.loads(path.read_text("utf-8"))


def main() -> int:
    parser = argparse.ArgumentParser(description="Build a resumable storyboard generation + online import queue from a prepared manifest.")
    parser.add_argument("--manifest", required=True)
    parser.add_argument("--out-dir", required=True)
    parser.add_argument("--batch-size", type=int, default=10)
    parser.add_argument("--done-report", action="append", default=[], help="Existing import report JSON files whose successful entry_ids should be marked done.")
    args = parser.parse_args()

    manifest_path = Path(args.manifest)
    out_dir = Path(args.out_dir)
    prompts_dir = out_dir / "prompts"
    covers_dir = out_dir / "covers"
    batches_dir = out_dir / "batches"
    out_dir.mkdir(parents=True, exist_ok=True)
    prompts_dir.mkdir(parents=True, exist_ok=True)
    covers_dir.mkdir(parents=True, exist_ok=True)
    batches_dir.mkdir(parents=True, exist_ok=True)

    manifest = load_json(manifest_path)
    selected = list(manifest.get("selected") or [])

    completed_ids: set[str] = set()
    for report_file in args.done_report:
        path = Path(report_file)
        if not path.exists():
            continue
        report = load_json(path)
        for item in report.get("results") or []:
            if isinstance(item, dict) and item.get("ok"):
                completed_ids.add(str(item.get("entry_id") or ""))

    items: list[dict[str, Any]] = []
    batch_size = max(1, int(args.batch_size))
    for index, item in enumerate(selected):
        entry_id = str(item.get("entry_id") or "")
        prompt_path = prompts_dir / f"{entry_id}.txt"
        prompt_path.write_text(str(item.get("image_prompt") or "").strip() + "\n", encoding="utf-8")
        batch_index = index // batch_size + 1
        queue_item = {
            "entry_id": entry_id,
            "title": str(item.get("title") or ""),
            "video_url": str(item.get("video_url") or ""),
            "prompt_file": str(prompt_path),
            "cover_file": str(covers_dir / f"{entry_id}.png"),
            "batch": batch_index,
            "imported": entry_id in completed_ids,
            "imported_at": "done" if entry_id in completed_ids else "",
            "share_url": "",
            "last_error": "",
        }
        items.append(queue_item)

    for batch_index in range(1, (len(items) - 1) // batch_size + 2):
        batch_items = [item for item in items if item["batch"] == batch_index]
        batch_payload = {
            "batch": batch_index,
            "count": len(batch_items),
            "items": batch_items,
        }
        (batches_dir / f"batch_{batch_index:03d}.json").write_text(
            json.dumps(batch_payload, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )

    state = {
        "manifest": str(manifest_path),
        "total": len(items),
        "batch_size": batch_size,
        "completed": sum(1 for item in items if item["imported"]),
        "remaining": sum(1 for item in items if not item["imported"]),
        "items": items,
    }
    (out_dir / "state.json").write_text(json.dumps(state, ensure_ascii=False, indent=2), encoding="utf-8")

    summary_lines = [
        f"Total items: {state['total']}",
        f"Completed: {state['completed']}",
        f"Remaining: {state['remaining']}",
        "",
        "Next pending items:",
    ]
    for item in [item for item in items if not item["imported"]][:10]:
        summary_lines.append(f"- batch {item['batch']:03d} | {item['entry_id']} | {item['title'][:80]}")
    (out_dir / "README.txt").write_text("\n".join(summary_lines) + "\n", encoding="utf-8")

    print(json.dumps({
        "queue_dir": str(out_dir),
        "total": state["total"],
        "completed": state["completed"],
        "remaining": state["remaining"],
        "batches": (len(items) - 1) // batch_size + 1 if items else 0,
    }, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
