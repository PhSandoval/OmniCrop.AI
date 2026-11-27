"""Painel administrativo de acessos — visível apenas para e-mails em ADMIN_EMAILS."""
import sys
from pathlib import Path

import pandas as pd
import streamlit as st

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from src.ui.components.styles import inject_css
from src.ui.components.header import render_sidebar, render_page_header
from src.utils.analytics import get_visit_stats, is_admin

st.set_page_config(page_title="Acessos · OmniCrop AI", page_icon="src/ui/assets/logo.png", layout="wide")
inject_css()

user = st.session_state.get("user")
if not user:
    st.session_state["show_landing"] = True
    st.switch_page("app.py")
    st.stop()

if not is_admin(getattr(user, "email", None)):
    st.error("Acesso restrito ao administrador.")
    st.stop()

render_sidebar({}, None)
render_page_header("Painel de Acessos", "VISITANTES · ENGAJAMENTO · USUÁRIOS IDENTIFICADOS")

try:
    stats = get_visit_stats(st.session_state.get("access_token"))
except Exception:
    st.error("Não foi possível carregar as métricas. Verifique se a tabela `site_visits` foi criada no Supabase.")
    st.stop()

c1, c2, c3, c4 = st.columns(4)
c1.metric("Visitantes únicos hoje", stats["unique_sessions_today"])
c2.metric("Visitantes únicos (total)", stats["unique_sessions_total"])
c3.metric("Visitas hoje", stats["visits_today"])
c4.metric("Usuários identificados", len(stats["identified_users"]))

by_event = stats["by_event"]
e1, e2, e3 = st.columns(3)
e1.metric("Testaram o Modo Demo", by_event.get("demo_start", 0))
e2.metric("Logins", by_event.get("login", 0))
e3.metric("Cadastros", by_event.get("register", 0))

st.markdown('<div class="sec-header">Visitas nos últimos 7 dias</div>', unsafe_allow_html=True)
st.bar_chart(pd.Series(stats["daily_visits"], name="Visitas"))

st.markdown('<div class="sec-header">Usuários identificados (logados)</div>', unsafe_allow_html=True)
st.write(", ".join(stats["identified_users"]) or "Nenhum ainda.")

st.markdown('<div class="sec-header">Últimos eventos</div>', unsafe_allow_html=True)
if stats["recent"]:
    df = pd.DataFrame(stats["recent"])
    cols = [c for c in ["created_at", "event_type", "user_email", "session_id", "ip_hash", "user_agent", "referrer"] if c in df.columns]
    st.dataframe(df[cols], use_container_width=True, hide_index=True)
else:
    st.info("Ainda sem eventos registrados.")
st.caption("IPs são armazenados apenas como hash salgado (LGPD). Visitantes anônimos aparecem por ID de sessão.")
