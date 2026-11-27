"""Testes unitários para telemetria interna de acessos (src/utils/analytics.py)."""
from datetime import datetime, timezone
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

import streamlit as st

from src.utils.analytics import (
    EVENT_DEMO,
    EVENT_LOGIN,
    EVENT_VISIT,
    _get_secret,
    extract_client_info,
    get_admin_emails,
    get_visit_stats,
    hash_ip,
    is_admin,
    log_site_event,
    track_event,
    track_session_visit,
)


def test_get_secret_and_admin_checks(monkeypatch):
    monkeypatch.setenv("ADMIN_EMAILS", "Admin@Test.com, outro@test.com ")
    assert get_admin_emails() == ["admin@test.com", "outro@test.com"]
    assert is_admin("admin@test.com") is True
    assert is_admin("visitante@test.com") is False
    assert is_admin(None) is False

    # Fallback para st.secrets e exceção em st.secrets
    monkeypatch.delenv("ADMIN_EMAILS", raising=False)
    with patch.object(st, "secrets", {"ADMIN_EMAILS": "secret@admin.com"}):
        assert _get_secret("ADMIN_EMAILS") == "secret@admin.com"
    with patch.object(st, "secrets", MagicMock(get=MagicMock(side_effect=RuntimeError("no secrets")))):
        assert _get_secret("ADMIN_EMAILS", "fallback") == "fallback"


def test_hash_ip_and_extract_client_info(monkeypatch):
    monkeypatch.setenv("ANALYTICS_SALT", "salt-fixo")
    assert hash_ip(None) is None
    assert hash_ip("") is None
    h1 = hash_ip("200.10.20.30")
    assert h1 is not None and len(h1) == 24 and "200.10" not in h1

    info = extract_client_info(
        {
            "X-Forwarded-For": "200.10.20.30, 10.0.0.1",
            "User-Agent": "Mozilla/5.0",
            "Referer": "https://linkedin.com/feed",
        }
    )
    assert info["ip_hash"] == h1
    assert info["user_agent"] == "Mozilla/5.0"
    assert info["referrer"] == "https://linkedin.com/feed"

    # Headers inválidos não levantam erro
    bad_info = extract_client_info(12345)
    assert bad_info == {"ip_hash": None, "user_agent": None, "referrer": None}


def test_log_site_event_valid_invalid_and_exception():
    assert log_site_event("invalid_event", "sid1") is False

    mock_sb = MagicMock()
    with patch("src.data.db.get_supabase", return_value=mock_sb):
        ok = log_site_event(
            EVENT_LOGIN,
            "sid123",
            user_id="u1",
            user_email="user@test.com",
            headers={"X-Real-IP": "1.2.3.4"},
            access_token="tok",
        )
        assert ok is True
        mock_sb.table.assert_called_with("site_visits")

    with patch("src.data.db.get_supabase", side_effect=RuntimeError("db down")):
        assert log_site_event(EVENT_VISIT, "sid123") is False


def test_track_session_visit_and_track_event(monkeypatch):
    fake_state = {}
    monkeypatch.setattr(st, "session_state", fake_state)
    fake_ctx = SimpleNamespace(headers={"User-Agent": "TestBrowser"})
    monkeypatch.setattr(st, "context", fake_ctx, raising=False)

    with patch("src.utils.analytics.log_site_event", return_value=True) as mock_log:
        track_session_visit()
        # Segunda chamada na mesma sessão é ignorada (1 visita por sessão)
        track_session_visit()
        assert mock_log.call_count == 1
        assert fake_state["_visit_tracked"] is True

        assert track_event(EVENT_DEMO) is True
        assert mock_log.call_count == 2

    # Cobre fallback quando st.context.headers levanta exceção
    fake_state.clear()
    broken_ctx = MagicMock()
    type(broken_ctx).headers = property(lambda self: (_ for _ in ()).throw(RuntimeError("no ctx")))
    monkeypatch.setattr(st, "context", broken_ctx, raising=False)
    with patch("src.utils.analytics.log_site_event", return_value=True) as mock_log2:
        track_session_visit()
        track_event(EVENT_DEMO)
        assert mock_log2.call_count == 2


def test_get_visit_stats_aggregates_metrics():
    now_iso = datetime.now(timezone.utc).isoformat()
    sample_rows = [
        {"session_id": "s1", "event_type": EVENT_VISIT, "user_email": None, "created_at": now_iso},
        {"session_id": "s1", "event_type": EVENT_DEMO, "user_email": None, "created_at": now_iso},
        {"session_id": "s2", "event_type": EVENT_LOGIN, "user_email": "produtor@agro.com", "created_at": now_iso},
        {"session_id": "s3", "event_type": EVENT_VISIT, "user_email": None, "created_at": "data-invalida"},
    ]
    mock_sb = MagicMock()
    mock_sb.table.return_value.select.return_value.order.return_value.limit.return_value.execute.return_value = (
        SimpleNamespace(data=sample_rows)
    )

    with patch("src.data.db.get_supabase", return_value=mock_sb):
        stats = get_visit_stats(access_token="admin_jwt")

    assert stats["total_events"] == 4
    assert stats["unique_sessions_total"] == 3
    assert stats["unique_sessions_today"] == 2
    assert stats["visits_today"] == 1
    assert stats["by_event"][EVENT_DEMO] == 1
    assert stats["by_event"][EVENT_LOGIN] == 1
    assert stats["identified_users"] == ["produtor@agro.com"]
    assert len(stats["daily_visits"]) == 7
    assert len(stats["recent"]) == 4
