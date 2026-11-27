"""
Telemetria de acessos ao site (painel interno) - OmniCrop AI.

Registra eventos de visita no Supabase (`public.site_visits`) e agrega métricas para o
painel administrativo. Nenhuma notificação externa é enviada.

Privacidade (LGPD): o IP bruto NUNCA é persistido; guarda-se apenas um hash SHA-256 salgado
(permite contar visitantes únicos sem identificar o endereço). Visitantes anônimos são
identificados por um ID de sessão aleatório; usuários logados, pelo e-mail da conta.
"""
from __future__ import annotations

import hashlib
import os
import uuid
from collections import Counter
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional

import streamlit as st

from src.core.logger import logger

EVENT_VISIT = "visit"
EVENT_DEMO = "demo_start"
EVENT_LOGIN = "login"
EVENT_REGISTER = "register"
ALLOWED_EVENTS = (EVENT_VISIT, EVENT_DEMO, EVENT_LOGIN, EVENT_REGISTER)

_UA_MAX = 200


def _get_secret(key: str, default: str = "") -> str:
    val = os.environ.get(key)
    if val:
        return val
    try:
        return str(st.secrets.get(key, default))
    except Exception:
        return default


def hash_ip(ip: Optional[str]) -> Optional[str]:
    """Hash SHA-256 salgado do IP (nunca armazena o endereço bruto)."""
    if not ip:
        return None
    salt = _get_secret("ANALYTICS_SALT", "omnicrop-default-salt")
    return hashlib.sha256(f"{salt}:{ip}".encode("utf-8")).hexdigest()[:24]


def extract_client_info(headers: Any) -> Dict[str, Optional[str]]:
    """Extrai IP (hash), user-agent e referrer dos headers HTTP, tolerando ausência/erros."""
    try:
        h = {str(k).lower(): str(v) for k, v in dict(headers).items()}
    except Exception:
        h = {}
    forwarded = h.get("x-forwarded-for", "")
    ip = forwarded.split(",")[0].strip() if forwarded else h.get("x-real-ip")
    return {
        "ip_hash": hash_ip(ip),
        "user_agent": (h.get("user-agent") or "")[:_UA_MAX] or None,
        "referrer": (h.get("referer") or "")[:_UA_MAX] or None,
    }


def get_admin_emails() -> List[str]:
    raw = _get_secret("ADMIN_EMAILS", "")
    return [e.strip().lower() for e in raw.split(",") if e.strip()]


def is_admin(email: Optional[str]) -> bool:
    return bool(email) and email.strip().lower() in get_admin_emails()


def log_site_event(
    event_type: str,
    session_id: str,
    user_id: Optional[str] = None,
    user_email: Optional[str] = None,
    headers: Any = None,
    access_token: Optional[str] = None,
) -> bool:
    """Grava um evento de acesso. Nunca levanta exceção (telemetria não pode quebrar o app)."""
    if event_type not in ALLOWED_EVENTS:
        return False
    try:
        from src.data.db import get_supabase

        info = extract_client_info(headers)
        payload = {
            "session_id": str(session_id),
            "event_type": event_type,
            "user_id": str(user_id) if user_id else None,
            "user_email": user_email,
            **info,
        }
        get_supabase(access_token).table("site_visits").insert(payload).execute()
        return True
    except Exception as exc:
        logger.warning(f"Falha ao registrar evento de acesso: {exc}")
        return False


def track_session_visit() -> None:
    """Registra a visita uma única vez por sessão do navegador."""
    if st.session_state.get("_visit_tracked"):
        return
    st.session_state["_visit_tracked"] = True
    session_id = st.session_state.setdefault("_analytics_sid", uuid.uuid4().hex)
    try:
        headers = st.context.headers
    except Exception:
        headers = None
    user = st.session_state.get("user")
    log_site_event(
        EVENT_VISIT,
        session_id,
        user_id=getattr(user, "id", None),
        user_email=getattr(user, "email", None),
        headers=headers,
        access_token=st.session_state.get("access_token"),
    )


def track_event(event_type: str, user: Any = None) -> bool:
    """Registra evento de engajamento (demo, login, cadastro) reutilizando o ID de sessão."""
    session_id = st.session_state.setdefault("_analytics_sid", uuid.uuid4().hex)
    try:
        headers = st.context.headers
    except Exception:
        headers = None
    return log_site_event(
        event_type,
        session_id,
        user_id=getattr(user, "id", None),
        user_email=getattr(user, "email", None),
        headers=headers,
        access_token=st.session_state.get("access_token"),
    )


def get_visit_stats(access_token: Optional[str] = None, limit: int = 500) -> Dict[str, Any]:
    """Agrega métricas de acesso (somente leitura; protegido por RLS para administradores)."""
    from src.data.db import get_supabase

    res = (
        get_supabase(access_token)
        .table("site_visits")
        .select("*")
        .order("created_at", desc=True)
        .limit(limit)
        .execute()
    )
    rows: List[Dict[str, Any]] = res.data if getattr(res, "data", None) else []

    today = datetime.now(timezone.utc).date()
    week_ago = today - timedelta(days=6)

    def _day(row: Dict[str, Any]):
        try:
            return datetime.fromisoformat(str(row["created_at"]).replace("Z", "+00:00")).date()
        except Exception:
            return None

    visits = [r for r in rows if r.get("event_type") == EVENT_VISIT]
    sessions_total = {r.get("session_id") for r in rows if r.get("session_id")}
    sessions_today = {r.get("session_id") for r in rows if _day(r) == today and r.get("session_id")}
    daily = Counter(d for d in (_day(r) for r in visits) if d and d >= week_ago)
    identified = sorted({r["user_email"] for r in rows if r.get("user_email")})

    return {
        "total_events": len(rows),
        "unique_sessions_total": len(sessions_total),
        "unique_sessions_today": len(sessions_today),
        "visits_today": sum(1 for r in visits if _day(r) == today),
        "by_event": dict(Counter(r.get("event_type") for r in rows)),
        "daily_visits": {str(week_ago + timedelta(days=i)): daily.get(week_ago + timedelta(days=i), 0) for i in range(7)},
        "identified_users": identified,
        "recent": rows[:50],
    }
