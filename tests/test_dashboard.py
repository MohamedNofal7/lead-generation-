"""Tests for Flask dashboard routes."""
import os
import pytest
from unittest.mock import patch, MagicMock

os.environ.setdefault("ANTHROPIC_API_KEY", "test-key")
os.environ.setdefault("DATABASE_URL", "sqlite:///:memory:")


@pytest.fixture
def mock_db_session():
    session = MagicMock()
    session.query.return_value.scalar.return_value = 0
    session.query.return_value.filter.return_value.scalar.return_value = 0
    session.query.return_value.filter.return_value.limit.return_value.all.return_value = []
    session.query.return_value.filter.return_value.order_by.return_value.limit.return_value.all.return_value = []
    session.query.return_value.join.return_value.filter.return_value.count.return_value = 0
    session.query.return_value.join.return_value.count.return_value = 0
    session.query.return_value.join.return_value.filter.return_value.order_by.return_value.offset.return_value.limit.return_value.all.return_value = []
    session.query.return_value.join.return_value.order_by.return_value.offset.return_value.limit.return_value.all.return_value = []
    session.query.return_value.distinct.return_value.all.return_value = []
    session.query.return_value.group_by.return_value.all.return_value = []
    session.query.return_value.order_by.return_value.first.return_value = None
    session.query.return_value.filter.return_value.all.return_value = []
    session.close = MagicMock()
    return session


@pytest.fixture
def app_client(mock_db_session):
    from dashboard.app import app
    app.config["TESTING"] = True
    app.config["SECRET_KEY"] = "test-secret"
    with patch("dashboard.app.init_db"):
        with patch("dashboard.app.get_db_session", return_value=mock_db_session):
            with app.test_client() as client:
                yield client, mock_db_session


def test_index_returns_200(app_client):
    client, _ = app_client
    resp = client.get("/")
    assert resp.status_code == 200


def test_leads_page_returns_200(app_client):
    client, _ = app_client
    resp = client.get("/leads")
    assert resp.status_code == 200


def test_leads_page_with_filters(app_client):
    client, _ = app_client
    resp = client.get("/leads?status=qualified&sector=fintech")
    assert resp.status_code == 200


def test_api_stats_returns_json(app_client):
    client, _ = app_client
    resp = client.get("/api/stats")
    assert resp.status_code == 200
    data = resp.get_json()
    assert "total" in data
    assert "by_status" in data
    assert "by_sector" in data


def test_lead_detail_404_for_missing(app_client):
    client, mock_session = app_client
    mock_session.query.return_value.filter.return_value.first.return_value = None
    resp = client.get("/leads/99999")
    assert resp.status_code in (302, 404)


def test_trigger_pipeline_redirects(app_client):
    client, _ = app_client
    with patch("dashboard.app.threading"):
        resp = client.post("/pipeline/run")
    assert resp.status_code == 302


def test_trigger_scrape_redirects(app_client):
    client, _ = app_client
    with patch("dashboard.app.threading"):
        resp = client.post("/pipeline/scrape")
    assert resp.status_code == 302
