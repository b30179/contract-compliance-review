"""Database bootstrap regressions; no production credentials or destructive SQL."""
import os
from unittest.mock import MagicMock, patch

import pytest
from sqlalchemy.engine import URL, make_url

from src.persistence import Database, StoreError


def test_bootstrap_connects_without_selecting_a_database_that_may_not_exist():
    target = URL.create("mysql+pymysql", username="fixture", host="127.0.0.1", database="contract_review")
    database = Database(target)
    connection = MagicMock()
    server = MagicMock()
    server.connect.return_value.__enter__.return_value = connection

    def simulate_missing_target(url, **_options):
        # A driver would raise MySQL 1049 if bootstrap selected the missing DB.
        assert url.database is None
        assert url.host == target.host
        assert url.username == target.username
        return server

    with patch("src.persistence.database.create_engine", side_effect=simulate_missing_target):
        result = database.create_database()

    assert database._url.database == "contract_review"
    assert result["created_or_existing"] is True
    sql = str(connection.execute.call_args.args[0])
    assert sql == "CREATE DATABASE IF NOT EXISTS contract_review CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci"
    connection.commit.assert_called_once()
    server.dispose.assert_called_once()


def test_segmented_environment_works_without_database_url():
    values = {"CONTRACT_REVIEW_DB_HOST": "127.0.0.1", "CONTRACT_REVIEW_DB_PORT": "3306",
              "CONTRACT_REVIEW_DB_USER": "fixture", "CONTRACT_REVIEW_DB_NAME": "contract_review",
              "CONTRACT_REVIEW_DB_PASSWORD": "isolated fixture password"}
    with patch.dict(os.environ, values, clear=True):
        database = Database.from_environment()
    assert database._url.database == "contract_review"
    assert database._url.username == "fixture"
    assert database._url.port == 3306
    assert database._url.password == values["CONTRACT_REVIEW_DB_PASSWORD"]


def test_segmented_password_reserved_characters_round_trip_without_manual_quoting():
    password = "isolated fixture @:/?#%+& password"
    with patch.dict(os.environ, {"CONTRACT_REVIEW_DB_PASSWORD": password}, clear=True):
        database = Database.from_environment()
    assert make_url(database._url.render_as_string(hide_password=False)).password == password


def test_existing_complete_url_has_explicit_precedence_over_segments():
    complete = URL.create("mysql+pymysql", username="url_fixture", host="localhost", database="contract_review")
    with patch.dict(os.environ, {"CONTRACT_REVIEW_DATABASE_URL": str(complete),
                              "CONTRACT_REVIEW_DB_USER": "segments_fixture"}, clear=True):
        database = Database.from_environment()
    assert database._url.username == "url_fixture"


def test_no_database_configuration_keeps_anonymous_mode_available():
    with patch.dict(os.environ, {}, clear=True):
        assert Database.from_environment().health()["status"] == "unconfigured"


def test_partial_configuration_is_not_silently_treated_as_unconfigured():
    with patch.dict(os.environ, {"CONTRACT_REVIEW_DB_HOST": "127.0.0.1"}, clear=True):
        with pytest.raises(StoreError, match="CONTRACT_REVIEW_DB_PASSWORD"):
            Database.from_environment()


def test_explicit_empty_password_is_preserved():
    with patch.dict(os.environ, {"CONTRACT_REVIEW_DB_PASSWORD": ""}, clear=True):
        assert Database.from_environment()._url.password == ""


@pytest.mark.parametrize("field,value", [("PORT", "invalid"), ("HOST", "example.invalid"), ("NAME", "other_database")])
def test_invalid_segmented_configuration_has_safe_errors(field, value):
    password = "isolated fixture must not leak"
    with patch.dict(os.environ, {"CONTRACT_REVIEW_DB_PASSWORD": password,
                              "CONTRACT_REVIEW_DB_" + field: value}, clear=True):
        with pytest.raises(StoreError) as caught:
            Database.from_environment()
    assert caught.value.code == "database_configuration"
    assert password not in caught.value.message


@pytest.mark.parametrize("host", ["mysql", "db", "contract-review-mysql"])
def test_container_service_names_are_accepted_as_database_hosts(host):
    """docker compose 用单标签服务名连库；白名单要放行，否则容器里起不来。"""
    target = URL.create("mysql+pymysql", username="fixture", password="pw", host=host,
                        database="contract_review")
    assert Database(target)._url.host == host


@pytest.mark.parametrize("host", ["host.docker.internal", "evil.example.com", "mysql.example.com", "10.0.0.5"])
def test_dotted_or_remote_hosts_are_still_refused(host):
    """带点的域名和远程 IP 一律拒绝，避免把凭据发给外部主机。"""
    target = URL.create("mysql+pymysql", username="fixture", password="pw", host=host,
                        database="contract_review")
    with pytest.raises(StoreError) as caught:
        Database(target)
    assert caught.value.code == "database_configuration"
