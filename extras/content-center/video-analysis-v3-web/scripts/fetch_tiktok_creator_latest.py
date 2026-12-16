#!/usr/bin/env python3
"""Fetch and normalize the latest TikTok posts for one or more creators via Apify.

The output schema is intentionally provider-neutral so the downstream analysis
pipeline does not depend on Clockworks/Apify field names.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


DEFAULT_ACTOR_ID = "clockworks~tiktok-profile-scraper"
DEFAULT_API_BASE = "https://api.apify.com/v2"


def clean_username(value: str) -> str:
    value = value.strip().rstrip("/")
    if "tiktok.com/@" in value:
        value = value.split("tiktok.com/@", 1)[1].split("/", 1)[0]
    return value.lstrip("@")


def first_value(item: dict[str, Any], *paths: str) -> Any:
    for path in paths:
        current: Any = item
        for key in path.split("."):
            if not isinstance(current, dict) or key not in current:
                current = None
                break
            current = current[key]
        if current is not None:
            return current
    return None


def iso_from_epoch(value: Any) -> str | None:
    if value in (None, ""):
        return None
    try:
        return datetime.fromtimestamp(float(value), timezone.utc).isoformat().replace("+00:00", "Z")
    except (TypeError, ValueError, OSError):
        return None


def normalize_item(item: dict[str, Any]) -> dict[str, Any] | None:
    if item.get("errorCode"):
        return None

    post_id = first_value(item, "id", "post_id", "aweme_id")
    username = first_value(item, "authorMeta.name", "authorMeta.uniqueId", "author.uniqueId", "username")
    if post_id is None or username is None:
        return None

    username = clean_username(str(username))
    published_at = first_value(item, "createTimeISO", "create_time_iso", "published_at")
    epoch = first_value(item, "createTime", "create_time", "timestamp")
    if not published_at:
        published_at = iso_from_epoch(epoch)

    canonical_url = first_value(item, "webVideoUrl", "url", "post_url")
    if not canonical_url:
        canonical_url = f"https://www.tiktok.com/@{username}/video/{post_id}"

    return {
        "platform": "tiktok",
        "creator_username": username,
        "post_id": str(post_id),
        "title": str(first_value(item, "text", "description", "title") or "").strip(),
        "published_at": published_at,
        "duration_seconds": first_value(item, "videoMeta.duration", "video.duration", "duration"),
        "post_url": canonical_url,
        "metrics": {
            "views": first_value(item, "playCount", "stats.playCount", "view_count"),
            "likes": first_value(item, "diggCount", "stats.diggCount", "like_count"),
            "comments": first_value(item, "commentCount", "stats.commentCount", "comment_count"),
            "shares": first_value(item, "shareCount", "stats.shareCount", "share_count"),
        },
        "raw_provider": "apify",
    }


def parse_datetime(value: Any) -> datetime:
    if not value:
        return datetime.min.replace(tzinfo=timezone.utc)
    text = str(value).replace("Z", "+00:00")
    try:
        parsed = datetime.fromisoformat(text)
        return parsed if parsed.tzinfo else parsed.replace(tzinfo=timezone.utc)
    except ValueError:
        return datetime.min.replace(tzinfo=timezone.utc)


def normalize_items(raw_items: list[dict[str, Any]], limit: int) -> list[dict[str, Any]]:
    normalized = [post for item in raw_items if (post := normalize_item(item)) is not None]
    normalized.sort(key=lambda post: parse_datetime(post.get("published_at")), reverse=True)

    counts: dict[str, int] = {}
    result: list[dict[str, Any]] = []
    for post in normalized:
        creator = post["creator_username"]
        if counts.get(creator, 0) >= limit:
            continue
        result.append(post)
        counts[creator] = counts.get(creator, 0) + 1
    return result


def call_apify(usernames: list[str], limit: int, token: str, actor_id: str) -> list[dict[str, Any]]:
    encoded_actor = urllib.parse.quote(actor_id, safe="~")
    query = urllib.parse.urlencode({"token": token})
    url = f"{DEFAULT_API_BASE}/acts/{encoded_actor}/run-sync-get-dataset-items?{query}"
    payload = {
        "profiles": usernames,
        "profileScrapeSections": ["videos"],
        "profileSorting": "latest",
        "resultsPerPage": limit,
        "excludePinnedPosts": True,
        "shouldDownloadVideos": False,
        "shouldDownloadCovers": False,
        "shouldDownloadSlideshowImages": False,
        "maxFollowersPerProfile": 0,
        "maxFollowingPerProfile": 0,
    }
    request = urllib.request.Request(
        url,
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(request, timeout=300) as response:
            data = json.load(response)
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode("utf-8", errors="replace")
        raise RuntimeError(f"Apify returned HTTP {exc.code}: {detail}") from exc
    except urllib.error.URLError as exc:
        raise RuntimeError(f"Could not reach Apify: {exc.reason}") from exc

    if not isinstance(data, list):
        raise RuntimeError("Unexpected Apify response: expected a dataset item array")
    return data


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("profiles", nargs="*", help="TikTok usernames or profile URLs")
    parser.add_argument("--limit", type=int, default=3, help="Latest posts per creator")
    parser.add_argument("--output", type=Path, default=None, help="Write normalized JSON here")
    parser.add_argument("--raw-json", type=Path, help="Normalize an existing Apify dataset JSON instead of calling the API")
    parser.add_argument("--actor-id", default=os.getenv("APIFY_TIKTOK_ACTOR_ID", DEFAULT_ACTOR_ID))
    return parser


def main() -> int:
    args = build_parser().parse_args()
    if args.limit < 1:
        raise SystemExit("--limit must be at least 1")

    if args.raw_json:
        raw_items = json.loads(args.raw_json.read_text(encoding="utf-8"))
        if not isinstance(raw_items, list):
            raise SystemExit("--raw-json must contain a JSON array")
    else:
        usernames = [clean_username(value) for value in args.profiles if clean_username(value)]
        if not usernames:
            raise SystemExit("Provide at least one profile or use --raw-json")
        token = os.getenv("APIFY_TOKEN")
        if not token:
            raise SystemExit("APIFY_TOKEN is required when calling Apify")
        raw_items = call_apify(usernames, args.limit, token, args.actor_id)

    result = {
        "fetched_at": datetime.now(timezone.utc).isoformat().replace("+00:00", "Z"),
        "provider": "apify",
        "actor_id": args.actor_id,
        "posts": normalize_items(raw_items, args.limit),
    }
    text = json.dumps(result, ensure_ascii=False, indent=2) + "\n"
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(text, encoding="utf-8")
    else:
        sys.stdout.write(text)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
