"""Regressions from the isolated functional audit."""
from contextlib import closing, ExitStack
from datetime import datetime, timedelta

from fastapi.testclient import TestClient
import pytest
from sqlalchemy import func, inspect, select

from src.api.workspace import create_workspace_app
from src.auth.security import migrate_auth_v2
from src.notify.service import SHANGHAI
from src.persistence import Database, Principal, Repository, StoreError
from src.persistence.database import utc_now
from src.persistence.models import Base, ObligationAudit, Review, SchemaMigration
from src.persistence.review_workflow import FindingReview, ReviewComparison
from src.services.review import ReviewService
from tests.test_w4_persistence import fixture_result


@pytest.fixture
def old_database():
    db = Database.for_sqlite_fixture(":memory:")
    Base.metadata.create_all(db.engine)
    with db.session() as session:
        session.add(SchemaMigration(version=1, checksum=db._MIGRATION_CHECKSUM, applied_at_utc=utc_now()))
    try:
        yield db
    finally:
        db.dispose()


def test_workflow_upgrade_preserves_an_existing_review_and_marker(old_database):
    db = old_database
    repo = Repository(db)
    actor = Principal("anonymous", "a" * 64)
    review = fixture_result()
    repo.save_review(review, actor)
    before = repo.get_review(review["review_id"], actor)
    with db.session() as session:
        marker = session.get(SchemaMigration, 1).applied_at_utc

    assert db.migrate()["review_workflow"] == {"schema_version": 4, "applied": True}
    assert db.migrate()["review_workflow"] == {"schema_version": 4, "applied": False}
    assert repo.get_review(review["review_id"], actor) == before
    with db.session() as session:
        assert session.get(SchemaMigration, 1).applied_at_utc == marker
        assert session.get(SchemaMigration, 4) is not None


def test_workflow_migration_rejects_unrecognized_existing_table(old_database):
    db = old_database
    with db.engine.begin() as connection:
        connection.exec_driver_sql("CREATE TABLE finding_reviews (id INTEGER PRIMARY KEY)")
    with pytest.raises(StoreError, match="表结构需核对"):
        db.migrate()
    assert "review_comparisons" not in inspect(db.engine).get_table_names()
    with db.session() as session:
        assert session.get(SchemaMigration, 4) is None


@pytest.fixture
def workspace(old_database, tmp_path, monkeypatch):
    db = old_database
    migrate_auth_v2(db)
    monkeypatch.setenv("CONTRACT_REVIEW_JWT_SECRET", "isolated test signing material " * 2)

    def new_app():
        return create_workspace_app(ReviewService(tmp_path), database=db, with_ui=False, prepare=False)

    app = new_app()
    with ExitStack() as stack:
        owner, peer, guest = [stack.enter_context(closing(TestClient(app))) for _ in range(3)]
        for client, email in ((owner, "owner@example.invalid"), (peer, "peer@example.invalid")):
            client.post("/api/auth/register", json={"login": email, "password": "Isolated-fixture-10!"}).raise_for_status()
        actor = Principal("user", owner.get("/api/auth/me").json()["id"])
        repo = app.state.workspace.repository
        left = fixture_result("第一条 付款\n甲方支付十元。".encode())
        right = fixture_result("第一条 付款\n甲方支付二十元。".encode())
        contract = repo.save_review(left, actor)["id"]
        repo.save_review(right, actor, contract)
        pair = {"left_id": left["review_id"], "right_id": right["review_id"]}
        yield db, owner, peer, guest, actor, contract, pair, new_app


def test_old_database_can_compare_until_migration_adds_history(workspace):
    db, owner, _, _, _, _, pair, _ = workspace
    result = owner.post("/api/compare", json=pair)
    assert result.status_code == 200 and result.json()["comparison_saved"] is False
    assert owner.get("/api/compare", params=pair).status_code == 404
    db.migrate()
    assert owner.post("/api/compare", json=pair).json()["comparison_saved"] is True


def test_saved_comparison_survives_app_restart_and_keeps_order(workspace):
    db, owner, peer, _, _, _, pair, new_app = workspace
    db.migrate()
    saved = owner.post("/api/compare", json=pair).raise_for_status().json()
    assert saved["comparison_saved"] is True
    assert saved == owner.post("/api/compare", json=pair).json()
    with closing(TestClient(new_app())) as reopened:
        reopened.post("/api/auth/login", json={"login": "owner@example.invalid",
                                               "password": "Isolated-fixture-10!"}).raise_for_status()
        assert reopened.get("/api/compare", params=pair).json() == saved
        assert reopened.get("/api/compare").json() == saved
    assert peer.get("/api/compare", params=pair).status_code == 404
    reverse = owner.post("/api/compare", json={"left_id": pair["right_id"], "right_id": pair["left_id"]}).json()
    assert reverse["left"]["review_id"] == pair["right_id"]
    with db.session() as session:
        assert session.scalar(select(func.count()).select_from(ReviewComparison)) == 2


def test_finding_opinion_is_scoped_and_separate_from_the_review_snapshot(workspace):
    db, owner, peer, guest, actor, _, pair, _ = workspace
    db.migrate()
    base = "/api/review/" + pair["left_id"]
    before = owner.get(base).json()
    pending = owner.get(base + "/findings").json()["items"][0]
    target = base + f"/findings/{pending['finding_id']}/human-review"
    body = {"note": "已对照测试夹具原文。", "confirmed": True}
    assert pending["status"] == "pending"
    assert guest.put(target, json=body).status_code == 401
    assert peer.put(target, json=body).status_code == 404
    assert owner.put(target, json={**body, "confirmed": False}).status_code == 422
    wrong = target.replace(pair["left_id"], pair["right_id"])
    assert owner.put(wrong, json=body).status_code == 404
    saved = owner.put(target, json=body).raise_for_status().json()
    assert saved["status"] == "reviewed" and saved["reviewer_user_id"] == actor.id
    assert saved == owner.put(target, json=body).json()
    assert owner.get(base + "/findings").json()["items"] == [saved]
    assert owner.get(base).json() == before
    with db.session() as session:
        assert session.scalar(select(func.count()).select_from(FindingReview)) == 1
        assert session.get(Review, pair["left_id"]).result_json["rule_result"] == before["rule_result"]


def test_archived_opinions_remain_read_only_downloadable_and_bound_to_their_review(workspace):
    from bs4 import BeautifulSoup

    db, owner, peer, guest, _, contract, pair, _ = workspace
    export = f'/api/contracts/{contract}/export'
    assert owner.get(export, params={'confirmed': True}).json()['finding_reviews'] == {
        'status': 'unavailable', 'reviews': [],
    }
    db.migrate()
    left, right = [f'/api/review/{pair[key]}' for key in ('left_id', 'right_id')]
    snapshots = owner.get(export, params={'confirmed': True}).raise_for_status().json()['reviews']
    notes = ['核验意见\n<script>夹具文本</script>', '另一版本的独立意见']
    saved = []
    for path, note in zip((left, right), notes, strict=True):
        assert owner.get(path + '/findings', params={'archived': True}).status_code == 404
        assert owner.get(path + '/findings/report.html', params={'archived': True}).status_code == 404
        [item] = owner.get(path + '/findings').raise_for_status().json()['items']
        write = path + f'/findings/{item["finding_id"]}/human-review'
        saved.append(owner.put(write, json={'note': note, 'confirmed': True}).raise_for_status().json())
        assert owner.get(path + '/findings/report.html').raise_for_status().headers['cache-control'] == 'private, no-store'

    owner.delete(f'/api/contracts/{contract}', params={'confirmed': True}).raise_for_status()
    archived = {'archived': True}
    for path, item, note in zip((left, right), saved, notes, strict=True):
        assert owner.get(path + '/findings').status_code == 404
        assert owner.get(path + '/findings/report.html').status_code == 404
        assert peer.get(path + '/findings', params=archived).status_code == 404
        assert peer.get(path + '/findings/report.html', params=archived).status_code == 404
        assert guest.get(path + '/findings/report.html', params=archived).status_code == 401
        assert owner.get(path + '/findings', params=archived).raise_for_status().json()['items'] == [item]
        write = path + f'/findings/{item["finding_id"]}/human-review'
        assert owner.put(write, params=archived, json={'note': '归档后不可覆盖', 'confirmed': True}).status_code == 404
        report = owner.get(path + '/findings/report.html', params=archived).raise_for_status()
        assert report.headers['cache-control'] == 'private, no-store'
        assert report.headers['content-disposition'].endswith('-checklist.html"')
        html = BeautifulSoup(report.text, 'html.parser')
        assert html.select_one('p.od-review-note').text == note
        assert html.select_one('time').text == item['reviewed_at_utc']
        assert html.select_one('blockquote').text == item['text']
        assert not html.select('script, iframe, img, link')
        assert '已复核 1 / 1' in html.text and '归档审查' in html.text

    assert owner.get(export).status_code == 422
    assert peer.get(export, params={'confirmed': True}).status_code == 404
    exported = owner.get(export, params={'confirmed': True}).raise_for_status().json()
    assert exported['reviews'] == snapshots
    assert exported['finding_reviews'] == {
        'status': 'available',
        'reviews': [{'review_id': snapshot['review_id'], 'items': [item]}
                    for snapshot, item in zip(snapshots, saved, strict=True)],
    }


def test_manual_obligation_retries_keep_one_audit_and_notification(workspace):
    db, owner, _, _, _, contract, _, _ = workspace
    due = (datetime.now(SHANGHAI).date() + timedelta(days=10)).isoformat()
    body = {"contract_id": contract, "description": "测试夹具交付",
            "due_date": due, "source_note": "测试夹具日期依据"}
    first = owner.post("/api/obligations", json=body).raise_for_status().json()
    duplicate = owner.post("/api/obligations", json={**body, "description": " 测试夹具交付 "}).json()
    assert duplicate["id"] == first["id"] and duplicate["already_saved"] is True
    notices = owner.post("/api/reminders/run").raise_for_status().json()
    assert notices["created_count"] == 1
    assert owner.post("/api/reminders/run").json()["created_count"] == 0
    with db.session() as session:
        assert session.scalar(select(func.count()).select_from(ObligationAudit)) == 1
