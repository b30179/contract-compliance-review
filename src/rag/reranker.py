"""RAG 候选法条主题门控重排与司法解释补强模块（T-11 候选配准校准）。"""
from __future__ import annotations

import hashlib
import json
from pathlib import Path
import re
from typing import Any


ROOT = Path(__file__).resolve().parents[2]
DEFAULT_REGULATIONS_JSONL = ROOT / "data/raw/regulations/flk_20261110/articles.jsonl"

# 泛法律高频二字词（仅在表面词面高频共现，不足以证明条款与法条实质主题相关）
GENERIC_LEGAL_BIGRAMS = frozenset({
    "合同", "同条", "条款", "保险", "险人", "投保", "被保", "险合",
    "应当", "规定", "下列", "本法", "本合", "情形", "依照", "有关",
    "责任", "约定", "书面", "凭证", "或者", "其他", "以及", "任何",
    "期间", "金额", "可以", "不得", "之一",
})

# 细粒度法律主题概念组：用于在词法相似度之外识别条款与候选法条是否处于同一规制主题
CONCEPT_GROUPS: tuple[tuple[str, tuple[str, ...]], ...] = (
    ("免责除外", ("免责", "免除保险人责任", "免除保险人依法应承担的义务", "减轻保险人责任", "不予赔偿", "不负责赔偿", "不承担保险责任", "不承担赔偿责任", "不承担责任", "除外责任", "免赔")),
    ("中止期间免责", ("效力中止期间", "中止期间", "不承担保险责任")),
    ("复效与满二年解除", ("效力恢复", "协商并达成协议", "满二年", "未达成协议", "补交保险费")),
    ("提示说明义务", ("足以引起", "注意的提示", "明确说明", "不成为合同的内容", "提示义务")),
    ("费率审批备案", ("保险条款和保险费率", "保险费率", "审批", "备案", "监督管理")),
    ("保险利益与投保资格", ("保险利益", "投保人范围", "投保年龄范围", "可作为投保人")),
    ("合同成立与生效", ("合同成立", "签署", "签发保险单", "收取首期保险费", "合同生效")),
    ("保险期间与保额定义", ("保险期间", "基本保险金额", "现金价值", "精算原理", "年度末")),
    ("标的转让", ("保险标的转让", "受让人", "承继", "危险程度显著增加")),
    ("犹豫期退保", ("犹豫期", "工本费", "全部保险费", "签收本合同")),
    ("如实告知", ("如实告知", "询问", "故意或者因重大过失未履行", "足以影响")),
    ("全损标的权利", ("受损保险标的", "全部权利归于保险人", "保险价值的比例")),
    ("保证金违约", ("履约保证金", "不予退还", "违约金", "未能全部或部分履行")),
    ("债务清偿顺序", ("数项同种债务", "清偿", "抵充", "负担较重")),
    ("责任险第三者", ("责任保险", "第三者", "直接向该第三者赔偿", "被保险人给第三者")),
    ("遗传疾病免责", ("遗传性疾病", "先天性畸形", "染色体异常")),
    ("故意犯罪 vs 过失伤亡", ("被监护人", "故意、重大过失", "故意犯罪", "抗拒依法采取的刑事强制措施")),
    ("保障基金", ("保险保障基金", "救助", "统筹使用")),
    ("事故逃逸", ("驾车逃逸", "肇事逃逸", "逃逸")),
)

# 已知高频主题错配模式：(条款关键特征, 候选法条互斥特征, 错配说明)
MISMATCH_PATTERNS: tuple[tuple[tuple[str, ...], tuple[str, ...], str], ...] = (
    (("不予赔偿", "不负责赔偿", "不承担保险责任", "免责", "间接损失"), ("保险费率", "审批", "备案", "监督管理"), "免责条款错配费率审批备案条文"),
    (("不承担", "不负责赔偿", "逃逸"), ("保险保障基金", "统筹使用"), "事故逃逸免责错配保险保障基金条文"),
    (("现金价值", "保险期间"), ("保险标的转让", "受让人"), "保单期间/现金价值定义错配保险标的转让条文"),
    (("基本保险金额", "份数"), ("受损保险标的", "全部权利归于保险人"), "保额计算规则错配全损代位求偿比例条文"),
    (("犹豫期", "工本费"), ("如实告知", "询问"), "犹豫期解除错配投保人如实告知条文"),
    (("遗传性疾病", "先天性畸形", "染色体异常"), ("责任保险", "第三者"), "人身健康免责事项错配责任险第三者直接赔付条文"),
    (("履约保证金", "不予退还"), ("同种债务", "清偿", "抵充"), "履约保证金违约罚没错配民法典债务清偿顺序条文"),
    (("效力中止期间", "不承担保险责任"), ("满二年", "达成协议", "现金价值"), "中止期间不赔责错配复效与满二年解除条文"),
    (("重大过失", "被监护人"), ("故意犯罪", "刑事强制措施"), "含重大过失的监护人免责错配故意犯罪法定免赔条文"),
)


def _content_bigrams(text: str) -> set[str]:
    compact = re.sub(r"[\s，。；：、“”‘’（）()《》【】\[\]、,.!?;:\"'0-9a-zA-Z]+", "", str(text or ""))
    if len(compact) < 2:
        return set()
    grams = {compact[i : i + 2] for i in range(len(compact) - 1)}
    return grams - GENERIC_LEGAL_BIGRAMS


def _matched_concepts(text: str) -> set[str]:
    clean = str(text or "")
    return {name for name, kws in CONCEPT_GROUPS if any(kw in clean for kw in kws)}


def statute_topic_alignment(
    clause_text: str,
    candidate_text: str,
    law_title: str = "",
) -> dict[str, Any]:
    """评估合同条款与候选法条在实义词汇与法律主题上的一致度，拦截典型主题错配。"""
    clause = str(clause_text or "")
    cand = str(candidate_text or "")
    title = str(law_title or "")
    full_cand = f"{title}\n{cand}"

    for clause_kws, cand_kws, reason in MISMATCH_PATTERNS:
        if any(ck in clause for ck in clause_kws) and any(lk in full_cand for lk in cand_kws):
            # 若候选中确有与条款直接同核的关键词且非单纯无关条文，才容许；否则明确判主题错配
            return {
                "alignment_score": 0.05,
                "alignment_status": "topic_mismatch",
                "mismatch_reason": reason,
                "shared_concepts": [],
                "content_overlap": 0,
            }

    clause_grams = _content_bigrams(clause)
    cand_grams = _content_bigrams(full_cand)
    shared_grams = clause_grams & cand_grams
    lex_ratio = len(shared_grams) / max(1, min(len(clause_grams), len(cand_grams))) if shared_grams else 0.0

    c_concepts = _matched_concepts(clause)
    k_concepts = _matched_concepts(full_cand)
    shared_concepts = sorted(c_concepts & k_concepts)
    if c_concepts and k_concepts and shared_concepts:
        union_ratio = len(shared_concepts) / len(c_concepts | k_concepts)
        min_ratio = len(shared_concepts) / min(len(c_concepts), len(k_concepts))
        concept_score = 0.5 * union_ratio + 0.5 * min_ratio
    else:
        concept_score = 0.0

    score = round(min(1.0, 0.55 * concept_score + 0.45 * lex_ratio), 4)
    if shared_concepts and score >= 0.28:
        status = "aligned"
    elif score >= 0.18 and len(shared_grams) >= 2:
        status = "weak_match"
    else:
        status = "topic_mismatch"

    return {
        "alignment_score": score,
        "alignment_status": status,
        "mismatch_reason": "" if status != "topic_mismatch" else "条款核心法律主题与候选条文规制对象重合度过低",
        "shared_concepts": shared_concepts,
        "content_overlap": len(shared_grams),
    }


def _reg_record_id(row: dict[str, Any]) -> str:
    seed = f"{row.get('law_title','')}|{row.get('article_number','')}|{row.get('text','')[:40]}"
    return "yuki-regulation:" + hashlib.md5(seed.encode("utf-8")).hexdigest()


def load_regulation_articles(
    regulations_path: Path = DEFAULT_REGULATIONS_JSONL,
    *,
    law_filter: str = "保险法",
) -> list[dict[str, Any]]:
    """只读加载法规/司法解释原文，自动合并被段落换行切分的条目。"""
    path = Path(regulations_path)
    if not path.is_file():
        return []
    raw_rows: list[dict[str, Any]] = []
    with path.open("r", encoding="utf-8") as stream:
        for line in stream:
            if not line.strip():
                continue
            obj = json.loads(line)
            title = str(obj.get("law_title") or "")
            if law_filter and law_filter not in title:
                continue
            raw_rows.append(obj)

    merged: list[dict[str, Any]] = []
    idx = 0
    while idx < len(raw_rows):
        cur = raw_rows[idx]
        title = str(cur.get("law_title") or "").strip()
        art = str(cur.get("article_number") or "").strip()
        text = str(cur.get("text") or "").strip()
        j = idx + 1
        while j < len(raw_rows) and (text.endswith("保险法") or "不属于保险法" in text) and not text.endswith("”。"):
            nxt = raw_rows[j]
            if str(nxt.get("law_title") or "").strip() != title:
                break
            text = text + str(nxt.get("text") or "").strip()
            j += 1
        merged.append({
            "record_id": _reg_record_id(cur),
            "law_title": title,
            "article_number": art,
            "text": text.replace("\n", ""),
            "source": "regulations",
            "law_kind": str(cur.get("law_kind") or "司法解释"),
        })
        idx = j
    return merged


def search_regulations(
    clause_text: str,
    regulations_articles: list[dict[str, Any]] | None,
    *,
    top_k: int = 3,
    min_score: float = 0.25,
) -> list[dict[str, Any]]:
    """针对合同条款从司法解释/行政法规库检索高相关条文，弥补 laws.jsonl 缺漏。"""
    if not clause_text or not regulations_articles:
        return []
    c_grams = _content_bigrams(clause_text)
    c_concepts = _matched_concepts(clause_text)
    if not c_grams and not c_concepts:
        return []

    scored: list[tuple[float, dict[str, Any]]] = []
    for row in regulations_articles:
        cand_text = str(row.get("text") or "")
        k_grams = _content_bigrams(cand_text)
        shared = c_grams & k_grams
        if len(shared) < 2 and not (c_concepts & _matched_concepts(cand_text)):
            continue
        align = statute_topic_alignment(clause_text, cand_text, row.get("law_title") or "")
        if align["alignment_status"] == "topic_mismatch":
            continue
        sim = len(shared) / max(1, (len(c_grams) * len(k_grams)) ** 0.5)
        rank_score = round(0.5 * sim + 0.5 * align["alignment_score"], 4)
        if rank_score >= min_score:
            scored.append((rank_score, {
                "record_id": row["record_id"],
                "law_title": row["law_title"],
                "article_number": row["article_number"],
                "text": cand_text,
                "similarity": round(min(1.0, sim), 6),
                "bigram_overlap_count": len(shared),
                "matched_bigrams": sorted(shared),
                "candidate_only": True,
                "source": row.get("source") or "regulations",
                **align,
            }))

    scored.sort(key=lambda item: (-item[0], item[1]["record_id"]))
    return [item[1] for item in scored[:top_k]]


def rerank_and_gate_candidates(
    clause_text: str,
    candidates: list[dict[str, Any]] | None,
    *,
    min_alignment: float = 0.22,
    drop_mismatched: bool = True,
    regulations_articles: list[dict[str, Any]] | None = None,
    top_k: int = 3,
) -> dict[str, Any]:
    """对既有候选与可选司法解释候选用主题一致性打分重排，并拦截错配条文避免硬凑。"""
    merged: dict[str, dict[str, Any]] = {}
    for item in candidates or []:
        if isinstance(item, dict) and item.get("record_id"):
            merged[str(item["record_id"])] = dict(item)

    for reg_item in search_regulations(clause_text, regulations_articles, top_k=top_k):
        rid = str(reg_item["record_id"])
        if rid not in merged:
            merged[rid] = reg_item

    kept: list[dict[str, Any]] = []
    filtered_out: list[dict[str, Any]] = []

    for item in merged.values():
        align = statute_topic_alignment(
            clause_text,
            str(item.get("text") or ""),
            str(item.get("law_title") or ""),
        )
        base_sim = float(item.get("similarity") or 0.0)
        calibrated = round(0.55 * base_sim + 0.45 * float(align["alignment_score"]), 6)
        enriched = {
            **item,
            **align,
            "calibrated_score": calibrated,
            "ranking_policy": "topic_calibrated",
        }
        is_bad = (
            align["alignment_status"] == "topic_mismatch"
            or float(align["alignment_score"]) < min_alignment
        )
        if drop_mismatched and is_bad:
            filtered_out.append(enriched)
        else:
            kept.append(enriched)

    kept.sort(key=lambda r: (-float(r["calibrated_score"]), -float(r.get("similarity") or 0.0), str(r["record_id"])))
    filtered_out.sort(key=lambda r: (-float(r["calibrated_score"]), str(r["record_id"])))

    return {
        "candidates": kept[:top_k],
        "filtered_out": filtered_out,
        "dropped_count": len(filtered_out),
    }
