#!/usr/bin/env python3
"""Collect a reviewed TikTok shortlist for Koko's three comedy categories."""
from __future__ import annotations

import argparse
import csv
import getpass
import json
import re
import sys
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
WEB_ROOT = ROOT / "video-analysis-v3-web"
sys.path.insert(0, str(WEB_ROOT))

from content_radar import ContentRadar, normalize_apify_item  # noqa: E402


MIN_VIEWS = 500_000
MAX_DURATION_SECONDS = 120

PORTUGUESE_MARKERS = (
    "pegadinha", "trolagem", "trollagem", "marido", "esposa", "namorado",
    "namorada", "casal", "engraçado", "engracado", "reação", "reacao",
    "vídeosengraçados", "humorbr", "paravoce", "trolei", "minha", "meu",
    "você", "voce", "gente", "isso", "fica aí", "olha a reação",
)
SPANISH_MARKERS = (
    "broma", "bromita", "mejor amigo", "mis amigos", "asustando", "parati",
    "muchacho", "le digo", "una pequeña", "verdad", "amigos con",
)

CATEGORIES = {
    "couple_prank": {
        "label": "夫妻整蛊",
        "keywords": [
            "prank on my wife", "prank on my husband", "couple prank reaction",
            "boyfriend prank on girlfriend", "girlfriend prank on boyfriend",
            "wife husband prank at home", "pegadinha com esposa", "pegadinha com marido",
            "pegadinha de casal", "trollagem com namorado", "trollagem com namorada",
            "casal pegadinha reação",
        ],
        "required_groups": [
            ("couple", "wife", "husband", "boyfriend", "girlfriend", "spouse", "casal", "esposa", "marido", "namorado", "namorada"),
            ("prank", "troll", "reaction", "pegadinha", "trollagem", "reação", "reacao", "susto"),
        ],
        "exclude": ("school prank", "student prank", "public prank", "stranger prank", "prank compilation", "meme"),
    },
    "couple_daily": {
        "label": "夫妻日常",
        "keywords": [
            "funny married couple at home", "husband wife daily life comedy",
            "relatable couple comedy", "marriage humor skit", "couple daily routine funny",
            "boyfriend girlfriend relatable comedy", "funny wife husband conversation",
            "humor de casal em casa", "rotina de casal engraçada", "marido e mulher comédia",
            "casal vida cotidiana humor", "coisas de casal engraçado",
        ],
        "required_groups": [
            ("couple", "wife", "husband", "boyfriend", "girlfriend", "marriage", "married", "casal", "esposa", "marido", "namorado", "namorada"),
            ("funny", "comedy", "humor", "relatable", "daily", "routine", "home", "skit", "engraç", "rotina", "cotid", "casa", "comédia", "comedia"),
        ],
        "exclude": (
            "dance challenge", "school", "campus", "prank compilation", "relationship advice", "podcast",
            "meme", "catsoftiktok", "cat meme",
        ),
    },
    "friend_prank": {
        "label": "朋友整蛊",
        "keywords": [
            "prank on my best friend", "friends pranking each other", "best friend prank reaction",
            "pranking my roommate", "roommate prank reaction", "friend prank at home",
            "housemate prank", "hidden camera friend prank", "pegadinha com amigo",
            "pegadinha com melhor amigo", "trollagem com amigo", "pegadinha com colega de quarto",
            "prank on friend", "funny friend prank", "friend scare prank", "roommate scare prank",
            "prank war with friends", "scare my best friend", "pegadinha entre amigos",
            "trolando meu amigo", "susto no amigo", "pranked my best friend",
            "scaring my roommate", "scare prank on friend", "fake spider prank friend",
            "fake snake prank friend", "broma a mi amigo", "broma entre amigos",
            "asustando a mi amigo", "broma mejor amigo", "trollei meu amigo",
            "assustando meu amigo",
        ],
        "required_groups": [
            ("friend", "bestie", "roommate", "housemate", "mate", "amigo", "amiga", "colega de quarto", "parceiro"),
            ("prank", "troll", "reaction", "pegadinha", "trollagem", "reação", "reacao", "susto", "broma", "asust"),
        ],
        "exclude": (
            "girlfriend", "boyfriend", "wife", "husband", "namorada", "namorado", "esposa", "marido",
            "public prank", "stranger prank", "school", "student", "compilation", "use this to troll", "troll with your bestie",
            "5 pegadinhas pra fazer", "send it to a friend",
        ),
    },
}


def folded(value: object) -> str:
    return str(value or "").casefold()


def is_portuguese(post: dict) -> bool:
    text = " ".join([
        folded(post.get("caption")),
        " ".join(folded(value) for value in post.get("hashtags") or []),
    ])
    portuguese_hits = sum(term in text for term in PORTUGUESE_MARKERS)
    spanish_hits = sum(term in text for term in SPANISH_MARKERS)
    return portuguese_hits >= 2 and portuguese_hits > spanish_hits


def eligible(post: dict, config: dict) -> bool:
    duration = float(post.get("duration_seconds") or 0)
    if duration <= 0 or duration >= MAX_DURATION_SECONDS:
        return False
    text = " ".join([
        folded(post.get("caption")),
        " ".join(folded(value) for value in post.get("hashtags") or []),
    ])
    if any(term in text for term in config["exclude"]):
        return False
    return all(any(term in text for term in group) for group in config["required_groups"])


def load_excluded_ids(paths: list[Path]) -> set[str]:
    excluded: set[str] = set()
    for path in paths:
        if path.suffix.lower() == ".csv":
            with path.open(encoding="utf-8-sig") as handle:
                excluded.update(str(row.get("post_id") or "").strip() for row in csv.DictReader(handle))
            continue
        payload = json.loads(path.read_text(encoding="utf-8"))
        items = payload.get("videos") if isinstance(payload, dict) else payload
        if isinstance(items, list):
            for item in items:
                if isinstance(item, dict):
                    excluded.add(str(item.get("post_id") or item.get("videoId") or item.get("id") or "").strip())
    return {value.removeprefix("tiktok:") for value in excluded if value}


def parse_verified_items(items: object) -> dict[str, dict]:
    if not isinstance(items, list):
        raise RuntimeError("Apify exact-video verification returned a non-list response")
    verified: dict[str, dict] = {}
    for item in items:
        if not isinstance(item, dict) or item.get("errorCode"):
            continue
        post_id = str(item.get("id") or item.get("videoId") or item.get("aweme_id") or "").strip()
        username = str(
            item.get("authorUsername")
            or (item.get("authorMeta") or {}).get("name")
            or (item.get("authorMeta") or {}).get("uniqueId")
            or item.get("authorUniqueId")
            or ""
        ).strip().lstrip("@")
        views = int(item.get("playCount") or item.get("views") or ((item.get("stats") or {}).get("playCount") or 0))
        duration = float(
            item.get("duration")
            or (item.get("videoMeta") or {}).get("duration")
            or (item.get("video") or {}).get("duration")
            or 0
        )
        if post_id and username and views >= MIN_VIEWS and 0 < duration < MAX_DURATION_SECONDS:
            verified[post_id] = {
                "username": username,
                "views": views,
                "duration_seconds": duration,
                "raw": item,
            }
    return verified


def fetch_verification_dataset(token: str, dataset_id: str) -> dict[str, dict]:
    query = urllib.parse.urlencode({"clean": "true", "format": "json", "limit": 1000})
    endpoint = f"https://api.apify.com/v2/datasets/{urllib.parse.quote(dataset_id, safe='')}/items?{query}"
    request = urllib.request.Request(endpoint, headers={"Authorization": f"Bearer {token}"})
    with urllib.request.urlopen(request, timeout=90) as response:
        return parse_verified_items(json.load(response))


def verify_public_videos(token: str, urls: list[str]) -> dict[str, dict]:
    """Re-fetch exact public posts; only returned posts count as live."""
    actor = urllib.parse.quote("coregent~tiktok-video-scraper", safe="~")
    query = urllib.parse.urlencode({"timeout": 300})
    endpoint = f"https://api.apify.com/v2/acts/{actor}/run-sync-get-dataset-items?{query}"
    payload = {
        "videos": urls,
        "maxVideos": len(urls),
        "shouldDownloadVideos": False,
    }
    request = urllib.request.Request(
        endpoint,
        data=json.dumps(payload).encode("utf-8"),
        headers={"Authorization": f"Bearer {token}", "Content-Type": "application/json"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(request, timeout=360) as response:
            items = json.load(response)
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode("utf-8", errors="replace")[:800]
        raise RuntimeError(f"Apify exact-video verification failed ({exc.code}): {detail}") from exc
    return parse_verified_items(items)


def quality_key(post: dict) -> tuple:
    metrics = post.get("metrics") or {}
    views = int(metrics.get("views") or 0)
    likes = int(metrics.get("likes") or 0)
    comments = int(metrics.get("comments") or 0)
    shares = int(metrics.get("shares") or 0)
    engagement = (likes + comments * 2 + shares * 3) / max(views, 1)
    return (engagement, views)


def compact(post: dict, category: str, label: str) -> dict:
    metrics = post.get("metrics") or {}
    return {
        "category": category,
        "category_label": label,
        "creator_username": post.get("creator_username", ""),
        "post_id": post.get("post_id", ""),
        "caption": post.get("caption", ""),
        "published_at": post.get("published_at", ""),
        "duration_seconds": post.get("duration_seconds", 0),
        "views": int(metrics.get("views") or 0),
        "likes": int(metrics.get("likes") or 0),
        "comments": int(metrics.get("comments") or 0),
        "shares": int(metrics.get("shares") or 0),
        "matched_keyword": post.get("matched_keyword", ""),
        "post_url": post.get("post_url", ""),
        "thumbnail_url": post.get("thumbnail_url", ""),
    }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--target", type=int, default=20)
    parser.add_argument("--max-results", type=int, default=180)
    parser.add_argument("--output", type=Path)
    parser.add_argument("--exclude", type=Path, action="append", default=[])
    parser.add_argument("--reuse-raw-dir", type=Path)
    parser.add_argument("--verification-dataset-id", default="")
    parser.add_argument("--resume", action="store_true", help="Reuse any category raw files already present in --output")
    parser.add_argument("--categories", nargs="+", choices=tuple(CATEGORIES), default=list(CATEGORIES))
    parser.add_argument("--language", choices=("portuguese", "any"), default="portuguese")
    args = parser.parse_args()

    token = getpass.getpass("Apify token: ").strip()
    if not token:
        raise SystemExit("Missing Apify token")

    stamp = datetime.now(timezone.utc).strftime("%Y%m%d")
    output_dir = args.output or ROOT / "outputs" / f"tiktok_three_categories_{stamp}"
    output_dir.mkdir(parents=True, exist_ok=True)
    radar = ContentRadar(output_dir / "scratch-state.json")
    selected_categories = {category: CATEGORIES[category] for category in args.categories}

    excluded_ids = load_excluded_ids(args.exclude)
    used_ids: set[str] = {f"tiktok:{post_id}" for post_id in excluded_ids}
    all_selected: list[dict] = []
    report: dict[str, dict] = {}
    ranked_by_category: dict[str, list[dict]] = {}
    for category, config in selected_categories.items():
        existing_raw_path = output_dir / f"{category}_raw.json"
        if args.reuse_raw_dir:
            raw = json.loads((args.reuse_raw_dir / f"{category}_raw.json").read_text(encoding="utf-8"))
        elif args.resume and existing_raw_path.exists():
            raw = json.loads(existing_raw_path.read_text(encoding="utf-8"))
        else:
            raw = radar._call_apify(
                token,
                keywords=config["keywords"],
                max_results=args.max_results,
                lookback="any",
                min_views=MIN_VIEWS,
            )
        normalized = [post for item in raw if (post := normalize_apify_item(item)) is not None]
        candidates = [
            post for post in normalized
            if int((post.get("metrics") or {}).get("views") or 0) >= MIN_VIEWS
            and post["id"] not in used_ids
            and eligible(post, config)
            and (args.language == "any" or is_portuguese(post))
        ]
        unique = {post["id"]: post for post in candidates}
        ranked = sorted(unique.values(), key=quality_key, reverse=True)
        verification_pool = ranked[: max(args.target * 3, 50)]
        ranked_by_category[category] = verification_pool
        used_ids.update(post["id"] for post in verification_pool)
        report[category] = {
            "label": config["label"],
            "keywords": config["keywords"],
            "raw_count": len(raw),
            "normalized_count": len(normalized),
            "eligible_unique_count": len(ranked),
            "verification_pool_count": len(verification_pool),
        }
        (output_dir / f"{category}_raw.json").write_text(json.dumps(raw, ensure_ascii=False, indent=2), encoding="utf-8")

    verification_urls = [post["post_url"] for posts in ranked_by_category.values() for post in posts]
    verified = (
        fetch_verification_dataset(token, args.verification_dataset_id)
        if args.verification_dataset_id
        else verify_public_videos(token, verification_urls)
    )
    (output_dir / "verification_raw.json").write_text(
        json.dumps([item["raw"] for item in verified.values()], ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    verified_at = datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")
    final_used_ids: set[str] = set(excluded_ids)
    for category, config in selected_categories.items():
        selected: list[dict] = []
        for post in ranked_by_category[category]:
            post_id = str(post.get("post_id") or "")
            live = verified.get(post_id)
            if not live or post_id in final_used_ids:
                continue
            expected_username = folded(post.get("creator_username")).lstrip("@")
            live_username = folded(live["username"]).lstrip("@")
            if expected_username != live_username:
                continue
            post["metrics"]["views"] = live["views"]
            post["duration_seconds"] = live["duration_seconds"]
            selected.append(post)
            final_used_ids.add(post_id)
            if len(selected) >= args.target:
                break
        rows = [compact(post, category, config["label"]) for post in selected]
        for row in rows:
            row["verification"] = "exact_video_refetch_ok"
            row["verified_at"] = verified_at
        all_selected.extend(rows)
        report[category]["exact_verified_count"] = sum(
            1 for post in ranked_by_category[category] if str(post.get("post_id") or "") in verified
        )
        report[category]["selected_count"] = len(rows)

    payload = {
        "generated_at": datetime.now(timezone.utc).isoformat().replace("+00:00", "Z"),
        "platform": "TikTok",
        "minimum_views": MIN_VIEWS,
        "maximum_duration_seconds_exclusive": MAX_DURATION_SECONDS,
        "language": args.language,
        "target_per_category": args.target,
        "excluded_previous_video_count": len(excluded_ids),
        "verification": "Exact post re-fetch through Apify coregent/tiktok-video-scraper; author, ID, >=500k views, and duration <120 seconds matched.",
        "report": report,
        "videos": all_selected,
    }
    (output_dir / "shortlist.json").write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    fields = list(all_selected[0]) if all_selected else ["category", "category_label", "post_url"]
    with (output_dir / "shortlist.csv").open("w", newline="", encoding="utf-8-sig") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields)
        writer.writeheader()
        writer.writerows(all_selected)
    with (output_dir / "links.txt").open("w", encoding="utf-8") as handle:
        for category in selected_categories:
            label = selected_categories[category]["label"]
            handle.write(f"## {label}\n")
            for row in all_selected:
                if row["category"] == category:
                    handle.write(f"{row['post_url']}\n")
            handle.write("\n")
    print(json.dumps({"output_dir": str(output_dir), "report": report, "total": len(all_selected)}, ensure_ascii=False))
    return 0 if all(item["selected_count"] >= args.target for item in report.values()) else 2


if __name__ == "__main__":
    raise SystemExit(main())
