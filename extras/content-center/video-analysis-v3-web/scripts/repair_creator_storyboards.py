#!/usr/bin/env python3
from __future__ import annotations

import argparse
import os
import base64
import http.client
import importlib.util
import json
import math
import ssl
import subprocess
import time
from http.cookiejar import CookieJar
from pathlib import Path
from typing import Any
from urllib import error, request

from PIL import Image, ImageOps


REPO_ROOT = Path(__file__).resolve().parents[2]
APP_PATH = REPO_ROOT / "video-analysis-v3-web" / "app.py"
REMOTE_CACHE = REPO_ROOT / "tmp_remote_creator_scripts.json"


def load_app_module():
    spec = importlib.util.spec_from_file_location("koko_creator_app", APP_PATH)
    if spec is None or spec.loader is None:
        raise RuntimeError(f"Unable to load app module from {APP_PATH}")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def load_json(path: Path) -> Any:
    return json.loads(path.read_text("utf-8"))


def build_opener() -> request.OpenerDirector:
    jar = CookieJar()
    context = ssl.create_default_context()
    opener = request.build_opener(
        request.HTTPSHandler(context=context),
        request.HTTPCookieProcessor(jar),
        request.ProxyHandler({}),
    )
    opener.addheaders = [
        ("User-Agent", "Codex Creator Repair/1.0"),
        ("Accept", "application/json"),
        ("Accept-Encoding", "identity"),
        ("Connection", "close"),
    ]
    return opener


def read_response_chunks(response) -> bytes:
    chunks: list[bytes] = []
    while True:
        try:
            chunk = response.read(32768)
        except http.client.IncompleteRead as exc:
            chunk = bytes(exc.partial or b"")
        if not chunk:
            break
        chunks.append(chunk)
    return b"".join(chunks)


def post_json(opener: request.OpenerDirector, url: str, payload: dict[str, Any], *, retries: int = 3) -> dict[str, Any]:
    body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    req = request.Request(url, data=body, method="POST")
    req.add_header("Content-Type", "application/json; charset=utf-8")
    last_error: Exception | None = None
    for attempt in range(retries):
        try:
            with opener.open(req, timeout=120) as resp:
                raw = read_response_chunks(resp).decode("utf-8", errors="ignore")
            return json.loads(raw) if raw else {}
        except (error.URLError, ssl.SSLError, http.client.IncompleteRead, ValueError) as exc:
            last_error = exc
            if attempt >= retries - 1:
                break
            time.sleep(1.5 * (attempt + 1))
    if last_error is not None:
        raise last_error
    return {}


def fetch_remote_entries(base_url: str, password: str) -> list[dict[str, Any]]:
    opener = build_opener()
    login_resp = post_json(opener, f"{base_url.rstrip('/')}/api/admin/login", {"password": password})
    if not login_resp.get("ok"):
        raise RuntimeError(f"Login failed: {login_resp}")
    req = request.Request(f"{base_url.rstrip('/')}/api/admin/scripts?limit=500", method="GET")
    with opener.open(req, timeout=180) as resp:
        raw = read_response_chunks(resp).decode("utf-8", errors="ignore")
    payload = json.loads(raw)
    entries = payload.get("entries") if isinstance(payload, dict) else None
    if not isinstance(entries, list):
        raise RuntimeError("Remote scripts response did not include entries.")
    REMOTE_CACHE.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    return [entry for entry in entries if isinstance(entry, dict)]


def parse_seconds(text: str) -> float:
    value = str(text or "").strip()
    if not value:
        return 0.0
    parts = value.split(":")
    try:
        nums = [float(part) for part in parts]
    except Exception:
        return 0.0
    if len(nums) == 3:
        return nums[0] * 3600 + nums[1] * 60 + nums[2]
    if len(nums) == 2:
        return nums[0] * 60 + nums[1]
    if len(nums) == 1:
        return nums[0]
    return 0.0


def extract_duration_from_rows(script_json: dict[str, Any]) -> float:
    rows = script_json.get("rows") or []
    max_end = 0.0
    for row in rows:
        if not isinstance(row, dict):
            continue
        time_text = str(row.get("time") or "").strip()
        if "-" in time_text:
            _, end = time_text.split("-", 1)
            max_end = max(max_end, parse_seconds(end))
        else:
            max_end = max(max_end, parse_seconds(time_text))
    return max(max_end, 12.0)


def content_url_from_video(app, video_url: str) -> str:
    metadata = app.fetch_kwai_light_metadata(video_url)
    content_url = str(metadata.get("content_url") or "").strip()
    return content_url or video_url


def ffmpeg_bin() -> str:
    import imageio_ffmpeg  # type: ignore
    return imageio_ffmpeg.get_ffmpeg_exe()


def extract_frames(source_path: Path, duration_seconds: float, frame_dir: Path, *, frame_count: int = 9) -> list[Path]:
    frame_dir.mkdir(parents=True, exist_ok=True)
    duration = max(duration_seconds, 12.0)
    start = min(0.5, duration * 0.05)
    end = max(duration - 0.6, start + 0.1)
    if end <= start:
        end = duration
    if frame_count == 1:
        timestamps = [duration * 0.5]
    else:
        step = (end - start) / max(frame_count - 1, 1)
        timestamps = [start + step * idx for idx in range(frame_count)]
    out_paths: list[Path] = []
    for idx, ts in enumerate(timestamps, start=1):
        out_path = frame_dir / f"frame_{idx:02d}.jpg"
        cmd = [
            ffmpeg_bin(),
            "-y",
            "-ss",
            f"{max(ts, 0):.2f}",
            "-i",
            str(source_path),
            "-frames:v",
            "1",
            "-vf",
            "scale=520:-1",
            str(out_path),
        ]
        result = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
        if result.returncode == 0 and out_path.exists() and out_path.stat().st_size > 0:
            out_paths.append(out_path)
    if not out_paths:
        raise RuntimeError("No frames were extracted from source video.")
    while len(out_paths) < frame_count:
        out_paths.append(out_paths[-1])
    return out_paths[:frame_count]


def compose_storyboard_grid(frame_paths: list[Path], output_path: Path) -> None:
    cell = 340
    gap = 16
    margin = 18
    canvas_size = margin * 2 + cell * 3 + gap * 2
    canvas = Image.new("RGB", (canvas_size, canvas_size), "white")
    for idx, frame_path in enumerate(frame_paths[:9]):
        image = Image.open(frame_path).convert("RGB")
        fitted = ImageOps.cover(image, (cell, cell), method=Image.Resampling.LANCZOS)
        x = margin + (idx % 3) * (cell + gap)
        y = margin + (idx // 3) * (cell + gap)
        canvas.paste(fitted, (x, y))
    canvas.save(output_path, format="PNG")


def repair_cover(app, entry_id: str, video_url: str, script_json: dict[str, Any], output_dir: Path) -> Path:
    content_url = content_url_from_video(app, video_url)
    source_path = app.ensure_filter_source_video(content_url, output_dir)
    duration_seconds = extract_duration_from_rows(script_json)
    frame_dir = output_dir / "storyboard_frames_real"
    frame_paths = extract_frames(source_path, duration_seconds, frame_dir, frame_count=9)
    cover_path = output_dir / "storyboard_cover.png"
    preview_path = output_dir / "storyboard_preview.png"
    compose_storyboard_grid(frame_paths, cover_path)
    preview_path.write_bytes(cover_path.read_bytes())
    app.save_storyboard_state(
        entry_id,
        prompt="real video contact sheet",
        preview_name=preview_path.name,
        cover_name=cover_path.name,
        model="video_contact_sheet",
    )
    return cover_path


def import_case(
    opener: request.OpenerDirector,
    base_url: str,
    remote_entry: dict[str, Any],
    script_json: dict[str, Any],
    html_content: str,
    cover_path: Path,
) -> dict[str, Any]:
    payload = {
        "entry_id": str(remote_entry["entry_id"]),
        "video_url": str(remote_entry.get("video_url") or ""),
        "html_content": html_content,
        "script_json": script_json,
        "cover_b64": base64.b64encode(cover_path.read_bytes()).decode("ascii"),
        "cover_mime": "image/png",
        "cover_model": "video_contact_sheet",
        "entry": {
            "entry_id": str(remote_entry["entry_id"]),
            "video_url": str(remote_entry.get("video_url") or ""),
            "title": str(remote_entry.get("title") or script_json.get("title") or ""),
            "whole_video_summary": str(remote_entry.get("summary") or script_json.get("whole_video_summary") or ""),
            "content_type": str(remote_entry.get("content_type") or "待分类"),
            "content_type_source": "repair_batch",
            "content_type_reasoning": "Repaired storyboard cover with real video contact sheet.",
            "content_type_confidence": "high",
            "published": bool(remote_entry.get("published", True)),
        },
    }
    return post_json(opener, f"{base_url.rstrip('/')}/api/admin/scripts/import", payload)


def main() -> int:
    parser = argparse.ArgumentParser(description="Repair Creator storyboard covers with real video contact sheets.")
    parser.add_argument("--base-url", default=os.environ.get("KOKO_CREATOR_BASE_URL", "http://127.0.0.1:10000"))
    parser.add_argument("--password", default=os.environ.get("KOKO_CREATOR_ADMIN_PASSWORD", ""))
    parser.add_argument("--id", action="append", default=[])
    parser.add_argument("--limit", type=int, default=1)
    parser.add_argument("--report-json", default="")
    parser.add_argument("--remote-json", default=str(REMOTE_CACHE))
    parser.add_argument("--use-remote-cache", action="store_true")
    parser.add_argument("--cover-file", default="", help="Optional explicit local cover png/jpg to upload for all selected ids.")
    args = parser.parse_args()

    app = load_app_module()
    remote_path = Path(args.remote_json)
    if args.use_remote_cache and remote_path.exists():
        payload = load_json(remote_path)
        remote_entries = [entry for entry in payload.get("entries", []) if isinstance(entry, dict)]
    else:
        remote_entries = fetch_remote_entries(args.base_url, args.password)
    remote_by_id = {str(entry.get("entry_id") or ""): entry for entry in remote_entries}

    target_ids = [value.strip() for value in args.id if value.strip()]
    if not target_ids:
        local_ids: list[str] = []
        for result_dir in sorted(app.RESULTS_ROOT.iterdir()):
            if not result_dir.is_dir():
                continue
            if (result_dir / "storyboard_image_raw_local.json").exists():
                local_ids.append(result_dir.name)
        target_ids = [entry_id for entry_id in local_ids if entry_id in remote_by_id]
    if args.limit > 0:
        target_ids = target_ids[:args.limit]
    if not target_ids:
        raise SystemExit("No target scripts selected.")

    opener = build_opener()
    login_resp = post_json(opener, f"{args.base_url.rstrip('/')}/api/admin/login", {"password": args.password})
    if not login_resp.get("ok"):
        raise SystemExit(f"Login failed: {login_resp}")

    results: list[dict[str, Any]] = []
    for entry_id in target_ids:
        remote_entry = remote_by_id.get(entry_id)
        if not remote_entry:
            results.append({"entry_id": entry_id, "ok": False, "error": "Remote entry not found."})
            continue
        output_dir = app.RESULTS_ROOT / entry_id
        json_path = output_dir / "script_table_pt.json"
        html_path = output_dir / "script_table_pt.html"
        if not json_path.exists() or not html_path.exists():
            results.append({"entry_id": entry_id, "ok": False, "error": "Local PT script files missing."})
            continue
        script_json = load_json(json_path)
        try:
            explicit_cover = Path(args.cover_file).expanduser() if args.cover_file else None
            if explicit_cover and explicit_cover.exists():
                cover_path = output_dir / "storyboard_cover.png"
                preview_path = output_dir / "storyboard_preview.png"
                cover_path.write_bytes(explicit_cover.read_bytes())
                preview_path.write_bytes(explicit_cover.read_bytes())
                app.save_storyboard_state(
                    entry_id,
                    prompt="image2 storyboard manual upload",
                    preview_name=preview_path.name,
                    cover_name=cover_path.name,
                    model="image2_storyboard_manual",
                )
            else:
                cover_path = repair_cover(app, entry_id, str(remote_entry.get("video_url") or ""), script_json, output_dir)
            response = import_case(
                opener,
                args.base_url,
                remote_entry,
                script_json,
                html_path.read_text("utf-8"),
                cover_path,
            )
            results.append({
                "entry_id": entry_id,
                "ok": bool(response.get("ok")),
                "share_url": response.get("share_url") or f"{args.base_url.rstrip('/')}/script/{entry_id}",
                "cover_path": str(cover_path),
                "response": response,
            })
        except Exception as exc:
            results.append({"entry_id": entry_id, "ok": False, "error": str(exc)})

    report = {
        "base_url": args.base_url,
        "selected_count": len(target_ids),
        "success_count": sum(1 for item in results if item.get("ok")),
        "failed_count": sum(1 for item in results if not item.get("ok")),
        "results": results,
    }
    if args.report_json:
        Path(args.report_json).write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0 if report["failed_count"] == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
