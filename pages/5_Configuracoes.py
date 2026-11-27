import streamlit as st
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from src.ui.components.styles import inject_css
from src.ui.components.header import render_sidebar, render_page_header
from src.utils.farm_config import save_config, load_config
from src.data.db import update_farm, log_audit_event
from src.data.fetch_api import fetch_farm_data
from src.models.predict import build_payload, get_prediction

st.set_page_config(page_title="Configurações · OmniCrop AI", page_icon="src/ui/assets/logo.png", layout="wide", initial_sidebar_state="expanded")
inject_css()

_is_guest_with_farm = st.session_state.get('is_guest') and st.session_state.get('active_farm')
if not st.session_state.get('user') and not _is_guest_with_farm:
    st.session_state["show_landing"] = True
    st.switch_page("app.py")
    st.stop()

# Sidebar config (to show current active farm)
cfg = load_config() or {}
_today_cfg = {}
_resultado_cfg = None
if cfg:
    try:
        _crop_id = cfg.get("crop_id") or "sugarcane"
        _, _today_cfg = fetch_farm_data(cfg["lat"], cfg["lon"], crop_id=_crop_id)
        _payload = build_payload(_today_cfg)
        _resultado_cfg = get_prediction(_payload, crop_id=_crop_id)
    except Exception:
        pass

render_sidebar(_today_cfg, _resultado_cfg)
render_page_header("Configurações", "PREFERÊNCIAS DO SISTEMA E MINHA CONTA")

col_pref, col_conta = st.columns([1.5, 1], gap="large")

with col_pref:
    st.markdown('<div class="sec-header">Preferências de Alertas (Sistema)</div>', unsafe_allow_html=True)
    st.write("Ajuste a sensibilidade dos alertas gerados pela Inteligência Artificial para a sua conta.")
    
    ndvi_medio_lim = st.slider("NDVI Atenção (abaixo = alerta amarelo)", 0.0, 0.8, cfg.get("alert_amarelo", 0.60), step=0.01)
    ndvi_critico_lim = st.slider("NDVI Crítico (abaixo = alerta vermelho)", 0.0, 0.6, cfg.get("alert_vermelho", 0.40), step=0.01)
    deficit_lim = st.slider("Chuva Acumulada Crítica (mm)", -200, 0, cfg.get("chuva_critica", -30))
    dias_calor_lim = st.slider("GDA Crítico (Mensal)", 0, 30, cfg.get("gda_critico", 150))
    
    st.markdown("<br>", unsafe_allow_html=True)
    receber_alertas = st.toggle("Ativar Relatório Diário por E-mail (CRON)", value=cfg.get("receber_alertas", False), help="Receba um e-mail às 06:00 caso o DSS detecte risco.")
    webhook_url = st.text_input("Webhook Operacional (Discord, Slack ou Zapier)", 
                                value=cfg.get("webhook_url", ""),
                                placeholder="https://discord.com/api/webhooks/...",
                                help="Cole uma URL de Webhook para receber alertas instantâneos no seu canal operacional.")
    
    col_btn_save, col_btn_test = st.columns([1, 1])
    with col_btn_save:
        if st.button("Salvar Preferências", type="primary", use_container_width=True):
            from src.utils.daily_alerts import is_safe_webhook_url

            clean_webhook = (webhook_url or "").strip()
            if clean_webhook and not is_safe_webhook_url(clean_webhook):
                st.error("URL de Webhook inválida ou insegura. Utilize um endereço HTTPS público.")
            elif cfg:
                update_data_db = {
                    "alert_amarelo": ndvi_medio_lim,
                    "alert_vermelho": ndvi_critico_lim,
                    "chuva_critica": deficit_lim,
                    "gda_critico": dias_calor_lim,
                    "receber_alertas": receber_alertas,
                    "webhook_url": clean_webhook,
                }
                cfg.update(update_data_db)
                st.session_state['active_farm'] = cfg
                if st.session_state.get('is_guest'):
                    st.success("Configurações atualizadas para esta sessão demo!")
                else:
                    try:
                        update_farm(cfg["id"], st.session_state['user'].id, update_data_db)
                        try:
                            log_audit_event(
                                user_id=st.session_state['user'].id,
                                action="UPDATE_ALERT_THRESHOLDS",
                                entity_type="farm_config",
                                entity_id=str(cfg["id"]),
                                farm_id=str(cfg["id"]),
                                details={k: v for k, v in update_data_db.items() if k != "webhook_url"},
                                access_token=st.session_state.get('access_token'),
                            )
                        except Exception:
                            pass
                        st.success("Configurações de sistema salvas com sucesso!")
                    except Exception:
                        st.error("Erro ao salvar no banco de dados. Tente novamente.")

    with col_btn_test:
        if st.button("Testar Alerta Agora", use_container_width=True):
            from src.utils.daily_alerts import dispatch_alert
            user_mail = st.session_state['user'].email if st.session_state.get('user') else "demo@omnicrop.ai"
            dest = webhook_url if webhook_url else user_mail
            res = dispatch_alert(dest, cfg.get("farm_name", "Fazenda Modelo"), ["Alerta de Teste: Simulação de Veranico (7 dias sem chuva)"], ndvi=0.48)
            if res.get("success"):
                st.success(f"{res.get('message')}")
            else:
                st.warning(f"{res.get('message')}")

with col_conta:
    st.markdown('<div class="sec-header">Seu Perfil</div>', unsafe_allow_html=True)
    if st.session_state.get('is_guest'):
        st.write("**Modo:** Convidado (Demo)")
        st.caption("Você está testando a plataforma sem login. Os dados desta fazenda são temporários.")
        st.markdown("<br>", unsafe_allow_html=True)
        if st.button("Criar Conta / Salvar Fazenda", type="primary", use_container_width=True):
            st.session_state['guest_pending_farm'] = st.session_state.get('active_farm')
            st.session_state['is_guest'] = False
            st.session_state['active_farm'] = None
            st.session_state['show_login'] = True
            st.session_state['show_landing'] = False
            st.switch_page("app.py")
        if st.button("Sair do Modo Demo", use_container_width=True):
            st.session_state['active_farm'] = None
            st.session_state['is_guest'] = False
            st.session_state['show_landing'] = True
            st.switch_page("app.py")
    else:
        st.write(f"**E-mail Autenticado:**")
        st.code(st.session_state['user'].email)
        st.write(f"**Sessão:** Ativa e Segura (Supabase Auth)")
        
        st.markdown("<br>", unsafe_allow_html=True)
        if st.button("Sair do Sistema (Logout)", type="primary"):
            try:
                from src.data.db import get_supabase
                get_supabase().auth.sign_out()
            except Exception:
                pass
            try:
                from streamlit_cookies_controller import CookieController
                controller = CookieController()
                controller.remove('sb-access-token')
                controller.remove('sb-refresh-token')
            except Exception:
                pass
            st.session_state['user'] = None
            st.session_state['show_login'] = False
            st.session_state['active_farm'] = None
            st.session_state['user_farms'] = None
            st.session_state['access_token'] = None
            st.session_state['show_landing'] = True
            st.switch_page("app.py")
