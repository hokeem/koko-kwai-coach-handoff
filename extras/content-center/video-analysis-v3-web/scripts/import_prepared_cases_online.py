#!/usr/bin/env python3
from __future__ import annotations

import argparse
import os
import base64
import http.client
import json
import ssl
import time
from http.cookiejar import CookieJar
from pathlib import Path
from typing import Any
from urllib import error, request


def load_json(path: Path) -> Any:
    return json.loads(path.read_text("utf-8"))


def build_opener() -> request.OpenerDirector:
    jar = CookieJar()
    context = ssl.create_default_context()
    opener = request.build_opener(
        request.HTTPSHandler(context=context),
        request.HTTPCookieProcessor(jar),
    )
    opener.addheaders = [
        ("User-Agent", "Codex Creator Importer/1.0"),
        ("Accept", "application/json"),
    ]
    return opener


def post_json(opener: request.OpenerDirector, url: str, payload: dict[str, Any], *, retries: int = 3) -> dict[str, Any]:
    body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    req = request.Request(url, data=body, method="POST")
    req.add_header("Content-Type", "application/json; charset=utf-8")
    last_error: Exception | None = None
    for attempt in range(retries):
        try:
            with opener.open(req, timeout=60) as resp:
                raw = resp.read().decode("utf-8")
            return json.loads(raw) if raw else {}
        except (error.URLError, ssl.SSLError, http.client.IncompleteRead, ValueError) as exc:
            last_error = exc
            if attempt >= retries - 1:
                break
            time.sleep(1.5 * (attempt + 1))
    if last_error is not None:
        raise last_error
    return {}


def read_text(path: str) -> str:
    return Path(path).read_text("utf-8")


def read_b64(path: Path) -> str:
    return base64.b64encode(path.read_bytes()).decode("ascii")


def guess_content_type(title: str, summary: str) -> str:
    text = f"{title}\n{summary}".lower()
    if any(token in text for token in ["marido", "esposa", "casal", "namorado", "namorada"]):
        return "Relacionamento de casal"
    if any(token in text for token in ["dinheiro", "pagar", "r$", "dívida", "emprest", "conta"]):
        return "Conflito por dinheiro"
    if any(token in text for token in ["pegadinha", "troll", "zoa", "prank"]):
        return "Pegadinha"
    if any(token in text for token in ["segredo", "reviravolta", "arma plano", "engan", "trai"]):
        return "Golpe e reviravolta"
    if any(token in text for token in ["pregui", "escond", "偷吃", "偷懒", "esperteza"]):
        return "Esperteza cotidiana"
    return "Popular"


def import_case(
    opener: request.OpenerDirector,
    base_url: str,
    item: dict[str, Any],
    cover_path: Path,
) -> dict[str, Any]:
    script_json = load_json(Path(str(item["script_json_path"])))
    title = str(item.get("title") or script_json.get("title") or "").strip()
    summary = str(item.get("summary") or script_json.get("whole_video_summary") or "").strip()
    payload = {
        "entry_id": str(item["entry_id"]),
        "video_url": str(item.get("video_url") or ""),
        "html_content": read_text(str(item["html_path"])),
        "script_json": script_json,
        "cover_b64": read_b64(cover_path),
        "cover_mime": "image/png",
        "entry": {
            "entry_id": str(item["entry_id"]),
            "video_url": str(item.get("video_url") or ""),
            "title": title,
            "whole_video_summary": summary,
            "content_type": guess_content_type(title, summary),
            "content_type_source": "manual_batch_import",
            "content_type_reasoning": "Imported from merged PT script library with generated storyboard cover.",
            "content_type_confidence": "medium",
        },
    }
    return post_json(opener, f"{base_url.rstrip('/')}/api/admin/scripts/import", payload)


def main() -> int:
    parser = argparse.ArgumentParser(description="Import prepared Creator cases into kokocomedy/koko Creator admin.")
    parser.add_argument("--manifest", required=True)
    parser.add_argument("--base-url", default=os.environ.get("KOKO_CREATOR_BASE_URL", "http://127.0.0.1:10000"))
    parser.add_argument("--password", default=os.environ.get("KOKO_CREATOR_ADMIN_PASSWORD", ""))
    parser.add_argument("--cover-dir", required=True, help="Directory containing <entry_id>.png cover files.")
    parser.add_argument("--offset", type=int, default=0)
    parser.add_argument("--limit", type=int, default=0)
    parser.add_argument("--only-existing-covers", action="store_true", help="Skip items whose cover file is missing instead of counting them as failures.")
    parser.add_argument("--state-json", default="", help="Optional queue state file to update after import.")
    parser.add_argument("--report-json", default="")
    args = parser.parse_args()

    manifest = load_json(Path(args.manifest))
    selected = list(manifest.get("selected") or [])
    if args.offset > 0:
        selected = selected[args.offset:]
    if args.limit > 0:
        selected = selected[:args.limit]
    if not selected:
        raise SystemExit("No selected cases to import.")

    imported_ids: set[str] = set()
    state_items: list[dict[str, Any]] | None = None
    if args.state_json:
        state_path = Path(args.state_json)
        if state_path.exists():
            state = load_json(state_path)
            maybe_items = state.get("items") if isinstance(state, dict) else None
            if isinstance(maybe_items, list):
                state_items = maybe_items
                imported_ids = {
                    str(item.get("entry_id") or "")
                    for item in maybe_items
                    if isinstance(item, dict) and item.get("imported")
                }
    if imported_ids:
        selected = [item for item in selected if str(item.get("entry_id") or "") not in imported_ids]
    if not selected:
        raise SystemExit("No pending cases to import.")

    opener = build_opener()
    login_resp = post_json(opener, f"{args.base_url.rstrip('/')}/api/admin/login", {"password": args.password})
    if not login_resp.get("ok"):
        raise SystemExit(f"Login failed: {login_resp}")

    cover_dir = Path(args.cover_dir)
    results: list[dict[str, Any]] = []
    for item in selected:
        entry_id = str(item["entry_id"])
        cover_path = cover_dir / f"{entry_id}.png"
        if not cover_path.exists():
            if args.only_existing_covers:
                continue
            results.append({"entry_id": entry_id, "ok": False, "error": f"Missing cover: {cover_path}"})
            continue
        try:
            response = import_case(opener, args.base_url, item, cover_path)
            results.append({
                "entry_id": entry_id,
                "ok": bool(response.get("ok")),
                "share_url": response.get("share_url") or "",
                "response": response,
            })
        except Exception as exc:
            results.append({"entry_id": entry_id, "ok": False, "error": str(exc)})

    report = {
        "base_url": args.base_url,
        "selected_count": len(selected),
        "attempted_count": len(results),
        "success_count": sum(1 for item in results if item.get("ok")),
        "failed_count": sum(1 for item in results if not item.get("ok")),
        "results": results,
    }
    if args.state_json:
        state_path = Path(args.state_json)
        state = load_json(state_path) if state_path.exists() else {}
        items = state_items if state_items is not None else (state.get("items") if isinstance(state, dict) else None)
        if isinstance(items, list):
            result_map = {str(item.get("entry_id") or ""): item for item in results}
            for item in items:
                if not isinstance(item, dict):
                    continue
                entry_id = str(item.get("entry_id") or "")
                result = result_map.get(entry_id)
                if not result:
                    continue
                item["imported"] = bool(result.get("ok"))
                if result.get("ok"):
                    item["imported_at"] = "done"
                    item["share_url"] = str(result.get("share_url") or "")
                    item["last_error"] = ""
                else:
                    item["last_error"] = str(result.get("error") or "import failed")
            state["completed"] = sum(1 for item in items if isinstance(item, dict) and item.get("imported"))
            state["remaining"] = sum(1 for item in items if isinstance(item, dict) and not item.get("imported"))
        state_path.write_text(json.dumps(state, ensure_ascii=False, indent=2), encoding="utf-8")
    if args.report_json:
        Path(args.report_json).write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
