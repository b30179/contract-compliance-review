"""W76 测试：自定义红线规则存储/安全匹配，以及带谈判修改对照表的原生批注 Word 导出。"""
from __future__ import annotations

from io import BytesIO
from pathlib import Path
import tempfile
from xml.etree import ElementTree as ET
import zipfile

from docx import Document
import pytest

from src.persistence.repository import Principal
from src.runtime import ROOT
from src.services.custom_rules import (
    MAX_RULES_PER_PRINCIPAL,
    PRESET_CUSTOM_RULES,
    CustomRuleStore,
    evaluate_custom_rules,
)
from src.services.docx_export import build_annotated_docx


_W_NS = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"


def _w(tag: str) -> str:
    return f"{{{_W_NS}}}{tag}"


def _make_runtime_dir(prefix: str) -> tempfile.TemporaryDirectory[str]:
    parent = ROOT / ".runtime/tests"
    parent.mkdir(parents=True, exist_ok=True)
    return tempfile.TemporaryDirectory(prefix=prefix, dir=parent)


def _sample_docx_bytes(lines: list[str]) -> bytes:
    doc = Document()
    for line in lines:
        doc.add_paragraph(line)
    buf = BytesIO()
    doc.save(buf)
    return buf.getvalue()


def test_custom_rule_store_sandbox_and_principal_isolation():
    with pytest.raises(ValueError):
        CustomRuleStore(ROOT / "data/raw")
    with pytest.raises(ValueError):
        CustomRuleStore(ROOT.parent)

    with _make_runtime_dir("w76-rules-") as tmp:
        store = CustomRuleStore(Path(tmp))
        p_obj = Principal("user", "alice-01")
        p_dict = {"kind": "user", "id": "alice-01"}
        p_str = "user:alice-01"
        p_other = Principal("user", "bob-02")

        created = store.add_rule(
            p_obj,
            name="超长账期限制",
            keywords="90天，120天、半年后付款\n90天",
            risk_level="高",
            advice="缩短至60天内",
        )
        assert created["keywords"] == ["90天", "120天", "半年后付款"]
        assert created["risk_level"] == "高"

        # 同身份不同载体共享同一存储
        assert len(store.list_rules(p_dict)) == 1
        assert len(store.list_rules(p_str)) == 1

        # 跨身份严格隔离
        assert store.list_rules(p_other) == []
        assert store.delete_rule(p_other, created["id"]) is False
        assert len(store.list_rules(p_obj)) == 1

        assert store.delete_rule(p_dict, created["id"]) is True
        assert store.list_rules(p_obj) == []
        assert store.delete_rule(p_obj, "not-exists") is False


def test_custom_rule_presets_idempotent_and_validation_limits():
    assert len(PRESET_CUSTOM_RULES) == 4
    for preset in PRESET_CUSTOM_RULES:
        assert {"id", "name", "keywords", "risk_level", "advice"} <= set(preset)

    with _make_runtime_dir("w76-presets-") as tmp:
        store = CustomRuleStore(Path(tmp))
        p1 = Principal("user", "preset-owner")

        first = store.add_presets(p1)
        assert len(first) == 4
        second = store.add_presets(p1)
        assert len(second) == 4
        assert [r["name"] for r in first] == [r["name"] for r in second]

        # 校验非法输入
        with pytest.raises(ValueError):
            store.add_rule(p1, "", ["90天"])
        with pytest.raises(ValueError):
            store.add_rule(p1, "a" * 61, ["90天"])
        with pytest.raises(ValueError):
            store.add_rule(p1, "风险等级校验", ["90天"], risk_level="极高")
        with pytest.raises(ValueError):
            store.add_rule(p1, "空关键词校验", " , ， 、 \n ")
        with pytest.raises(ValueError):
            store.add_rule(p1, "关键词超限", [f"kw{i}" for i in range(13)])

        # 30 条上限校验（含 add_presets 截断保护）
        p2 = Principal("anonymous", "cap-tester")
        for idx in range(MAX_RULES_PER_PRINCIPAL - 2):
            store.add_rule(p2, f"自定义规则-{idx}", [f"触发词{idx}"], risk_level="中")
        imported = store.add_presets(p2)
        assert len(imported) == MAX_RULES_PER_PRINCIPAL
        with pytest.raises(ValueError):
            store.add_rule(p2, "第31条规则", ["溢出词"])


def test_evaluate_custom_rules_safe_substring_matching():
    rules = list(PRESET_CUSTOM_RULES) + [{
        "id": "regex-meta-safe",
        "name": "字面特殊字符安全匹配",
        "keywords": ["SLA(99.9%)+*[v1]", "NDA_STRICT"],
        "risk_level": "高",
        "advice": "核对服务等级指标定义",
    }]

    skipped_empty_rules = evaluate_custom_rules("合同正文内容", [])
    assert skipped_empty_rules["status"] == "skipped"
    assert skipped_empty_rules["total_rules"] == 0
    assert skipped_empty_rules["matched_count"] == 0

    skipped_empty_text = evaluate_custom_rules("   ", rules)
    assert skipped_empty_text["status"] == "skipped"
    assert skipped_empty_text["total_rules"] == len(rules)

    contract = (
        "第一条 付款条件：甲方应于验收合格后 90天 内支付货款。\n"
        "第二条 违约责任：违约方应赔偿对方一切直接和间接损失，且不设上限。\n"
        "第三条 服务指标：需满足 sla(99.9%)+*[v1] 要求。"
    )
    res = evaluate_custom_rules(contract, rules)
    assert res["status"] == "success"
    assert res["total_rules"] == len(rules)
    assert res["matched_count"] == 3
    by_id = {m["rule_id"]: m for m in res["matches"]}
    assert by_id["preset-payment-over-60d"]["matched_keyword"] == "90天"
    assert "90天" in by_id["preset-payment-over-60d"]["excerpt"]
    assert contract[by_id["preset-payment-over-60d"]["start_offset"]:by_id["preset-payment-over-60d"]["end_offset"]] == "90天"
    assert by_id["regex-meta-safe"]["matched_keyword"] == "SLA(99.9%)+*[v1]"


def test_annotated_docx_with_revision_appendix_table_and_switch():
    lines = [
        "技术服务合同",
        "第一条 付款周期：买方于验收后 90天 内向卖方支付合同价款。",
        "第二条 免责条款：在任何情况下，甲方均不承担任何赔偿责任。",
        "第三条 争议解决：提交北京仲裁委员会仲裁。",
    ]
    source_bytes = _sample_docx_bytes(lines)

    custom_res = evaluate_custom_rules(
        "\n".join(lines),
        [PRESET_CUSTOM_RULES[0], PRESET_CUSTOM_RULES[1]],
    )
    sample_result = {
        "filename": "service_contract.docx",
        "rule_result": {
            "text": "\n".join(lines),
            "scenario": "服务",
            "extraction_result": {"clauses": [{"text": l} for l in lines]},
            "compliance_result": {
                "risk_score": 82,
                "findings": [
                    {
                        "clause_index": 2,
                        "risk_level": "高",
                        "text": lines[2],
                        "matched_rules": [{"rule_id": "R-ABSOLUTE-EXEMPTION"}],
                        "opinion": "单方绝对免责存在明显失衡风险\x00\x0b",
                    }
                ],
            },
        },
        "completeness_result": {
            "missing_labels": ["保密与数据安全条款"],
            "items": [
                {
                    "key": "confidentiality",
                    "label": "保密与数据安全条款",
                    "status": "missing",
                    "risk_hint": "未约定商业秘密及接口数据保护义务。",
                    "suggestion": "补充保密范围、期限及违约责任。",
                }
            ],
        },
        "stance_result": {
            "stance_label": "我方为乙方",
            "focused_findings": [
                {"clause_index": 2, "negotiation_tip": "删除“任何情况下”并设置责任上限。"}
            ],
            "asymmetry_alerts": [{"title": "免责不对等"}],
        },
        "custom_rules_result": custom_res,
        "critic_result": {
            "flags": [
                {
                    "title": "仲裁管辖与风控口径分歧",
                    "detail": "管辖地非我方所在地，需确认业务是否可接受异地仲裁。\x0b",
                    "suggestion": "优先改为我方所在地有管辖权的人民法院。",
                    "text": lines[3],
                    "severity": "中",
                },
                {
                    "kind": "rule_llm_divergence",
                    "severity": "中",
                    "clause_index": 1,
                    "message": "条款 #1 规则判定（未判定）与模型建议（中）存在风险等级分歧。",
                    "suggestion": "由法务人员结合上下文最终定级。",
                },
            ]
        },
    }

    annotated = build_annotated_docx(
        sample_result,
        source_docx_bytes=source_bytes,
        finding_reviews=[{"clause_index": 2, "note": "已反馈对方删改绝对免责表述\x0c"}],
        include_revision_appendix=True,
    )

    with zipfile.ZipFile(BytesIO(annotated), "r") as zf:
        names = set(zf.namelist())
        assert "word/comments.xml" in names
        comments_root = ET.fromstring(zf.read("word/comments.xml"))
        comments_text = "".join(comments_root.itertext())
        assert "自定义红线命中" in comments_text
        assert "质检分歧提示" in comments_text
        assert "账期超过 60 天预警" in comments_text
        assert "仲裁管辖与风控口径分歧" in comments_text
        assert "已反馈对方删改绝对免责表述" in comments_text

        doc_root = ET.fromstring(zf.read("word/document.xml"))
        body = doc_root.find(_w("body"))
        assert body is not None
        children = list(body)
        # 确保原合同段落与批注引用完整保留
        doc_text = "".join(doc_root.itertext())
        assert "技术服务合同" in doc_text
        assert "谈判修改建议对照表" in doc_text
        assert body.findall(f".//{_w('commentRangeStart')}")
        assert body.findall(f".//{_w('commentReference')}")

        # 检查分页符、标题、<w:tbl> 在 <w:sectPr> 之前
        tbl_indices = [i for i, el in enumerate(children) if el.tag == _w("tbl")]
        sect_indices = [i for i, el in enumerate(children) if el.tag == _w("sectPr")]
        assert len(tbl_indices) == 1
        assert len(sect_indices) == 1
        assert tbl_indices[0] < sect_indices[0]
        # 检查分页符位于标题与表格之前
        br_elems = body.findall(f".//{_w('br')}")
        assert any(el.attrib.get(_w("type")) == "page" for el in br_elems)

        tbl = children[tbl_indices[0]]
        assert tbl.find(_w("tblPr")) is not None
        assert tbl.find(f"{_w('tblPr')}/{_w('tblBorders')}") is not None
        assert tbl.find(_w("tblGrid")) is not None
        trs = tbl.findall(_w("tr"))
        assert len(trs) >= 6  # 表头 + 红线 + 2条自定义红线 + 缺失必备 + 质检分歧
        header_text = "".join(trs[0].itertext())
        assert "条款/维度" in header_text
        assert "风险与立场说明" in header_text
        assert "建议改写与人工复核意见" in header_text

    # 验证 python-docx 能正常打开并读取表格
    parsed = Document(BytesIO(annotated))
    assert len(parsed.tables) == 1
    flat_table_text = "\n".join(cell.text for row in parsed.tables[0].rows for cell in row.cells)
    assert "R-ABSOLUTE-EXEMPTION" in flat_table_text
    assert "账期超过 60 天预警" in flat_table_text
    assert "保密与数据安全条款" in flat_table_text
    assert "仲裁管辖与风控口径分歧" in flat_table_text
    assert "规则与模型分歧" in flat_table_text

    # 测试关闭附录开关 include_revision_appendix=False
    no_appendix = build_annotated_docx(
        sample_result,
        source_docx_bytes=source_bytes,
        include_revision_appendix=False,
    )
    with zipfile.ZipFile(BytesIO(no_appendix), "r") as zf:
        doc_root_off = ET.fromstring(zf.read("word/document.xml"))
        body_off = doc_root_off.find(_w("body"))
        assert body_off is not None
        assert body_off.find(_w("tbl")) is None
        assert "谈判修改建议对照表" not in "".join(doc_root_off.itertext())
        assert "word/comments.xml" in zf.namelist()


def test_annotated_docx_empty_findings_fallback_row_and_no_sectpr():
    # 构造一个不含 <w:sectPr> 的极简合法 docx ZIP，验证附录直接追加到 <w:body> 末尾且无命中时写入兜底提示行
    base_bytes = _sample_docx_bytes(["第一条 双方平等自愿订立本合同。"])
    with zipfile.ZipFile(BytesIO(base_bytes), "r") as zin:
        entries = {name: zin.read(name) for name in zin.namelist()}
    doc_root = ET.fromstring(entries["word/document.xml"])
    body = doc_root.find(_w("body"))
    assert body is not None
    for sect in list(body.findall(_w("sectPr"))):
        body.remove(sect)
    entries["word/document.xml"] = ET.tostring(doc_root, encoding="utf-8", xml_declaration=True)
    no_sect_buf = BytesIO()
    with zipfile.ZipFile(no_sect_buf, "w", zipfile.ZIP_DEFLATED) as zout:
        for name, data in entries.items():
            zout.writestr(name, data)

    clean_result = {
        "filename": "clean.docx",
        "rule_result": {"text": "第一条 双方平等自愿订立本合同。", "scenario": "通用", "compliance_result": {"risk_score": 0, "findings": []}},
        "completeness_result": {"missing_labels": [], "items": []},
        "stance_result": {"stance_label": "中立审查", "focused_findings": [], "asymmetry_alerts": []},
        "custom_rules_result": {"status": "skipped", "matches": []},
        "critic_result": {"flags": []},
    }
    out_bytes = build_annotated_docx(clean_result, source_docx_bytes=no_sect_buf.getvalue(), include_revision_appendix=True)
    with zipfile.ZipFile(BytesIO(out_bytes), "r") as zf:
        out_root = ET.fromstring(zf.read("word/document.xml"))
        out_body = out_root.find(_w("body"))
        assert out_body is not None
        children = list(out_body)
        assert children[-1].tag == _w("tbl")
        tbl_text = "".join(children[-1].itertext())
        assert "本合同未检出红线或待补全项，仍需人工复核。" in tbl_text
