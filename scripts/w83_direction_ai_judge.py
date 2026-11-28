"""W83 方向层异构多模型交叉仲裁（LLM-as-a-Judge）与系统实测评测脚本。

声明（严守仓库口径）：
- 本脚本产出的共识基准明确标记为 `model_judge_consensus`（`is_human_ground_truth=false`，`human_accuracy=null`）；
- 绝不修改或写入 `docs/labels/**`、`data/eval/**`、`docs/reports/evidence/W38/**`、`docs/reports/evidence/W58/**`、`docs/reports/evidence/W62/**` 与 `src/services/direction.py`；
- 绝不在报告、JSON 或 CSV 中使用 `human_*` 冒充真人标注列名，所有输出经过 API Key 脱敏。
"""
from __future__ import annotations

import argparse
from collections import OrderedDict
import csv
import hashlib
import json
import os
from pathlib import Path
import re
import sys
from typing import Any

import httpx

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from scripts.w79_full_system_acceptance import _parse_dotenv_key  # noqa: E402
from src.services.direction import (  # noqa: E402
    CONDITIONS,
    DIRECTIONS,
    FIELDS,
    OBLIGORS,
    DirectionConfig,
    Pair,
    _parse_response as parse_direction_response,
    request_body as build_direction_request_body,
)
from src.services.llm_engine import LLMJsonClient, LLMRuntimeConfig, redact_secret, run_coro_safely  # noqa: E402
from src.services.parties import extract_parties  # noqa: E402


DEFAULT_BLIND_CSV = ROOT / "docs/reports/evidence/W58/dsh_方向判断标尺-盲标输入-20条-20261124.csv"
DEFAULT_R1_CSV = Path(r"D:\Yuki\毕设工作区\v3-方向标尺\方向判断标尺-v1-定稿-20条-20261124.csv")
DEFAULT_R2_CSV = ROOT / "docs/reports/evidence/W58/codex_方向判断独立标注-20条-20261124.csv"
DEFAULT_DISAGREEMENT_JSON = ROOT / "docs/reports/evidence/W62/direction-disagreement.json"
DEFAULT_PASS1_JSON = ROOT / "docs/reports/evidence/W38/replay/pass1.json"
DEFAULT_LAWS_JSONL = ROOT / "data/processed/laws.jsonl"
DEFAULT_REGULATIONS_JSONL = ROOT / "data/raw/regulations/flk_20261110/articles.jsonl"
DEFAULT_RULE_CARD = ROOT / "docs/reports/evidence/W58/dsh_方向判断标尺-口径卡-20261124.md"
DEFAULT_OUT_DIR = ROOT / "docs/reports/evidence/W83"

VALID_OBLIGORS = frozenset(OBLIGORS)
VALID_DIRECTIONS = frozenset(DIRECTIONS)
VALID_CONDITIONS = frozenset(CONDITIONS)

AI_JUDGE_SYSTEM_PROMPT = """你是合同合规与保险法语义角色方向标注的首席匿名仲裁裁判（Heterogeneous LLM-as-a-Judge）。
请只返回一个合法 JSON 对象，不要输出 Markdown 代码块或任何额外解释文字。

两路独立 Agent 已依据同一份《方向判断标注口径卡》对同一批条款进行了盲标，其中多数已达成一致；当前条款存在分歧，请你严格以《口径卡八条规则》、合同条款原文与完整候选法条原文为唯一依据，对匿名候选方案（Option A / Option B）进行独立裁决。

必须严格遵守的核心规则：
1. obligor 枚举严格限定为：保险公司 / 保险人 / 承保人 / 投保人 / 被保险人 / 保险金受益人 / 消费者 / 经营者 / 甲方 / 乙方 / 双方 / 其他 / 不确定。
2. direction 枚举严格限定为：限制 / 免除 / 加重 / 中性 / 不确定（相对所选 obligor）。
3. condition 枚举严格限定为：成立 / 不成立 / 不确定——仅描述【候选法条的前提】在本条款中是否满足；若候选法条与本条主题无关，condition 必为“不成立”。若本条纯属定义性/范围界定且无任何一方被设定义务，obligor 与 direction 必为“不确定”。
4. 第一人称“我们/本公司/我方/本保险人”同时搭配“保险责任/保险费/保险事故/保险金/赔付/保险条款/保险金额/保险价值/保险利益/承保”等保险语境词且有实质义务动作时判“保险人”；若字面仅作定义性列举而无人承担义务，则判“不确定”。
5. evidence 必须是【合同条款原文】中的精确逐字连续子串（不可改字、不可跨段拼接）；若三字段全为“不确定”或无法从原文找到精确依据，evidence 置为空字符串 ""。
6. 禁止输出“违法/无效/合法/有效/合规/高风险”等效力或风险定性词作为标签。

输出 JSON 结构：
{
  "obligor": "严格来自13项枚举",
  "direction": "严格来自5项枚举",
  "condition": "严格来自3项枚举",
  "evidence": "合同条款原文逐字连续子串或空串",
  "chosen_option": "A|B|synthesis",
  "rule_refs": ["规则2", "规则3"],
  "rationale": "结合口径卡规则与法条原文说明为何采信该方案及另一方案偏差所在（2-4句中文）"
}"""


def sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _read_csv_rows(path: Path) -> list[dict[str, str]]:
    with path.open("r", encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))


def load_statute_texts(
    blind_rows: list[dict[str, str]],
    *,
    laws_path: Path = DEFAULT_LAWS_JSONL,
    regulations_path: Path = DEFAULT_REGULATIONS_JSONL,
) -> dict[str, dict[str, str]]:
    """从 laws.jsonl 与 regulations/articles.jsonl 完整读取候选法条原文。"""
    targets: dict[str, dict[str, str]] = {}
    for row in blind_rows:
        rid = str(row.get("candidate_record_id") or "").strip()
        if rid and rid not in targets:
            targets[rid] = {
                "record_id": rid,
                "law_title": str(row.get("law_title") or "").strip(),
                "article_number": str(row.get("article_number") or "").strip(),
                "source_file": "",
                "text": "",
            }

    if laws_path.is_file():
        with laws_path.open("r", encoding="utf-8") as f:
            for line in f:
                if not line.strip():
                    continue
                obj = json.loads(line)
                rid = str(obj.get("record_id") or obj.get("id") or "").strip()
                if rid in targets and not targets[rid]["text"]:
                    targets[rid]["text"] = str(obj.get("text") or obj.get("content") or "").strip()
                    targets[rid]["source_file"] = laws_path.relative_to(ROOT).as_posix() if laws_path.is_relative_to(ROOT) else str(laws_path)

    unresolved = [rid for rid, meta in targets.items() if not meta["text"]]
    if unresolved and regulations_path.is_file():
        reg_rows: list[dict[str, Any]] = []
        with regulations_path.open("r", encoding="utf-8") as f:
            for line in f:
                if line.strip():
                    reg_rows.append(json.loads(line))
        for rid in unresolved:
            meta = targets[rid]
            want_title = meta["law_title"].replace("（", "(").replace("）", ")").replace("《", "").replace("》", "")
            want_art = meta["article_number"]
            for idx, r in enumerate(reg_rows):
                r_title = str(r.get("law_title_norm") or r.get("law_title") or "").replace("（", "(").replace("）", ")").replace("《", "").replace("》", "")
                if want_title in r_title and str(r.get("article_number") or "").strip() == want_art:
                    chunks = [str(r.get("text") or "").strip()]
                    # 对被断行切分的法规条目（如保险法解释二第九条跨三行引用第十七条），向后拼接直至句号闭合
                    nxt = idx + 1
                    while nxt < len(reg_rows) and len(chunks) < 4:
                        nxt_row = reg_rows[nxt]
                        nxt_title = str(nxt_row.get("law_title_norm") or nxt_row.get("law_title") or "").replace("（", "(").replace("）", ")").replace("《", "").replace("》", "")
                        if want_title not in nxt_title:
                            break
                        prev_joined = "\n".join(chunks)
                        if prev_joined.endswith("”。") and not prev_joined.endswith("保险法\n"):
                            break
                        # 仅当上一行断在“保险法”或未闭合时拼接后续续段
                        if chunks[-1].endswith("保险法") or "不属于保险法" in chunks[-1]:
                            chunks.append(str(nxt_row.get("text") or "").strip())
                            nxt += 1
                            if chunks[-1].endswith("”。"):
                                break
                        else:
                            break
                    meta["text"] = "".join(chunks).replace("\n", "")
                    meta["source_file"] = (
                        regulations_path.relative_to(ROOT).as_posix()
                        if regulations_path.is_relative_to(ROOT)
                        else str(regulations_path)
                    )
                    break

    return targets


def validate_judge_decision(raw: Any, clause_text: str) -> dict[str, Any]:
    """校验 AI 裁判单条裁决结果是否严格符合枚举与连续原文子串护栏。"""
    if not isinstance(raw, dict):
        raise ValueError("AI 裁判输出必须为 JSON 对象。")
    obligor = str(raw.get("obligor") or "").strip()
    direction = str(raw.get("direction") or "").strip()
    condition = str(raw.get("condition") or "").strip()
    if obligor not in VALID_OBLIGORS:
        raise ValueError(f"AI 裁判 obligor 越界: {obligor!r}")
    if direction not in VALID_DIRECTIONS:
        raise ValueError(f"AI 裁判 direction 越界: {direction!r}")
    if condition not in VALID_CONDITIONS:
        raise ValueError(f"AI 裁判 condition 越界: {condition!r}")

    evidence = str(raw.get("evidence") or "")
    if obligor == "不确定" and direction == "不确定":
        evidence = ""
    elif evidence:
        if evidence not in clause_text:
            # 若仅因换行空格差导致未逐字匹配，按非换行空白容错后拒绝任意虚构
            compact_src = clause_text.replace("\r\n", "\n")
            if evidence in compact_src:
                pass
            else:
                raise ValueError(f"AI 裁判 evidence 非条款精确连续子串: {evidence!r}")

    chosen = str(raw.get("chosen_option") or "synthesis").strip()
    if chosen not in {"A", "B", "synthesis"}:
        chosen = "synthesis"
    rule_refs = [str(x).strip() for x in (raw.get("rule_refs") or []) if str(x).strip()][:6]
    rationale = str(raw.get("rationale") or "").strip()
    if not rationale:
        raise ValueError("AI 裁判缺少裁决理由 rationale。")

    return {
        "obligor": obligor,
        "direction": direction,
        "condition": condition,
        "evidence": evidence,
        "chosen_option": chosen,
        "rule_refs": rule_refs,
        "rationale": rationale,
    }


def group_benchmark_rows(
    blind_rows: list[dict[str, str]],
    r1_map: dict[str, dict[str, str]],
    r2_map: dict[str, dict[str, str]],
) -> list[dict[str, Any]]:
    """按 (clause_text, candidate_record_id) 合并为独立文本组，确保同文本强制同标。"""
    groups: OrderedDict[tuple[str, str], dict[str, Any]] = OrderedDict()
    for row in blind_rows:
        sid = row["sample_id"]
        key = (row["clause_text"], row["candidate_record_id"])
        r1 = r1_map[sid]
        r2 = r2_map[sid]
        r1_tuple = {
            "obligor": r1["yuki_obligor"],
            "direction": r1["yuki_direction"],
            "condition": r1["yuki_condition"],
            "evidence": r1.get("yuki_evidence") or "",
            "note": r1.get("yuki_note") or "",
        }
        r2_tuple = {
            "obligor": r2["codex_obligor"],
            "direction": r2["codex_direction"],
            "condition": r2["codex_condition"],
            "evidence": r2.get("codex_evidence") or "",
            "note": r2.get("codex_note") or "",
        }
        conflicts = [
            f for f in FIELDS
            if r1_tuple[f] != r2_tuple[f]
        ]
        if key not in groups:
            groups[key] = {
                "group_index": len(groups) + 1,
                "sample_ids": [sid],
                "datasets": [row["dataset"]],
                "clause_text": row["clause_text"],
                "candidate_record_id": row["candidate_record_id"],
                "law_title": row["law_title"],
                "article_number": row["article_number"],
                "r1": r1_tuple,
                "r2": r2_tuple,
                "conflict_fields": conflicts,
            }
        else:
            groups[key]["sample_ids"].append(sid)
            groups[key]["datasets"].append(row["dataset"])
            # 若同文本组在两路预标存在冲突，合并去重字段名
            for f in conflicts:
                if f not in groups[key]["conflict_fields"]:
                    groups[key]["conflict_fields"].append(f)
    return list(groups.values())


def _canonical_option_order(group: dict[str, Any]) -> tuple[str, str]:
    """使用样本首 ID 的 SHA-256 奇偶位确定匿名 A/B 顺序，避免位置偏见且可完全复现。"""
    digest_hex = hashlib.sha256(group["sample_ids"][0].encode("utf-8")).hexdigest()
    return ("r1", "r2") if int(digest_hex[:2], 16) % 2 == 0 else ("r2", "r1")


def adjudicate_benchmark(
    *,
    blind_rows: list[dict[str, str]],
    r1_rows: list[dict[str, str]],
    r2_rows: list[dict[str, str]],
    statutes: dict[str, dict[str, str]],
    rule_card_text: str,
    config: LLMRuntimeConfig,
    transport: httpx.BaseTransport | None = None,
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """对 20 条样本（15 组独立文本）生成双路一致项 + 第三方 AI 裁判裁决项。"""
    r1_map = {r["sample_id"]: r for r in r1_rows}
    r2_map = {r["sample_id"]: r for r in r2_rows}
    groups = group_benchmark_rows(blind_rows, r1_map, r2_map)

    client = LLMJsonClient(config, transport=transport) if config.enabled and config.api_key else None
    group_decisions: dict[tuple[str, str], dict[str, Any]] = {}
    conflict_logs: list[dict[str, Any]] = []

    for grp in groups:
        key = (grp["clause_text"], grp["candidate_record_id"])
        if not grp["conflict_fields"]:
            r1 = grp["r1"]
            group_decisions[key] = {
                "obligor": r1["obligor"],
                "direction": r1["direction"],
                "condition": r1["condition"],
                "evidence": r1["evidence"],
                "resolution_source": "dual_agent_unanimous",
                "chosen_source": "unanimous",
                "rationale": "两路独立预标三字段完全一致，直接作为共识基线。",
            }
            continue

        if client is None:
            raise RuntimeError("存在分歧条目，需要可用云端大模型或测试 MockTransport 执行 AI 裁判。")

        first_src, second_src = _canonical_option_order(grp)
        opt_map = {"A": first_src, "B": second_src}
        statute_info = statutes.get(grp["candidate_record_id"]) or {}
        prompt_payload = {
            "sample_group_ids": grp["sample_ids"],
            "clause_text": grp["clause_text"],
            "candidate_statute": {
                "record_id": grp["candidate_record_id"],
                "law_title": grp["law_title"],
                "article_number": grp["article_number"],
                "full_text": statute_info.get("text") or "（未能读取完整条文）",
            },
            "conflict_fields": grp["conflict_fields"],
            "option_A": grp[first_src],
            "option_B": grp[second_src],
            "rubric_summary": rule_card_text[:2800],
        }
        raw_resp = run_coro_safely(client.chat_json(AI_JUDGE_SYSTEM_PROMPT, prompt_payload))
        parsed = raw_resp.get("data") if isinstance(raw_resp, dict) else {}
        validated = validate_judge_decision(parsed, grp["clause_text"])
        chosen_opt = validated["chosen_option"]
        chosen_source = opt_map.get(chosen_opt, "synthesis")

        decision = {
            "obligor": validated["obligor"],
            "direction": validated["direction"],
            "condition": validated["condition"],
            "evidence": validated["evidence"],
            "resolution_source": "ai_judge_adjudicated",
            "chosen_source": chosen_source,
            "chosen_option_anonymous": chosen_opt,
            "anonymous_mapping": opt_map,
            "rule_refs": validated["rule_refs"],
            "rationale": validated["rationale"],
            "judge_model": str((raw_resp or {}).get("model") or config.model),
            "usage": raw_resp.get("usage") if isinstance(raw_resp, dict) else {},
        }
        group_decisions[key] = decision
        conflict_logs.append({
            "group_index": grp["group_index"],
            "sample_ids": grp["sample_ids"],
            "conflict_fields": grp["conflict_fields"],
            "r1_prediction": {f: grp["r1"][f] for f in FIELDS},
            "r2_prediction": {f: grp["r2"][f] for f in FIELDS},
            "statute_record_id": grp["candidate_record_id"],
            "statute_source_file": statute_info.get("source_file") or "",
            **decision,
        })

    consensus_rows: list[dict[str, Any]] = []
    for row in blind_rows:
        key = (row["clause_text"], row["candidate_record_id"])
        dec = group_decisions[key]
        consensus_rows.append({
            "sample_id": row["sample_id"],
            "dataset": row["dataset"],
            "clause_text": row["clause_text"],
            "candidate_record_id": row["candidate_record_id"],
            "law_title": row["law_title"],
            "article_number": row["article_number"],
            "ai_consensus_obligor": dec["obligor"],
            "ai_consensus_direction": dec["direction"],
            "ai_consensus_condition": dec["condition"],
            "ai_consensus_evidence": dec["evidence"],
            "resolution_source": dec["resolution_source"],
            "chosen_source": dec["chosen_source"],
            "rationale": dec["rationale"],
        })

    return consensus_rows, conflict_logs


def evaluate_predictions(
    consensus_rows: list[dict[str, Any]],
    pred_by_sample_id: dict[str, dict[str, str]],
) -> dict[str, Any]:
    """按 20 行全量与 15 组去重独立文本双口径计算吻合率。"""
    def _calc(subset: list[dict[str, Any]]) -> dict[str, Any]:
        n = len(subset)
        if n == 0:
            return {"count": 0, "obligor_acc": None, "direction_acc": None, "condition_acc": None, "all_fields_acc": None}
        hits = {f: 0 for f in (*FIELDS, "all_fields")}
        for row in subset:
            sid = row["sample_id"]
            pred = pred_by_sample_id.get(sid) or {}
            ob_ok = pred.get("obligor") == row["ai_consensus_obligor"]
            di_ok = pred.get("direction") == row["ai_consensus_direction"]
            co_ok = pred.get("condition") == row["ai_consensus_condition"]
            hits["obligor"] += int(ob_ok)
            hits["direction"] += int(di_ok)
            hits["condition"] += int(co_ok)
            hits["all_fields"] += int(ob_ok and di_ok and co_ok)
        return {
            "count": n,
            "obligor_hits": hits["obligor"],
            "direction_hits": hits["direction"],
            "condition_hits": hits["condition"],
            "all_fields_hits": hits["all_fields"],
            "obligor_acc": round(hits["obligor"] / n, 4),
            "direction_acc": round(hits["direction"] / n, 4),
            "condition_acc": round(hits["condition"] / n, 4),
            "all_fields_acc": round(hits["all_fields"] / n, 4),
        }

    # 去重独立文本组（取每组首条样本作为代表）
    seen_keys: set[tuple[str, str]] = set()
    unique_rows: list[dict[str, Any]] = []
    for row in consensus_rows:
        key = (row["clause_text"], row["candidate_record_id"])
        if key not in seen_keys:
            seen_keys.add(key)
            unique_rows.append(row)

    matched_cond_rows = [r for r in unique_rows if r["ai_consensus_condition"] == "成立"]
    unmatched_cond_rows = [r for r in unique_rows if r["ai_consensus_condition"] != "成立"]

    return {
        "row_level_20": _calc(consensus_rows),
        "unique_group_level_15": _calc(unique_rows),
        "unique_when_condition_holds": _calc(matched_cond_rows),
        "unique_when_condition_not_holds": _calc(unmatched_cond_rows),
    }


def extract_w38_frozen_predictions(pass1_path: Path = DEFAULT_PASS1_JSON, blind_rows: list[dict[str, str]] | None = None) -> dict[str, dict[str, str]]:
    """只读抽取 W38 冻结回放对这 20 条样本的预测。"""
    data = json.loads(pass1_path.read_text(encoding="utf-8"))
    by_case = {c["id"]: c for c in (data.get("cases") or [])}
    out: dict[str, dict[str, str]] = {}
    for row in (blind_rows or []):
        sid = row["sample_id"]
        rid = row["candidate_record_id"]
        case = by_case.get(sid) or {}
        item = next((it for it in (case.get("items") or []) if it.get("record_id") == rid), None)
        if item:
            out[sid] = {
                "obligor": str(item.get("obligor") or "不确定"),
                "direction": str(item.get("direction") or "不确定"),
                "condition": str(item.get("condition") or "不确定"),
                "evidence": str(item.get("evidence") or ""),
            }
    return out


def run_live_direction_annotator(
    blind_rows: list[dict[str, str]],
    statutes: dict[str, dict[str, str]],
    *,
    api_key: str,
    base_url: str = "https://api.deepseek.com/v1",
    model_alias: str = "deepseek-chat",
) -> tuple[dict[str, dict[str, str]], dict[str, Any]]:
    """使用当前 src/services/direction.py 提示词与严格解析器对 15 组独立文本执行真实线上 DeepSeek 实测。"""
    dir_cfg = DirectionConfig(model=None, model_alias=model_alias, temperature=0.0)
    url = base_url.rstrip("/") + "/chat/completions"
    headers = {"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"}

    cache_by_key: dict[tuple[str, str], dict[str, str]] = {}
    calls = 0
    failures = 0
    actual_models: set[str] = set()
    sample_preds: dict[str, dict[str, str]] = {}

    with httpx.Client(timeout=60.0) as http_client:
        for row in blind_rows:
            key = (row["clause_text"], row["candidate_record_id"])
            if key not in cache_by_key:
                text = row["clause_text"]
                rid = row["candidate_record_id"]
                st = statutes.get(rid) or {}
                pair = Pair(
                    clause_index=0,
                    text=text,
                    start=0,
                    end=len(text),
                    candidate={
                        "candidate_only": True,
                        "record_id": rid,
                        "law_title": row["law_title"],
                        "article_number": row["article_number"],
                        "text": st.get("text") or row["article_number"],
                    },
                    parties=extract_parties(text),
                )
                body = build_direction_request_body(pair, dir_cfg)
                calls += 1
                try:
                    resp = http_client.post(url, json=body, headers=headers)
                    resp.raise_for_status()
                    payload = resp.json()
                    actual_model, parsed, _match = parse_direction_response(payload, pair)
                    actual_models.add(actual_model)
                    cache_by_key[key] = {
                        "obligor": parsed["obligor"],
                        "direction": parsed["direction"],
                        "condition": parsed["condition"],
                        "evidence": parsed["evidence"],
                        "status": "ok",
                    }
                except Exception as exc:
                    failures += 1
                    cache_by_key[key] = {
                        "obligor": "不确定",
                        "direction": "不确定",
                        "condition": "不确定",
                        "evidence": "",
                        "status": f"fallback:{type(exc).__name__}",
                    }
            sample_preds[row["sample_id"]] = dict(cache_by_key[key])

    return sample_preds, {
        "external_requests": calls,
        "provider_response_calls": calls - failures,
        "failed_or_fallback_calls": failures,
        "actual_models": sorted(actual_models),
        "unique_pairs_called": len(cache_by_key),
    }


def write_outputs(
    out_dir: Path,
    consensus_rows: list[dict[str, Any]],
    report_payload: dict[str, Any],
    *,
    api_key: str = "",
) -> tuple[Path, Path]:
    out_dir.mkdir(parents=True, exist_ok=True)
    csv_path = out_dir / "ai_judge_consensus_20rows.csv"
    json_path = out_dir / "ai_judge_adjudication.json"

    fieldnames = [
        "sample_id",
        "dataset",
        "clause_text",
        "candidate_record_id",
        "law_title",
        "article_number",
        "ai_consensus_obligor",
        "ai_consensus_direction",
        "ai_consensus_condition",
        "ai_consensus_evidence",
        "resolution_source",
        "chosen_source",
        "rationale",
    ]
    with csv_path.open("w", encoding="utf-8-sig", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        for row in consensus_rows:
            writer.writerow({k: row.get(k, "") for k in fieldnames})

    serialized = redact_secret(json.dumps(report_payload, ensure_ascii=False, indent=2), api_key)
    json_path.write_text(serialized + "\n", encoding="utf-8", newline="\n")
    return csv_path, json_path


def main() -> int:
    parser = argparse.ArgumentParser(description="W83 方向层 AI 交叉仲裁与实测评测")
    parser.add_argument("--blind-csv", type=Path, default=DEFAULT_BLIND_CSV)
    parser.add_argument("--r1-csv", type=Path, default=DEFAULT_R1_CSV)
    parser.add_argument("--r2-csv", type=Path, default=DEFAULT_R2_CSV)
    parser.add_argument("--disagreement-json", type=Path, default=DEFAULT_DISAGREEMENT_JSON)
    parser.add_argument("--pass1-json", type=Path, default=DEFAULT_PASS1_JSON)
    parser.add_argument("--out-dir", type=Path, default=DEFAULT_OUT_DIR)
    args = parser.parse_args()

    api_key = (
        os.environ.get("CONTRACT_REVIEW_AGENT_LLM_API_KEY")
        or os.environ.get("CONTRACT_REVIEW_LLM_API_KEY")
        or _parse_dotenv_key(ROOT / ".env", "CONTRACT_REVIEW_LLM_API_KEY")
    ).strip()
    if not api_key:
        raise RuntimeError("未检测到 DeepSeek API Key，无法执行 W83 真实线上 AI 裁判与方向评测。")

    blind_rows = _read_csv_rows(args.blind_csv)
    r1_rows = _read_csv_rows(args.r1_csv)
    r2_rows = _read_csv_rows(args.r2_csv)

    hashes = {
        "blind_input_sha256": sha256_file(args.blind_csv),
        "r1_sha256": sha256_file(args.r1_csv),
        "r2_sha256": sha256_file(args.r2_csv),
    }
    if args.disagreement_json.is_file():
        dis_meta = json.loads(args.disagreement_json.read_text(encoding="utf-8")).get("hashes") or {}
        if dis_meta.get("blind_input") and dis_meta["blind_input"] != hashes["blind_input_sha256"]:
            raise RuntimeError("blind_input SHA-256 与 W62 基线不符")
        if dis_meta.get("yuki_v1") and dis_meta["yuki_v1"] != hashes["r1_sha256"]:
            raise RuntimeError("r1 SHA-256 与 W62 基线不符")
        if dis_meta.get("codex_w58") and dis_meta["codex_w58"] != hashes["r2_sha256"]:
            raise RuntimeError("r2 SHA-256 与 W62 基线不符")

    statutes = load_statute_texts(blind_rows)
    rule_card_text = DEFAULT_RULE_CARD.read_text(encoding="utf-8")

    judge_cfg = LLMRuntimeConfig(
        enabled=True,
        provider="deepseek",
        model="deepseek-chat",
        base_url="https://api.deepseek.com/v1",
        api_key=api_key,
        timeout_seconds=60.0,
    )
    consensus_rows, conflict_logs = adjudicate_benchmark(
        blind_rows=blind_rows,
        r1_rows=r1_rows,
        r2_rows=r2_rows,
        statutes=statutes,
        rule_card_text=rule_card_text,
        config=judge_cfg,
    )

    w38_preds = extract_w38_frozen_predictions(args.pass1_json, blind_rows)
    w38_metrics = evaluate_predictions(consensus_rows, w38_preds)

    live_preds, live_meta = run_live_direction_annotator(
        blind_rows,
        statutes,
        api_key=api_key,
        base_url="https://api.deepseek.com/v1",
        model_alias="deepseek-chat",
    )
    live_metrics = evaluate_predictions(consensus_rows, live_preds)

    report_payload = {
        "task": "W83-direction-ai-judge",
        "benchmark_type": "model_judge_consensus",
        "is_human_ground_truth": False,
        "human_accuracy": None,
        "human_accuracy_status": "pending_human_labels",
        "methodology_note": (
            "本评测基准由两路异构盲标预标与第三方独立 AI 裁判对照完整法条原文及口径卡裁决形成，"
            "仅作为模型能力参考基准；真实人工评测（T-03）继续诚实保留 human_accuracy=null。"
        ),
        "input_hashes": hashes,
        "summary": {
            "total_rows": len(consensus_rows),
            "unique_groups": 15,
            "unanimous_rows": sum(1 for r in consensus_rows if r["resolution_source"] == "dual_agent_unanimous"),
            "ai_adjudicated_rows": sum(1 for r in consensus_rows if r["resolution_source"] == "ai_judge_adjudicated"),
            "ai_adjudicated_groups": len(conflict_logs),
        },
        "conflict_adjudications": conflict_logs,
        "evaluations_vs_ai_judge_consensus": {
            "w38_frozen_replay": w38_metrics,
            "w83_live_direction_annotator": {
                "runtime": live_meta,
                "metrics": live_metrics,
                "per_sample": [
                    {
                        "sample_id": r["sample_id"],
                        "consensus": {
                            "obligor": r["ai_consensus_obligor"],
                            "direction": r["ai_consensus_direction"],
                            "condition": r["ai_consensus_condition"],
                        },
                        "live_pred": live_preds[r["sample_id"]],
                    }
                    for r in consensus_rows
                ],
            },
        },
    }
    csv_path, json_path = write_outputs(args.out_dir.resolve(), consensus_rows, report_payload, api_key=api_key)
    print(json.dumps({
        "csv_path": csv_path.resolve().relative_to(ROOT).as_posix() if csv_path.resolve().is_relative_to(ROOT) else str(csv_path),
        "json_path": json_path.resolve().relative_to(ROOT).as_posix() if json_path.resolve().is_relative_to(ROOT) else str(json_path),
        "is_human_ground_truth": False,
        "human_accuracy": None,
        "ai_adjudicated_groups": len(conflict_logs),
        "w38_unique_15": w38_metrics["unique_group_level_15"],
        "w83_live_unique_15": live_metrics["unique_group_level_15"],
        "w83_live_row_20": live_metrics["row_level_20"],
    }, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
