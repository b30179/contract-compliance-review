"""W101 在线法规更新/同步工具及 deepseek-flash 运行配置离线闭环测试。"""
from __future__ import annotations

import json
import os
from pathlib import Path
import sqlite3
import tempfile
from types import SimpleNamespace
from unittest.mock import patch

import gradio as gr
import httpx
import pytest

from src.data_loader.preprocess import CHINA, base_record, source as build_source
from src.runtime import ROOT
from src.services.law_sync import (
    LawSyncValidationError,
    UPSTREAM_COMMIT_API,
    check_online_law_updates,
    inspect_local_laws_status,
    sync_online_laws,
)
from src.services.llm_engine import LLMRuntimeConfig
from src.services.statute_lookup import search_local_statutes
from src.ui.workspace import PAGE_PATHS, build_workspace
from tests.test_w4_readiness_ui import FixtureFacade
from tests.test_w90_matrix_amendment_statutes_backup import _isolated_app, _register_and_login


def _make_mock_laws_db_bytes(rows: list[dict]) -> bytes:
    """在内存/临时文件中构建最小可用的 china-law-mcp SQLite 字节流。"""
    (ROOT / ".runtime/tests").mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="w101-db-", dir=ROOT / ".runtime/tests") as td:
        db_path = Path(td) / "mock_laws.db"
        conn = sqlite3.connect(db_path)
        try:
            conn.execute(
                """
                CREATE TABLE laws (
                    law_id TEXT PRIMARY KEY,
                    law_name TEXT,
                    publish_date TEXT,
                    effective_date TEXT,
                    version_date TEXT,
                    status TEXT
                )
                """
            )
            conn.execute(
                """
                CREATE TABLE articles (
                    id INTEGER PRIMARY KEY,
                    law_id TEXT,
                    law_name TEXT,
                    article_no TEXT,
                    article_text TEXT,
                    status TEXT
                )
                """
            )
            seen_laws: set[str] = set()
            for r in rows:
                lid = r["law_id"]
                if lid not in seen_laws:
                    seen_laws.add(lid)
                    conn.execute(
                        "INSERT INTO laws VALUES (?, ?, ?, ?, ?, ?)",
                        (
                            lid,
                            r["law_name"],
                            r["publish_date"],
                            r["effective_date"],
                            r["version_date"],
                            r["status"],
                        ),
                    )
                conn.execute(
                    "INSERT INTO articles VALUES (?, ?, ?, ?, ?, ?)",
                    (
                        r["id"],
                        lid,
                        r["law_name"],
                        r["article_no"],
                        r["article_text"],
                        r["status"],
                    ),
                )
            conn.commit()
        finally:
            conn.close()
        return db_path.read_bytes()


def _seed_isolated_laws_jsonl(app_root: Path) -> Path:
    processed = app_root / "data" / "processed"
    processed.mkdir(parents=True, exist_ok=True)
    laws_file = processed / "laws.jsonl"

    ccl_row = base_record(
        "ccl-law:1",
        "law",
        "当事人应当按照约定全面履行自己的义务。",
        "",
        build_source("CCL-DRR", CHINA / "../CCL-DRR/CCL-DRR-main/candidate_law_4327.json", 1),
    )
    ccl_row.update(
        raw_fields={"id": 1, "law_title": "中华人民共和国民法典", "article_number": "第五百零九条"},
        law_ref=[{"law_title": "中华人民共和国民法典", "article_number": "第五百零九条"}],
    )

    old_china = base_record(
        "china-law:1",
        "law",
        "旧版仲裁协议条款原文。",
        "",
        build_source("china-law-mcp", CHINA / "data/laws.db", 1),
    )
    old_china.update(
        raw_fields={"id": 1, "law_id": "law-arb-old", "law_name": "中华人民共和国仲裁法", "article_no": "第十六条", "status": "已修改"},
        law_metadata={
            "law_id": "law-arb-old",
            "law_name": "中华人民共和国仲裁法",
            "publish_date": "2017-09-01",
            "effective_date": "2018-01-01",
            "version_date": "2018-01-01",
            "status": "已修改",
        },
        law_ref=[{"law_id": "law-arb-old", "law_title": "中华人民共和国仲裁法", "article_number": "第十六条", "status": "已修改"}],
    )

    with laws_file.open("w", encoding="utf-8", newline="\n") as fh:
        for obj in (ccl_row, old_china):
            fh.write(json.dumps(obj, ensure_ascii=False, separators=(",", ":")) + "\n")
    return laws_file


def _mock_transport(db_bytes: bytes, *, commit_sha: str = "abcdef1234567890abcdef1234567890abcdef12", fail_all: bool = False):
    def handler(request: httpx.Request) -> httpx.Response:
        if fail_all:
            raise httpx.ConnectError("mock offline", request=request)
        url = str(request.url)
        if url == UPSTREAM_COMMIT_API:
            return httpx.Response(
                200,
                json=[
                    {
                        "sha": commit_sha,
                        "html_url": f"https://github.com/thu-lawyer/china-law-mcp/commit/{commit_sha}",
                        "commit": {
                            "message": "chore: update 2026 statutes",
                            "committer": {"date": "2026-12-01T10:00:00Z"},
                        },
                    }
                ],
            )
        if url.endswith("/data/laws.db"):
            assert commit_sha in url and "/main/" not in url and "@main/" not in url
            return httpx.Response(200, content=db_bytes)
        return httpx.Response(404)

    return httpx.MockTransport(handler)


def test_deepseek_flash_runtime_config_selection():
    """验证模型名称 deepseek-flash（DeepSeek-V4.1-Flash 官方接口标识）可被正确解析。"""
    cfg = LLMRuntimeConfig.from_environment(
        {
            "CONTRACT_REVIEW_AGENT_LLM_ENABLED": "1",
            "CONTRACT_REVIEW_AGENT_LLM_PROVIDER": "deepseek",
            "CONTRACT_REVIEW_AGENT_LLM_MODEL": "deepseek-flash",
            "CONTRACT_REVIEW_LLM_API_KEY": "sk-unit-test-flash",
        }
    )
    assert cfg.enabled is True
    assert cfg.provider == "deepseek"
    assert cfg.model == "deepseek-flash"
    assert cfg.base_url == "https://api.deepseek.com/v1"
    assert cfg.api_key == "sk-unit-test-flash"


def test_law_sync_service_check_sync_backup_preserve_and_validation():
    """在隔离目录通过 MockTransport 验证检查更新、增量同步、原库备份、非上游条文保留及异常拦截。"""
    (ROOT / ".runtime/tests").mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="w101-sync-", dir=ROOT / ".runtime/tests") as td:
        app_root = Path(td)
        _seed_isolated_laws_jsonl(app_root)

        initial = inspect_local_laws_status(app_root)
        assert initial["exists"] is True
        assert initial["total_records"] == 2
        assert initial["source_counts"]["CCL-DRR"] == 1
        assert initial["source_counts"]["china-law-mcp"] == 1

        db_bytes = _make_mock_laws_db_bytes(
            [
                {
                    "id": 1,
                    "law_id": "law-arb-2026",
                    "law_name": "中华人民共和国仲裁法",
                    "article_no": "第十六条",
                    "article_text": "仲裁协议应当采用书面形式订立。",
                    "publish_date": "2025-09-12",
                    "effective_date": "2026-03-01",
                    "version_date": "2026-03-01",
                    "status": "现行有效",
                },
                {
                    "id": 2,
                    "law_id": "law-chem-2026",
                    "law_name": "中华人民共和国危险化学品安全法",
                    "article_no": "第一条",
                    "article_text": "为了加强危险化学品的安全管理，保障人民群众生命财产安全，制定本法。",
                    "publish_date": "2025-12-27",
                    "effective_date": "2026-05-01",
                    "version_date": "2026-05-01",
                    "status": "现行有效",
                },
            ]
        )

        # 1) 网络不可达降级不报错
        offline_check = check_online_law_updates(app_root, transport=_mock_transport(db_bytes, fail_all=True))
        assert offline_check["status"] == "unreachable"

        # 2) 在线检查检测到新提交
        check_res = check_online_law_updates(app_root, transport=_mock_transport(db_bytes))
        assert check_res["status"] == "checked"
        assert check_res["has_update"] is True
        assert check_res["upstream"]["commit_sha"] == "abcdef123456"

        # 3) 执行同步：保留 CCL-DRR、更新/新增 china-law、生成备份并触发重建回调
        triggered: list[bool] = []

        def publish(staged):
            staged.replace(app_root / "data/processed/laws.jsonl")
            triggered.append(True)
            return {"status": "preparing"}

        sync_res = sync_online_laws(
            app_root,
            transport=_mock_transport(db_bytes),
            publish_snapshot=publish,
        )
        assert sync_res["status"] == "updated"
        assert sync_res["diff"]["added_articles"] == 1
        assert sync_res["diff"]["updated_articles"] == 1
        assert sync_res["diff"]["removed_articles"] == 0
        assert triggered == [True]
        assert sync_res["backup_path"].startswith(".runtime/law_sync_backups/")
        assert (app_root / sync_res["backup_path"]).is_file()

        after_status = inspect_local_laws_status(app_root)
        assert after_status["total_records"] == 3  # 1 条 CCL-DRR + 2 条 china-law-mcp
        assert after_status["source_counts"]["CCL-DRR"] == 1
        assert after_status["latest_effective_date"] == "2026-05-01"
        assert after_status["eligible_today_records"] == 2

        lookup = search_local_statutes("危险化学品", root=app_root)
        assert lookup["total_hits"] == 1
        assert lookup["items"][0]["law_title"] == "中华人民共和国危险化学品安全法"

        # 4) 幂等检查：再次同步同一数据返回 up_to_date 且不重建
        triggered.clear()
        second = sync_online_laws(
            app_root,
            transport=_mock_transport(db_bytes),
            publish_snapshot=publish,
        )
        assert second["status"] == "up_to_date"
        assert triggered == []

        check_same = check_online_law_updates(app_root, transport=_mock_transport(db_bytes))
        assert check_same["has_update"] is False

        # 5) 损坏/非 SQLite 载荷被强校验拦截，原 laws.jsonl 完好无损
        before_text = (app_root / "data/processed/laws.jsonl").read_text(encoding="utf-8")
        with pytest.raises(LawSyncValidationError):
            sync_online_laws(app_root, transport=_mock_transport(b"not-a-sqlite-header-payload"))
        assert (app_root / "data/processed/laws.jsonl").read_text(encoding="utf-8") == before_text


def test_incomplete_snapshot_is_rejected_without_changing_source(tmp_path):
    target = _seed_isolated_laws_jsonl(tmp_path)
    before = target.read_bytes()
    with patch(__name__ + ".ROOT", tmp_path):
        incoming = _make_mock_laws_db_bytes([
            {
                "id": 2, "law_id": "new-id", "law_name": "隔离测试法规", "article_no": "第一条",
                "article_text": "隔离测试条文。", "publish_date": "2026-01-01", "effective_date": "2026-01-01",
                "version_date": "2026-01-01", "status": "现行有效",
            },
        ])
    with pytest.raises(LawSyncValidationError, match="缺少本地已有的 1 条同源记录"):
        sync_online_laws(tmp_path, transport=_mock_transport(incoming))
    assert target.read_bytes() == before
    assert not (tmp_path / ".runtime/law_sync_backups").exists()
    assert not (tmp_path / ".runtime/law_sync_state.json").exists()

    result = sync_online_laws(tmp_path, transport=_mock_transport(incoming, commit_sha="unknown"))
    assert result["status"] == "unreachable"
    assert target.read_bytes() == before


def test_law_sync_api_permissions_confirmation_and_ui_mounting(monkeypatch):
    """验证 /api/statutes/sync/* 的游客拦截、二次确认门禁、审计记录，以及 UI 按钮与 queue=False 契约。"""
    monkeypatch.delenv("CONTRACT_REVIEW_LAW_SYNC_MAINTAINER_IDS", raising=False)
    with _isolated_app(with_ui=False) as (anon_client, service, _db, app, app_root):
        target = _seed_isolated_laws_jsonl(app_root)
        before = target.read_bytes()
        prior = service.readiness(start_if_needed=False)
        assert prior["status"] == "ready"
        status_resp = anon_client.get("/api/statutes/sync/status")
        assert status_resp.status_code == 200
        assert status_resp.json()["total_records"] == 2
        assert status_resp.json()["can_publish"] is False

        # 未确认外发 -> 422
        assert anon_client.post("/api/statutes/sync/check", json={}).status_code == 422
        # 匿名游客执行写入同步 -> 403
        assert anon_client.post("/api/statutes/sync/run", json={"confirmed_online": True}).status_code == 403

        user_client = type(anon_client)(app)
        try:
            _register_and_login(user_client, "w101-lawsync")
            denied = user_client.post("/api/statutes/sync/run", json={"confirmed_online": True})
            assert denied.status_code == 403
            assert denied.json()["detail"]["code"] == "law_sync_maintainer_required"
            assert target.read_bytes() == before
            account_id = user_client.get("/api/auth/me").raise_for_status().json()["id"]
            monkeypatch.setenv("CONTRACT_REVIEW_LAW_SYNC_MAINTAINER_IDS", account_id)
            assert user_client.get("/api/statutes/sync/status").json()["can_publish"] is True
            assert anon_client.get("/api/statutes/sync/status").json()["can_publish"] is False
            assert user_client.post("/api/statutes/sync/run", json={}).status_code == 422

            db_bytes = _make_mock_laws_db_bytes(
                [
                    {
                        "id": 1,
                        "law_id": "law-new-2026",
                        "law_name": "中华人民共和国测试新法",
                        "article_no": "第一条",
                        "article_text": "新法条文内容用于验证登录态在线同步审计闭环。",
                        "publish_date": "2026-01-01",
                        "effective_date": "2026-06-01",
                        "version_date": "2026-06-01",
                        "status": "现行有效",
                    },
                    {
                        "id": 9, "law_id": "law-second", "law_name": "隔离测试另一部法",
                        "article_no": "第一条", "article_text": "第二部测试法规的第一条。",
                        "publish_date": "2026-01-01", "effective_date": "2026-01-01",
                        "version_date": "2026-01-01", "status": "现行有效",
                    },
                ]
            )
            real_httpx_client = httpx.Client
            with patch("httpx.Client") as mock_http_cls:
                mock_http_cls.side_effect = lambda *a, **kw: real_httpx_client(
                    transport=_mock_transport(db_bytes),
                    timeout=kw.get("timeout", 15.0),
                    headers=kw.get("headers"),
                )

                chk = user_client.post("/api/statutes/sync/check", json={"confirmed_online": True})
                assert chk.status_code == 200
                assert chk.json()["status"] == "checked"

                with service._prepare_lock:
                    busy = user_client.post("/api/statutes/sync/run", json={"confirmed_online": True})
                    assert busy.status_code == 409
                    assert target.read_bytes() == before

                run = user_client.post("/api/statutes/sync/run", json={"confirmed_online": True})
                assert run.status_code == 200
                body = run.json()
                assert body["status"] == "updated"
                assert body["diff"]["added_articles"] == 1
                assert body["index_rebuild_triggered"] is True
                assert body["local"]["index_readiness"]["status"] == "preparing"
                assert "已同步并刷新索引" not in body["html"]
                service._prepare_thread.join(timeout=120)
                ready = service.readiness(start_if_needed=False)
                assert ready["status"] == "ready", ready
                assert ready["fingerprint"] != prior["fingerprint"]
                assert ready["indexed_count"] == body["local"]["eligible_today_records"]

            audit = user_client.get("/api/audit-logs?action=law_sync").raise_for_status().json()
            assert audit["items"] and audit["items"][0]["action"] == "law_sync"
        finally:
            service.stop_preparation()
            user_client.close()

    # UI 控件与 queue=False 校验
    pages = build_workspace(FixtureFacade())
    lib_page = pages[PAGE_PATHS["auth-library"]]
    rep_page = pages[PAGE_PATHS["report"]]

    lib_ids = {c["props"].get("elem_id") for c in lib_page.config["components"] if isinstance(c.get("props"), dict)}
    rep_ids = {c["props"].get("elem_id") for c in rep_page.config["components"] if isinstance(c.get("props"), dict)}
    assert {
        "library-law-sync-confirm",
        "library-law-sync-refresh-btn",
        "library-law-sync-check-btn",
        "library-law-sync-run-btn",
        "library-law-sync-status",
    }.issubset(lib_ids)
    assert "report-statute-sync-link" in rep_ids
    publish_button = next(c for c in lib_page.config["components"] if c["props"].get("elem_id") == "library-law-sync-run-btn")
    assert publish_button["props"]["interactive"] is False

    # 确认 08-auth-library 所有 page.load 均关闭 SSE queue
    for dep in lib_page.fns.values():
        targets = getattr(dep, "targets", [])
        if any(t[1] == "load" for t in targets):
            assert getattr(dep, "queue", None) is False

    req = SimpleNamespace(query_params={})
    check_fn = next(dep.fn for dep in lib_page.fns.values() if getattr(dep.fn, "__name__", "") == "check_law_sync_ui")
    run_fn = next(dep.fn for dep in lib_page.fns.values() if getattr(dep.fn, "__name__", "") == "run_law_sync_ui")
    with pytest.raises(gr.Error, match="确认本次发送范围"):
        check_fn(req)
    with pytest.raises(gr.Error, match="确认本次发送范围"):
        run_fn(req, confirmed_online=False)


def test_qa_hardening_backup_auth_batch_404_statute_testid_and_preflight_hint():
    """验证黑盒检出的 4 项修复：备份匿名拦 401、全无权批量履约拦 404、法规快查空态保留 testid、preflight .env 提示。"""
    from src.services.statute_lookup import render_statute_lookup_html

    empty_html = render_statute_lookup_html({"query": "", "law_filter": "", "total_scanned": 10, "items": []})
    miss_html = render_statute_lookup_html({"query": "不存在词", "law_filter": "", "total_scanned": 10, "items": []})
    assert 'data-testid="report-statute-results"' in empty_html
    assert 'data-testid="report-statute-results"' in miss_html

    with _isolated_app(with_ui=False) as (anon_client, _service, _db, app, _app_root):
        assert anon_client.get("/api/workspace/config-backup.zip").status_code == 403

        owner = type(anon_client)(app)
        peer = type(anon_client)(app)
        try:
            _register_and_login(owner, "w101-obl-owner")
            _register_and_login(peer, "w101-obl-peer")
            rev = owner.post(
                "/api/review/text",
                json={"title": "权限测试合同", "text": "甲方：A\n乙方：B\n第一条 按期付款。", "mode": "rule_based"},
            ).raise_for_status().json()
            cid = owner.get(f"/api/review/{rev['review_id']}").raise_for_status().json()["db_contract_id"]
            obl = owner.post(
                "/api/obligations",
                json={"contract_id": cid, "description": "付首款", "due_date": "2026-12-30", "source_note": "第1条"},
            ).raise_for_status().json()

            assert peer.post(
                "/api/obligations/batch",
                json={"obligation_ids": [obl["id"]], "action": "complete"},
            ).status_code == 404
            assert anon_client.post(
                "/api/obligations/batch",
                json={"obligation_ids": [obl["id"]], "action": "complete"},
            ).status_code in {401, 404}
        finally:
            owner.close()
            peer.close()

    if (ROOT / ".env").is_file():
        import subprocess
        import sys

        clean_env = {k: v for k, v in os.environ.items() if not k.startswith("CONTRACT_REVIEW_DB_") and k != "CONTRACT_REVIEW_JWT_SECRET" and k != "CONTRACT_REVIEW_DATABASE_URL"}
        proc = subprocess.run(
            [sys.executable, "-B", "scripts/preflight_env.py", "--check"],
            cwd=ROOT,
            env=clean_env,
            capture_output=True,
            text=True,
            encoding="utf-8",
            timeout=30,
        )
        assert proc.returncode == 1
        assert "start.bat --check" in proc.stdout


def test_deepseek_flash_disables_thinking_by_default_and_atom_fallback_on_403():
    """验证 deepseek-flash 结构化 JSON 请求默认关闭思考模式（防 2000 token 截断），以及 GitHub 403 限流时自动回退 Atom。"""
    import asyncio
    from src.services.law_sync import UPSTREAM_COMMIT_ATOM
    from src.services.llm_engine import LLMJsonClient

    seen_bodies: list[dict] = []

    def llm_handler(request: httpx.Request) -> httpx.Response:
        seen_bodies.append(json.loads(request.content.decode("utf-8")))
        return httpx.Response(
            200,
            json={
                "model": "deepseek-flash",
                "choices": [{"message": {"content": '{"ok": true}'}}],
                "usage": {"prompt_tokens": 10, "completion_tokens": 5, "total_tokens": 15},
            },
        )

    transport = httpx.MockTransport(llm_handler)
    flash_cfg = LLMRuntimeConfig.from_environment(
        {
            "CONTRACT_REVIEW_AGENT_LLM_ENABLED": "1",
            "CONTRACT_REVIEW_AGENT_LLM_PROVIDER": "deepseek",
            "CONTRACT_REVIEW_AGENT_LLM_MODEL": "deepseek-flash",
            "CONTRACT_REVIEW_LLM_API_KEY": "sk-test-flash",
        }
    )
    res1 = asyncio.run(LLMJsonClient(flash_cfg, transport=transport).chat_json("sys", {"k": 1}))
    assert res1["ok"] is True
    assert seen_bodies[0]["thinking"] == {"type": "disabled"}

    enabled_cfg = LLMRuntimeConfig.from_environment(
        {
            "CONTRACT_REVIEW_AGENT_LLM_ENABLED": "1",
            "CONTRACT_REVIEW_AGENT_LLM_PROVIDER": "deepseek",
            "CONTRACT_REVIEW_AGENT_LLM_MODEL": "deepseek-flash",
            "CONTRACT_REVIEW_AGENT_LLM_THINKING": "enabled",
            "CONTRACT_REVIEW_LLM_API_KEY": "sk-test-flash",
        }
    )
    asyncio.run(LLMJsonClient(enabled_cfg, transport=transport).chat_json("sys", {"k": 2}))
    assert seen_bodies[1]["thinking"] == {"type": "enabled"}

    atom_xml = """<?xml version="1.0" encoding="UTF-8"?>
<feed xmlns="http://www.w3.org/2005/Atom">
  <entry>
    <id>tag:github.com,2008:Grit::Commit/cb6adb1241b61471cb37cb899b5c97d6f2051a0b</id>
    <link type="text/html" rel="alternate" href="https://github.com/thu-lawyer/china-law-mcp/commit/cb6adb1241b61471cb37cb899b5c97d6f2051a0b"/>
    <title>china-law-mcp v0.1.0：更新法规</title>
    <updated>2026-10-04T03:43:51Z</updated>
  </entry>
</feed>"""

    def atom_handler(request: httpx.Request) -> httpx.Response:
        if str(request.url) == UPSTREAM_COMMIT_API:
            return httpx.Response(403, json={"message": "API rate limit exceeded"})
        if str(request.url) == UPSTREAM_COMMIT_ATOM:
            return httpx.Response(200, text=atom_xml)
        return httpx.Response(404)

    (ROOT / ".runtime/tests").mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="w101-atom-", dir=ROOT / ".runtime/tests") as td:
        app_root = Path(td)
        _seed_isolated_laws_jsonl(app_root)
        chk = check_online_law_updates(app_root, transport=httpx.MockTransport(atom_handler))
        assert chk["status"] == "checked"
        assert chk["has_update"] is True
        assert chk["upstream"]["commit_sha"] == "cb6adb1241b6"
        assert chk["upstream"]["commit_date"] == "2026-10-04T03:43:51Z"
