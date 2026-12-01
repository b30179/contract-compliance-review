"""W92 配置预检、冲突与失败续跑验收。"""
from src.services.clause_library import ClauseLibraryStore
from src.services.workspace_backup import export_workspace_config_zip
from tests.test_w90_matrix_amendment_statutes_backup import _isolated_app, _register_and_login


RESTORE = "/api/workspace/config-restore"


def backup(*, clauses=None, playbooks=None, tags=None):
    return export_workspace_config_zip(
        custom_rules_payload={"rules": [{"name": "交付核对", "keywords": ["交付"]}]},
        clause_library_payload={"clauses": [{"title": "验收约定", "content": "到货后核验。"}] if clauses is None else clauses},
        playbooks=[{"name": "待移入策略", "stance": "party_a"}] if playbooks is None else playbooks,
        contract_tags=tags or {},
    )


def upload(client, contents, *, preview=False, token=None):
    return client.post(RESTORE + ("/preview" if preview else ""),
                       files={"file": ("配置.zip", contents, "application/zip")},
                       data={"preview_token": token} if token else None)


def test_preview_blocks_damaged_second_category_before_any_write_and_partial_retries(monkeypatch):
    with _isolated_app() as (client, _, _, _, _):
        _register_and_login(client, "w92-retry")
        malformed = backup(clauses=[{"title": "缺正文"}])
        preview = upload(client, malformed, preview=True).raise_for_status().json()
        assert not preview["can_apply"] and preview["clause_library"]["invalid"] == 1
        assert upload(client, malformed).status_code == 422
        assert client.get("/api/custom-rules").json()["items"] == []
        assert client.get("/api/audit-logs", params={"action": "config_restore"}).json()["items"] == []

        valid = backup()
        plan = upload(client, valid, preview=True).raise_for_status().json()
        assert plan["can_apply"] and plan["custom_rules"]["new"] == 1

        def disk_error(*args, **kwargs):
            raise OSError("临时夹具写入失败")

        with monkeypatch.context() as patches:
            patches.setattr(ClauseLibraryStore, "_write_unlocked", disk_error)
            receipt = upload(client, valid, token=plan["preview_token"]).raise_for_status().json()
        assert receipt["status"] == "partial"
        assert receipt["custom_rules"]["imported"] == 1
        assert receipt["clause_library"]["failed"] == 1
        assert receipt["playbooks"]["pending"] == 1
        assert upload(client, valid, token=plan["preview_token"]).status_code == 409

        again = upload(client, valid, preview=True).raise_for_status().json()
        assert again["custom_rules"]["existing"] == 1
        done = upload(client, valid, token=again["preview_token"]).raise_for_status().json()
        assert done["status"] == "applied"
        assert done["custom_rules"]["imported"] == 0 and done["clause_library"]["imported"] == 1
        assert done["playbooks"]["imported"] == 1
        assert not upload(client, valid, preview=True).json()["can_apply"]


def test_restore_preserves_current_tags_and_conflicting_strategy_and_scopes_previews():
    with _isolated_app() as (client, _, _, _, _):
        _register_and_login(client, "w92-owner")

        def submit(title):
            client.post("/api/review/text", json={"text": "第一条 合同条款由双方核验。", "title": title}).raise_for_status()
            return client.get("/api/contracts").json()["items"][0]["id"]

        foreign = submit("他人合同")
        first = backup(tags={foreign: {"tags": ["原账户标签"]}})
        foreign_token = upload(client, first, preview=True).json()["preview_token"]
        _register_and_login(client, "w92-target")
        owned = submit("当前合同")
        assert foreign != owned
        client.put(f"/api/contracts/{owned}/tags", json={"tags": ["保留"], "note": "本地备注"}).raise_for_status()
        client.post("/api/playbooks", json={"name": "本地策略", "stance": "neutral"}).raise_for_status()
        assert upload(client, first, token=foreign_token).status_code == 409
        contents = backup(
            playbooks=[{"name": "本地策略", "stance": "party_b"}, {"name": "包内同名", "stance": "party_a"},
                       {"name": "包内同名", "stance": "party_b"}],
            tags={foreign: {"tags": ["他人标签"]}, owned: {"tags": ["外来标签"], "note": "外来备注"}},
        )
        preview = upload(client, contents, preview=True).raise_for_status().json()
        assert preview["playbooks"]["conflict"] == 3
        assert preview["contract_tags"]["unowned"] == 1 and preview["contract_tags"]["conflict"] == 1
        assert foreign not in str(preview)
        result = upload(client, contents, token=preview["preview_token"]).raise_for_status().json()
        assert result["contract_tags"]["imported"] == 0
        tags = client.get("/api/library/tags").json()["items"]
        assert tags[owned]["tags"] == ["保留"] and tags[owned]["note"] == "本地备注" and foreign not in tags
        custom = [item for item in client.get("/api/playbooks").json()["items"] if not item["is_builtin"]]
        assert [(item["name"], item["stance"]) for item in custom] == [("本地策略", "neutral")]
