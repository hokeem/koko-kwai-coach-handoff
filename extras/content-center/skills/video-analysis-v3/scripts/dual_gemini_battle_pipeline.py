#!/usr/bin/env python3
"""Run two independent Gemini video analyses with a text-only moderator."""
from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from hybrid_v2_pipeline import (
    run_media_probe,
    run_text_json_prompt,
    run_video_json_prompt,
)


SCRIPT_DIR = Path(__file__).resolve().parent
V3_ROOT = SCRIPT_DIR.parent
REPO_ROOT = V3_ROOT.parent.parent
V2_RENDER = REPO_ROOT / "skills" / "video-analysis-v2-skill" / "scripts" / "render_script_table.py"

ANALYST_PROMPT = """你是 Koko 的巴西短视频事实分析员。请同时根据视频中的画面、葡萄牙语对白、旁白、环境音、字幕和时间顺序，独立还原视频内容。

你的任务是记录视频证据和剧情结构，不是改编剧本，也不是猜测隐藏剧情。

分析原则：
1. 覆盖完整视频，明确起因、推进、关键变化、结果和笑点落点。
2. 记录稳定出现的人物，并保持人物编号前后一致。
3. 夫妻、情侣、朋友、家人、同事等关系必须给出依据。只能判断为熟人或无法判断时，必须保留不确定。
4. 对白按说话人和时间段记录，保留葡萄牙语原文并忠实翻译成中文。听不清时不得补写。
5. 动作、道具和地点必须来自画面、字幕或音频证据。
6. 不要因为巴西短视频常见夫妻或整蛊题材，就提前认定人物关系和情节。
7. 可以参考常见模式，但只能在证据支持时使用：夫妻日常冲突、权力反转、抓包、调情、亲密需求错位；朋友或家人整蛊；道具机关、掉包、诱饵、误会和结尾揭示；家里、乡村院子、城市街道、酒馆、工地、商店。
8. 区分视频明确呈现的事实和根据情节推测的解释。
9. 每个核心判断都给出时间段和可核查证据。
10. 不要把画面字幕中的第一人称经历自动当成画面人物的真实经历；先判断字幕是否是段子设定、模因文案或反差说明。
11. 输出严格 JSON，不添加 JSON 之外的文字。
12. 严格区分可见姿势和动作目的：“双脚在水桶中”不自动等于降温、治疗或泡脚；“手机靠近脸部”不自动等于听或录语音。目的没有对白、字幕或明确动作链支持时，只写可见事实。

输出结构：
{
  "route": "audio-sop/keyframe-sop",
  "audio_information_score": "0/10 到 10/10",
  "story_spine": {
    "cause": "",
    "development": "",
    "turning_point": "",
    "outcome": "",
    "one_sentence_summary": ""
  },
  "characters": [{
    "id": "P1",
    "visible_description": "",
    "role": "丈夫/妻子/朋友/人物A/unknown",
    "relationship_confidence": 0.0,
    "evidence": [{"time": "00:00-00:05", "fact": ""}]
  }],
  "timeline": [{
    "start": "00:00",
    "end": "00:06",
    "characters": ["P1"],
    "location": "",
    "visible_action": "",
    "dialogue_original": "",
    "dialogue_zh": "",
    "on_screen_text_original": "",
    "on_screen_text_zh": "",
    "story_function": "起因/推进/反转/结果",
    "confidence": 0.0
  }],
  "mechanism": {
    "genre": "",
    "setup": "",
    "audience_expectation": "",
    "violation_or_reversal": "",
    "payoff": ""
  },
  "taxonomy_candidates": {
    "relationship": [],
    "format": [],
    "location": [],
    "content": []
  },
  "uncertain_claims": [{
    "claim": "",
    "reason": "",
    "relevant_time": ""
  }],
  "coverage": {
    "video_start_covered": true,
    "video_end_covered": true,
    "missing_ranges": []
  }
}
"""

MODERATOR_PROMPT = """你是 Koko 视频理解流程的主持人和质量审核员。你不能查看原始视频，只能根据两位独立分析员提交的结构化结果检查完整性、内部逻辑和分歧。

职责：
1. 检查每份结果是否包含人物、地点、起因、推进、转折和结果。
2. 检查人物编号、关系、时间线、字幕解释和因果是否前后一致。
3. 将差异分成 equivalent、complementary、conflict、unsupported 或 missing。
4. 不得因为某份故事更顺就断定其视频事实正确。
5. 对无法从文本判断的关键事实，分别向分析员提出具体问题，要求引用已有时间点、对白、字幕、画面或声音证据。
6. 不要把另一位分析员的答案作为正确答案告诉被质询者。
7. 重点检查：字幕是否被误当成真实人物经历；人物关系是否越界；结果是否真的出现在视频中；笑点是否被误写成严肃情绪。
8. 即使两份结果高度一致，也必须分别向 candidate_1 和 candidate_2 提出至少一个验证问题，要求各自证明最高风险的核心解释。不能用“一致”代替证据审核。
9. “双方都这么写”不等于独立证据。流泪、哭泣、咳嗽、打喷嚏、晕倒、亲吻、击打、偷盗等瞬时具体动作，如果不能从两份结果的具体时间证据中相互印证，必须质询并将 video_recheck_required 设为 true。
10. 当质询要求分析员补充初次结果中未记录的视觉动作或更细时间点时，必须将 video_recheck_required 设为 true，不得让其凭记忆补写。
11. 主动检查“可见姿势被写成动作目的”：例如脚在水桶中被写成降温/治疗，手机靠近脸部被写成听/录语音。没有独立证据时必须质询或要求改成中性姿势描述。
12. 只要生成了验证问题，status 就写 challenge_required；双方完成回复后再由最终审核员决定是否通过。

输出严格 JSON：
{
  "quality": {
    "candidate_1": {"complete": true, "issues": []},
    "candidate_2": {"complete": true, "issues": []}
  },
  "agreements": [],
  "differences": [{
    "id": "D1",
    "category": "relationship/action/dialogue/subtitle/outcome/causality",
    "time": "00:00-00:05",
    "candidate_1_claim": "",
    "candidate_2_claim": "",
    "type": "conflict",
    "importance": "core/supporting/minor"
  }],
  "questions_for_candidate_1": [{
    "difference_id": "D1",
    "question": "",
    "required_evidence": ["时间点", "可见动作", "原始对白或字幕"],
    "video_recheck_required": false
  }],
  "questions_for_candidate_2": [],
  "status": "ready/challenge_required",
  "reason": ""
}
"""

RESPONSE_PROMPT = """你正在回应 Koko 审核员对你第一次视频分析提出的问题。请依据你的初次分析独立回答，不要猜测另一位分析员的答案。

要求：
1. 只能引用初次分析中已有的画面、对白、声音、字幕和时间点。
2. 每个问题选择 maintain、revise 或 uncertain。
3. maintain 和 revise 都必须给出具体证据。
4. 如果原判断把推测写成事实，必须降级为不确定。
5. 不要为了让故事完整而补写视频中没有的内容。
6. 输出修改字段；完全没有变化的字段无需重写。

输出严格 JSON：
{
  "responses": [{
    "difference_id": "D1",
    "decision": "maintain/revise/uncertain",
    "answer": "",
    "evidence": [{
      "time": "00:00-00:05",
      "modality": "visual/audio/dialogue/subtitle",
      "observation": ""
    }],
    "confidence": 0.0
  }],
  "patch": {
    "story_spine": {},
    "characters": [],
    "timeline": []
  },
  "needs_video_recheck": false
}
"""

VIDEO_RECHECK_PROMPT = """你正在回应 Koko 审核员对你第一次视频分析提出的问题。原始视频已再次提供给你，请重新检查问题指定的时间段。

要求：
1. 重新查看相关画面、对白、声音和字幕，不要只重复初次答案。
2. 每个问题选择 maintain、revise 或 uncertain。
3. maintain 和 revise 都必须给出具体时间证据。
4. 区分字幕中的段子设定与画面能够证明的真实事件。
5. 无法确认时必须选择 uncertain，不要为了完成故事而补写。
6. 输出严格 JSON，结构如下：
{
  "responses": [{
    "difference_id": "D1",
    "decision": "maintain/revise/uncertain",
    "answer": "",
    "evidence": [{
      "time": "00:00-00:05",
      "modality": "visual/audio/dialogue/subtitle",
      "observation": ""
    }],
    "confidence": 0.0
  }],
  "patch": {
    "story_spine": {},
    "characters": [],
    "timeline": []
  },
  "needs_video_recheck": false
}
"""

VERDICT_PROMPT = """你是 Koko 视频理解流程的最终审核员。你会收到两份初次分析、分歧清单，以及两位分析员的答辩与修订。你不能查看视频。

规则：
1. 逐项处理分歧，不要给整份答案简单选一个赢家。
2. 双方一致且证据完整，接受共同结论。
3. 一方有具体时间证据，另一方只有推测，采用有证据的一方。
4. 双方内容互补且不冲突，合并。
5. 双方仍然冲突且文本无法裁定，使用中性表达并标记待人工确认。
6. 不允许为了剧情通顺创造新事实。
7. 最终故事必须回答：谁在什么地方，因为何事做了什么，事情如何发展，最终发生了什么。
8. 人物关系证据不足时使用人物A、人物B。
9. 区分“可观察事实”与“情绪/生理解释”：擦脸不等于擦泪，低头不等于咳嗽或打喷嚏，表情紧绷不等于悲伤。
10. 对流泪、哭泣、咳嗽、打喷嚏等瞬时动作，只有在两份初始分析均给出可对齐的时间证据，或某位分析员使用原视频二次复核并提供明确时点后，才能进入 accepted_facts。否则改为中性可观察描述，并写入 blocked_claims。
11. 答辩如未重新查看视频，不能把初次结果中没有的细节当成新证据。
12. 不得从单一姿势推导目的：脚在水桶中只能证明脚在水桶中，手机靠近脸部只能证明手机位置。除非对白、字幕或连续动作链证明降温、治疗、听语音或录语音，否则不得写入因果。

输出严格 JSON：
{
  "accepted_facts": [],
  "resolved_differences": [{
    "difference_id": "D1",
    "resolution": "candidate_1/candidate_2/merged/uncertain",
    "accepted_claim": "",
    "reason": ""
  }],
  "final_story_spine": {
    "cause": "",
    "development": "",
    "turning_point": "",
    "outcome": "",
    "one_sentence_summary": ""
  },
  "final_characters": [],
  "final_timeline": [],
  "unresolved_issues": [],
  "blocked_claims": [],
  "quality_score": {
    "coverage": 0,
    "character_consistency": 0,
    "causal_coherence": 0,
    "evidence_quality": 0
  },
  "decision": "approved/approved_with_uncertainty/human_review"
}
"""

FINAL_SCRIPT_PROMPT = """你是 Koko Creator 的脚本成品编辑。根据最终审核结果和完整分析记录，生成可直接入库的中文脚本。必须保留所有规定字段，不得删除空字段或审计字段。

要求：
1. title 是人物 + 核心冲突 + 结局/包袱的完整钩子句。
2. whole_video_summary 按起因、推进、结果写成 60-120 个中文字符的具体概述。
3. core_viral_points 保留 1-3 项短爆点。
4. replaceable_parts 保留 1-3 项可直接替换的元素。
5. rows 按剧情 beat 写 5-8 格；极短且单一动作的视频可以少于 5 格，禁止为了凑数编造情节。
6. visual_content 只能写地点、人物代号和必要道具，目标不超过24个中文字符；禁止写人物衣着、外貌和完整句子。action 写动作和情绪推进；dialogue_or_audio 忠实翻译并保留说话人。
7. 对 unresolved_issues 中的问题使用保守表达。
8. blocked_claims 和未经二次视频核验的瞬时动作，不得写入标题、概述或 rows。例如只看到擦脸就写“擦脸”，不得自动升级为“擦泪/哭泣”。
9. 动作目的也遵守同样限制：脚在水桶中不写“降温/治疗”，手机靠近脸部不写“听/录语音”，除非 final_verdict 明确列出支持该目的的对白、字幕或连续动作证据。
10. taxonomy 只能使用下面的 ID：
   relationship: couple, neighbors_friends, family, boss_employee, strangers
   format: story_acting, multi_role, reaction, infinite_loop, street_interview
   location: home, country_yard, city_street, bar, construction_site, store
   content: argument, prank, game_challenge, adult_humor, infidelity, flirting, debt_default, street_scam, provoking_trouble, absurd_performance
11. 输出严格 JSON。

输出：
{
  "title": "",
  "route": "audio-sop/keyframe-sop",
  "audio_information_score": "0/10",
  "source_url": "",
  "whole_video_summary": "",
  "core_viral_points": [{"label": "", "text": ""}],
  "replaceable_parts": [{"label": "", "text": ""}],
  "rows": [{
    "source_url": "",
    "time": "00:00-00:05",
    "visual_content": "",
    "action": "",
    "dialogue_or_audio": ""
  }],
  "mechanism": {
    "title": "包袱机制",
    "items": [
      {"label": "铺垫", "text": ""},
      {"label": "违和点", "text": ""},
      {"label": "反转点", "text": ""},
      {"label": "笑点落点", "text": ""},
      {"label": "背后原因", "text": ""}
    ]
  },
  "analysis_limits": [],
  "taxonomy": {
    "relationship": [],
    "format": [],
    "location": [],
    "content": []
  },
  "battle_audit": {
    "decision": "",
    "unresolved_issues": [],
    "blocked_claims": [],
    "resolved_differences": [],
    "quality_score": {}
  }
}
"""


def write_json(path: Path, payload: dict) -> None:
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")


def read_key(explicit: str, key_file: str, env_name: str, fallback: str = "") -> str:
    if explicit:
        return explicit.strip()
    if key_file:
        return Path(key_file).expanduser().read_text(encoding="utf-8").strip()
    return os.environ.get(env_name, "").strip() or fallback


def prepare_video(source: str, out_dir: Path) -> tuple[Path, dict]:
    source_path = Path(source).expanduser()
    video_path = out_dir / "source.mp4"
    if source_path.exists():
        if source_path.resolve() != video_path.resolve():
            shutil.copy2(source_path, video_path)
    else:
        subprocess.run(
            [sys.executable, str(SCRIPT_DIR / "download_video.py"), source, "--out", str(out_dir)],
            check=True,
        )
    metadata = run_media_probe(video_path, out_dir / "media_probe.json")
    return video_path, metadata


def analyze_video(video: Path, key: str, model: str) -> tuple[dict, dict]:
    return run_video_json_prompt(video, key, model, ANALYST_PROMPT)


def text_round(payload: dict, key: str, model: str, prompt: str) -> tuple[dict, dict]:
    return run_text_json_prompt(payload, key, model, prompt)


def answer_questions(initial: dict, questions: list, key: str, model: str, video: Path) -> tuple[dict, dict]:
    if not questions:
        return {
            "responses": [],
            "patch": {"story_spine": {}, "characters": [], "timeline": []},
            "needs_video_recheck": False,
            "video_rechecked": False,
        }, {}
    payload = {"initial_analysis": initial, "moderator_questions": questions}
    video_rechecked = any(bool(question.get("video_recheck_required")) for question in questions if isinstance(question, dict))
    if video_rechecked:
        prompt = VIDEO_RECHECK_PROMPT + "\n\n待复核内容：\n" + json.dumps(payload, ensure_ascii=False)
        response, raw = run_video_json_prompt(video, key, model, prompt)
    else:
        response, raw = text_round(payload, key, model, RESPONSE_PROMPT)
    response["video_rechecked"] = video_rechecked
    return response, raw


def normalize_final_script(script: dict, source_url: str, verdict: dict) -> dict:
    defaults = {
        "title": "",
        "route": "",
        "audio_information_score": "0/10",
        "source_url": source_url,
        "whole_video_summary": "",
        "core_viral_points": [],
        "replaceable_parts": [],
        "rows": [],
        "mechanism": {"title": "包袱机制", "items": []},
        "analysis_limits": [],
        "taxonomy": {"relationship": [], "format": [], "location": [], "content": []},
        "battle_audit": {},
    }
    normalized = {**defaults, **(script or {})}
    normalized["source_url"] = normalized.get("source_url") or source_url
    if normalized.get("route") not in {"audio-sop", "keyframe-sop"}:
        score_text = str(normalized.get("audio_information_score") or "0")
        try:
            score = int(score_text.split("/", 1)[0].strip())
        except ValueError:
            score = 0
        normalized["route"] = "audio-sop" if score >= 6 else "keyframe-sop"
    normalized["battle_audit"] = {
        "decision": verdict.get("decision") or "",
        "unresolved_issues": verdict.get("unresolved_issues") or [],
        "blocked_claims": verdict.get("blocked_claims") or [],
        "resolved_differences": verdict.get("resolved_differences") or [],
        "quality_score": verdict.get("quality_score") or {},
        **(normalized.get("battle_audit") or {}),
    }
    return normalized


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", help="Public video URL or local video file")
    parser.add_argument("--out", required=True)
    parser.add_argument("--source-url", default="")
    parser.add_argument("--model-a", default="gemini-3.6-flash")
    parser.add_argument("--model-b", default="gemini-3.5-flash-lite")
    parser.add_argument("--moderator-model", default="gemini-3.6-flash")
    parser.add_argument("--key-a", default="")
    parser.add_argument("--key-b", default="")
    parser.add_argument("--key-a-file", default="")
    parser.add_argument("--key-b-file", default="")
    args = parser.parse_args()

    out_dir = Path(args.out).expanduser().resolve()
    out_dir.mkdir(parents=True, exist_ok=True)
    key_a = read_key(args.key_a, args.key_a_file, "VIDEO_ANALYST_A_API_KEY", os.environ.get("GOOGLE_API_KEY", ""))
    key_b = read_key(args.key_b, args.key_b_file, "VIDEO_ANALYST_B_API_KEY", key_a)
    if not key_a or not key_b:
        raise RuntimeError("Both analyst API keys are required.")

    video, metadata = prepare_video(args.source, out_dir)
    source_url = args.source_url or (args.source if not Path(args.source).exists() else "")
    input_payload = {"source_url": source_url, "metadata": metadata}
    write_json(out_dir / "input.json", input_payload)
    write_json(out_dir / "source_metadata.json", metadata)

    with ThreadPoolExecutor(max_workers=2) as executor:
        future_a = executor.submit(analyze_video, video, key_a, args.model_a)
        future_b = executor.submit(analyze_video, video, key_b, args.model_b)
        analyst_a, raw_a = future_a.result()
        analyst_b, raw_b = future_b.result()
    analyst_a["model_used"] = args.model_a
    analyst_b["model_used"] = args.model_b
    write_json(out_dir / "analyst_a_initial.json", analyst_a)
    write_json(out_dir / "analyst_b_initial.json", analyst_b)
    write_json(out_dir / "analyst_a_raw.json", raw_a)
    write_json(out_dir / "analyst_b_raw.json", raw_b)

    challenge_input = {
        "acceptance_context": input_payload,
        "candidate_1": analyst_a,
        "candidate_2": analyst_b,
    }
    challenge, challenge_raw = text_round(challenge_input, key_a, args.moderator_model, MODERATOR_PROMPT)
    write_json(out_dir / "moderator_challenge.json", challenge)
    write_json(out_dir / "moderator_challenge_raw.json", challenge_raw)

    questions_a = challenge.get("questions_for_candidate_1") or []
    questions_b = challenge.get("questions_for_candidate_2") or []
    with ThreadPoolExecutor(max_workers=2) as executor:
        future_a = executor.submit(
            answer_questions,
            analyst_a,
            questions_a,
            key_a,
            args.model_a,
            video,
        )
        future_b = executor.submit(
            answer_questions,
            analyst_b,
            questions_b,
            key_b,
            args.model_b,
            video,
        )
        (response_a, response_a_raw) = future_a.result()
        (response_b, response_b_raw) = future_b.result()
    write_json(out_dir / "analyst_a_response.json", response_a)
    write_json(out_dir / "analyst_b_response.json", response_b)
    write_json(out_dir / "analyst_a_response_raw.json", response_a_raw)
    write_json(out_dir / "analyst_b_response_raw.json", response_b_raw)

    verdict_input = {
        **challenge_input,
        "moderator_challenge": challenge,
        "candidate_1_response": response_a,
        "candidate_2_response": response_b,
    }
    verdict, verdict_raw = text_round(verdict_input, key_a, args.moderator_model, VERDICT_PROMPT)
    write_json(out_dir / "final_verdict.json", verdict)
    write_json(out_dir / "final_verdict_raw.json", verdict_raw)

    script_input = {**verdict_input, "final_verdict": verdict, "source_url": source_url}
    script, script_raw = text_round(script_input, key_a, args.moderator_model, FINAL_SCRIPT_PROMPT)
    script = normalize_final_script(script, source_url, verdict)
    script["analyst_a_model"] = args.model_a
    script["analyst_b_model"] = args.model_b
    script["moderator_model"] = args.moderator_model
    script["battle_trace"] = {
        "analyst_a_initial": "analyst_a_initial.json",
        "analyst_b_initial": "analyst_b_initial.json",
        "moderator_challenge": "moderator_challenge.json",
        "analyst_a_response": "analyst_a_response.json",
        "analyst_b_response": "analyst_b_response.json",
        "final_verdict": "final_verdict.json",
    }
    write_json(out_dir / "script_table.json", script)
    write_json(out_dir / "final_script_raw.json", script_raw)
    subprocess.run(
        [sys.executable, str(V2_RENDER), str(out_dir / "script_table.json"), "--output", str(out_dir / "script_table.html")],
        check=True,
    )
    print(json.dumps({"ok": True, "out_dir": str(out_dir), "script": str(out_dir / "script_table.json")}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
