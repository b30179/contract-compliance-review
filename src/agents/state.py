"""Shared graph state; specialists own results and append diagnostic reducers."""

from __future__ import annotations

import operator
from typing import Annotated, Any, Literal, TypedDict


ContractType = Literal["采购", "销售", "劳务", "租赁", "其他"]
StageStatus = Literal["stub", "success", "empty", "skipped", "error"]


class ExtractionResult(TypedDict, total=False):
    status: StageStatus
    clauses: list[dict[str, Any]]
    message: str
    method: str
    template_blank: dict[str, Any] | None


class ComplianceResult(TypedDict, total=False):
    status: StageStatus
    findings: list[dict[str, Any]]
    risk_score: float | None
    law_ref: list[str | dict[str, Any]]
    message: str
    risk_score_scale: dict[str, Any] | str | None
    risk_distribution: dict[str, int]
    total_clauses: int
    rag: dict[str, Any]
    summary: dict[str, Any]
    scenario_focus: dict[str, Any]


class ReportResult(TypedDict, total=False):
    status: StageStatus
    markdown: str | None
    message: str


class ExtractionUpdate(TypedDict, total=False):
    clauses: list[dict[str, Any]]
    extraction_result: ExtractionResult
    events: list[str]


class ComplianceUpdate(TypedDict):
    compliance_result: ComplianceResult
    events: list[str]


class ReportUpdate(TypedDict):
    report_result: ReportResult
    events: list[str]


class AgentState(TypedDict, total=False):
    record_id: str
    record_kind: str
    contract_id: str
    title: str
    text: str
    type: ContractType
    original_type: str
    type_method: str
    type_reason: str
    classification_override: dict[str, Any]
    scenario: str
    scenario_method: str
    scenario_confidence: float
    scenario_evidence: list[dict[str, Any]]
    scenario_reason: str
    scenario_policy: dict[str, Any]
    scenario_override: str
    clauses: list[dict[str, Any]]
    risk_score: float | None
    law_ref: list[str | dict[str, Any]]
    source: dict[str, Any]
    language: str
    document_status: str
    mode: Literal["offline_stub", "rule_based"]
    orchestration: Literal["sequential", "parallel", "multi_specialist"]
    stance: str
    review_date: str
    laws_path: str
    rag_index_path: str
    top_k: int
    input_warnings: list[str]
    input_text_source: str
    input_ocr_pages: list[dict[str, Any]]
    input_ocr_tables: list[dict[str, Any]]
    input_unreviewed_pages: list[int]
    structure_lost: bool
    input_path: str
    input_format: str
    input_sha256: str
    input_attribution_method: str
    risk_score_scale: dict[str, Any] | str | None
    review_summary: dict[str, Any]
    extraction_result: ExtractionResult
    compliance_result: ComplianceResult
    completeness_result: dict[str, Any]
    stance_result: dict[str, Any]
    custom_rules_result: dict[str, Any]
    critic_result: dict[str, Any]
    arbitration_matrix: dict[str, Any]
    collaboration_summary: dict[str, Any]
    report_result: ReportResult
    events: Annotated[list[str], operator.add]
    errors: Annotated[list[dict[str, Any]], operator.add]
    timings: Annotated[list[dict[str, Any]], operator.add]
    retry_events: Annotated[list[dict[str, Any]], operator.add]
