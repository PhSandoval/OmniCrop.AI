"""Shared sidebar + page header renderer."""
import html
import streamlit as st
import pandas as pd
from datetime import datetime
from src.utils.farm_config import load_config


def render_sidebar(today: dict, resultado: dict | None) -> None:
    from pathlib import Path
    cfg = load_config() or {}
    crop_type = cfg.get("tipo_cultura") or "Cana-de-Açúcar"
    
    # Absolute path to logo
    base_dir = Path(__file__).resolve().parents[1] # points to frontend
    logo_path = str(base_dir / "assets" / "logo.png")
    
    with st.sidebar:
        # Logo / Brand Image
        st.markdown("<br>", unsafe_allow_html=True)
        c1, c2, c3 = st.columns([1, 1.5, 1])
        with c2:
            st.image(logo_path, use_container_width=True)

        st.markdown("""
<div style="padding:0px 4px 15px; text-align: center;">
    <div style="font-size:20px;font-weight:800;color:#fff;letter-spacing:-.02em;">
        OmniCrop AI
    </div>
    <div style="font-size:10px;color:rgba(180,230,180,.5);letter-spacing:.10em;text-transform:uppercase;margin-top:2px;">
        DSS · Satellite Virtual
    </div>
</div>
""", unsafe_allow_html=True)

        st.markdown("---")

        st.markdown("""
<div style="font-size:10px;font-weight:700;color:rgba(105,240,174,.7);
            text-transform:uppercase;letter-spacing:.12em;margin-bottom:12px;">
    Navegação
</div>
""", unsafe_allow_html=True)

        # Links
        st.page_link("app.py",                    label="Painel Geral")
        st.page_link("pages/2_Simulador.py",      label="Simulador")
        st.page_link("pages/3_Analise.py",        label="Análise")
        st.page_link("pages/4_Minha_Fazenda.py",       label="Minha Fazenda")
        st.page_link("pages/5_Configuracoes.py",         label="Configurações")
        st.page_link("pages/6_Assistente_de_Manejo.py", label="Assistente de Manejo")

        # Link e aviso de contador de acessos exclusivos para o administrador
        _curr_user = st.session_state.get("user")
        _user_email = getattr(_curr_user, "email", None)
        try:
            from src.utils.analytics import is_admin, get_visit_stats
            if is_admin(_user_email):
                st.page_link("pages/7_Painel_de_Acessos.py", label="Painel de Acessos (Admin)")
                if "_admin_visit_badge" not in st.session_state:
                    try:
                        _st = get_visit_stats(st.session_state.get("access_token"), limit=200)
                        st.session_state["_admin_visit_badge"] = (
                            _st["unique_sessions_today"],
                            _st["unique_sessions_total"],
                        )
                    except Exception:
                        st.session_state["_admin_visit_badge"] = None
                _badge = st.session_state.get("_admin_visit_badge")
                if _badge:
                    _hoje, _total = _badge
                    st.markdown(
                        f'<div style="background:rgba(16,185,129,.12);border:1px solid rgba(105,240,174,.35);'
                        f'border-radius:10px;padding:8px 10px;margin:6px 0 8px;font-size:11px;color:#A7F3D0;">'
                        f'<b>Acessos hoje:</b> {_hoje} · <b>Total único:</b> {_total}</div>',
                        unsafe_allow_html=True,
                    )
        except Exception:
            pass

        if st.button("Página Inicial", use_container_width=True):
            st.session_state['show_landing'] = True
            st.switch_page("app.py")

        st.markdown("---")

        # Farm Switcher (Multi-Tenant)
        if 'active_farm' in st.session_state and st.session_state['active_farm'] and 'user_farms' in st.session_state and isinstance(st.session_state['user_farms'], list) and len(st.session_state['user_farms']) > 1:
            farm_names = [f.get("farm_name", f"Fazenda {i}") for i, f in enumerate(st.session_state['user_farms'])]
            
            # Find active index
            active_id = st.session_state['active_farm'].get("id")
            active_idx = next((i for i, f in enumerate(st.session_state['user_farms']) if f.get("id") == active_id), 0)
                
            selected_name = st.selectbox("Mudar Fazenda", farm_names, index=active_idx)
            
            # If changed, update active farm and rerun
            if st.session_state['active_farm'].get("farm_name") != selected_name:
                selected_farm = next(f for f in st.session_state['user_farms'] if f.get("farm_name") == selected_name)
                st.session_state['active_farm'] = selected_farm
                st.rerun()

        # Farm status panel OR Public CTA
        if today is not None or resultado is not None:
            date_str = pd.to_datetime(today.get("date", "")).strftime("%d/%m/%Y") if today and today.get("date") else "—"
            ndvi_val = resultado["ndvi_previsto"] if resultado else None
            status_txt = resultado["status_vigor"] if resultado else "API Offline"
    
            if ndvi_val is not None:
                if ndvi_val >= 0.6:
                    color, dot = "#69F0AE", "#69F0AE"
                elif ndvi_val >= 0.4:
                    color, dot = "#FFD600", "#FFD600"
                else:
                    color, dot = "#EF5350", "#EF5350"
            else:
                color, dot = "#888", "#888"
    
            cfg = load_config() or {}
            
            farm_name = html.escape(str(cfg.get("farm_name", "Minha Fazenda")))
            city_name = html.escape(str(cfg.get("city", "Localização Desconhecida")))
            raw_status = status_txt.split("(")[0].strip() if (resultado and status_txt) else "Online" if resultado else "API Offline"
            status_label = html.escape(str(raw_status))
            
            html_str = f'''<div style="background:rgba(8,35,10,.55);border:1px solid rgba(100,220,100,.20);border-radius:12px;padding:16px;">
    <div style="font-size:10px;color:rgba(180,230,180,.55);text-transform:uppercase;letter-spacing:.10em;margin-bottom:10px;">Talhão Ativo</div>
    <div style="font-size:14px;font-weight:700;color:#fff;margin-bottom:4px;">{farm_name}</div>
    <div style="font-size:11px;color:rgba(180,230,180,.60);margin-bottom:12px;">{city_name}</div>
    <div style="font-size:10px;color:rgba(180,230,180,.45);margin-bottom:4px;">Última leitura</div>
    <div style="font-size:13px;font-weight:600;color:#fff;margin-bottom:12px;">{date_str}</div>
    <div style="display:flex;align-items:center;gap:8px;">
    <div style="width:8px;height:8px;border-radius:50%;background:{dot};box-shadow:0 0 6px {dot};"></div>
    <div style="font-size:11px;color:{color};font-weight:600;">{status_label}</div>
    </div>
    </div>'''
            st.markdown(html_str, unsafe_allow_html=True)

            if st.session_state.get('is_guest'):
                st.markdown("<br>", unsafe_allow_html=True)
                st.markdown("""
<div style="background:rgba(8,50,25,.70);border:1px solid rgba(105,240,174,.35);border-radius:12px;padding:14px;text-align:center;">
    <div style="font-size:11px;font-weight:700;color:#69F0AE;text-transform:uppercase;letter-spacing:.10em;margin-bottom:6px;">Modo Demonstração</div>
    <div style="font-size:11px;color:rgba(180,230,180,.80);margin-bottom:10px;line-height:1.4;">
        Dados temporários desta sessão.<br>Crie uma conta para salvar este talhão.
    </div>
</div>
""", unsafe_allow_html=True)
                if st.button("Salvar Fazenda (Criar Conta)", use_container_width=True, key="btn_guest_register_active", type="primary"):
                    st.session_state['guest_pending_farm'] = st.session_state.get('active_farm')
                    st.session_state['is_guest'] = False
                    st.session_state['active_farm'] = None
                    st.session_state['show_login'] = True
                    st.session_state['show_landing'] = False
                    st.switch_page("app.py")
        else:
            if st.session_state.get('is_guest'):
                st.markdown("""
<div style="background:rgba(8,50,25,.70);border:1px solid rgba(105,240,174,.35);border-radius:12px;padding:16px;text-align:center;">
    <div style="font-size:11px;font-weight:700;color:#69F0AE;text-transform:uppercase;letter-spacing:.10em;margin-bottom:8px;">Modo Demonstração</div>
    <div style="font-size:11px;color:rgba(180,230,180,.80);margin-bottom:14px;line-height:1.5;">
        Dados temporários desta sessão.<br>Crie uma conta para salvar sua fazenda.
    </div>
</div>
""", unsafe_allow_html=True)
                if st.button("Criar Conta / Salvar Fazenda", use_container_width=True, key="btn_guest_register", type="primary"):
                    st.session_state['guest_pending_farm'] = st.session_state.get('active_farm')
                    st.session_state['is_guest'] = False
                    st.session_state['active_farm'] = None
                    st.session_state['show_login'] = True
                    st.session_state['show_landing'] = False
                    st.switch_page("app.py")
            else:
                st.markdown("""
<div style="background:rgba(8,35,10,.55);border:1px solid rgba(100,220,100,.20);border-radius:12px;padding:16px;text-align:center;">
    <div style="font-size:13px;font-weight:700;color:#fff;margin-bottom:8px;">Acesso Restrito</div>
    <div style="font-size:11px;color:rgba(180,230,180,.70);margin-bottom:14px;line-height:1.4;">
        Faça login para habilitar o painel interativo e os módulos de simulação.
    </div>
</div>
""", unsafe_allow_html=True)
                if st.button("Fazer Login", use_container_width=True, key="btn_sidebar_login"):
                    st.session_state['show_login'] = True
                    st.rerun()

        st.markdown("<br>", unsafe_allow_html=True)
        st.caption(f"v1.0 · {datetime.now().strftime('%H:%M')}")


def render_page_header(title: str, subtitle: str) -> None:
    safe_title = html.escape(str(title))
    safe_subtitle = html.escape(str(subtitle))
    st.markdown(f"""
<div style="display:flex;align-items:baseline;justify-content:space-between;
            margin-bottom:24px;padding-bottom:14px;
            border-bottom:1px solid rgba(105,240,174,.18);">
    <div>
        <div style="font-size:22px;font-weight:800;color:#fff;letter-spacing:-.02em;">
            {safe_title}
        </div>
        <div style="font-size:12px;color:rgba(180,230,180,.55);margin-top:3px;
                    letter-spacing:.05em;">
            {safe_subtitle}
        </div>
    </div>
</div>
""", unsafe_allow_html=True)
