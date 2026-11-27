"""Dashboard — Página principal com dados REAIS da Open-Meteo."""
import streamlit as st
import sys
import folium
from streamlit_folium import st_folium
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[0]))

from src.ui.components.styles import inject_css
from src.utils.farm_config import load_config, is_configured, save_config
from src.data.fetch_api import fetch_farm_data, search_location
from src.models.predict import build_payload, get_prediction, badge_html, calcular_dss
from src.ui.components.charts import ndvi_gauge, ndvi_line, rain_bars, temp_lines
from src.ui.components.header import render_sidebar, render_page_header

import base64
import streamlit.components.v1 as components
_user_logged = 'user' in st.session_state and st.session_state['user'] is not None
_is_guest = st.session_state.get('is_guest', False)
_farm_selected = st.session_state.get('active_farm') is not None
_guest_with_farm = _is_guest and _farm_selected
_onboarding = st.session_state.get('show_onboarding', False) or st.session_state.get('show_guest_onboarding', False)
_is_landing = st.session_state.get('show_landing', not (_user_logged or _guest_with_farm))

_hide_sidebar = _is_landing or _onboarding or not _farm_selected

st.set_page_config(
    page_title="OmniCrop AI - Inteligência Agronômica", 
    page_icon="src/ui/assets/logo.png", 
    layout="wide",
    initial_sidebar_state="collapsed" if _hide_sidebar else "expanded"
)



# -- CAPTURA DE CALLBACK DO SUPABASE (EMAIL CONFIRMATION PKCE) --
if 'code' in st.query_params:
    try:
        from src.data.db import get_supabase
        auth_code = st.query_params['code']
        # Troca o auth_code por uma sessao real
        res = get_supabase().auth.exchange_code_for_session({"auth_code": auth_code})
        st.session_state['user'] = res.user
        st.session_state['access_token'] = res.session.access_token
        
        # Salva nos cookies para não perder
        from streamlit_cookies_controller import CookieController
        controller = CookieController()
        controller.set('sb-access-token', res.session.access_token, max_age=86400*30)
        controller.set('sb-refresh-token', res.session.refresh_token, max_age=86400*30)

        # Migra fazenda demo se houver
        if st.session_state.get('guest_pending_farm'):
            try:
                from src.data.db import insert_farm
                from src.core.crop_config import normalize_crop_id
                gpf = st.session_state['guest_pending_farm']
                crop_name = gpf.get('tipo_cultura', 'Cana-de-Açúcar')
                cid = gpf.get('crop_id') or normalize_crop_id(crop_name)
                insert_farm(
                    res.user.id,
                    gpf.get('farm_name', 'Meu Talhão'),
                    gpf.get('city', ''),
                    gpf.get('lat', 0),
                    gpf.get('lon', 0),
                    tipo_cultura=crop_name,
                    crop_id=cid,
                )
            except Exception:
                pass
            st.session_state.pop('guest_pending_farm', None)
            st.session_state.pop('is_guest', None)
        
        st.query_params.clear() # Limpa a URL
        st.rerun()
    except Exception as e:
        pass
# ---------------------------------------------------------------


# 1. Controle de Estado
if 'user' not in st.session_state:
    st.session_state['user'] = None
    st.session_state['show_login'] = False
    try:
        from streamlit_cookies_controller import CookieController
        controller = CookieController()
        access_token = controller.get('sb-access-token')
        refresh_token = controller.get('sb-refresh-token')
        
        if access_token and refresh_token:
            from src.data.db import get_supabase
            sb = get_supabase()
            res = None
            try:
                res = sb.auth.set_session(access_token, refresh_token)
            except Exception:
                try:
                    res = sb.auth.refresh_session(refresh_token)
                except Exception:
                    res = None

            if res and getattr(res, 'user', None):
                st.session_state['user'] = res.user
                st.session_state['access_token'] = res.session.access_token
                try:
                    controller.set('sb-access-token', res.session.access_token, max_age=86400 * 30)
                    if hasattr(res.session, 'refresh_token') and res.session.refresh_token:
                        controller.set('sb-refresh-token', res.session.refresh_token, max_age=86400 * 30)
                except Exception:
                    pass
    except Exception:
        pass

if 'active_farm' not in st.session_state:
    st.session_state['active_farm'] = None

if 'show_onboarding' not in st.session_state:
    st.session_state['show_onboarding'] = False

if 'is_guest' not in st.session_state:
    st.session_state['is_guest'] = False

if 'show_guest_onboarding' not in st.session_state:
    st.session_state['show_guest_onboarding'] = False

if 'map_center' not in st.session_state:
    st.session_state['map_center'] = [-21.17, -47.81]

if 'map_zoom' not in st.session_state:
    st.session_state['map_zoom'] = 7

if 'last_busca' not in st.session_state:
    st.session_state['last_busca'] = ""

# Injeta CSS com o fundo correto: drone (login/onboarding) ou plantação (dashboard)
_user_logged = bool(st.session_state.get('user'))
_is_guest = bool(st.session_state.get('is_guest'))
_farm_selected = bool(st.session_state.get('active_farm'))
_guest_with_farm = _is_guest and _farm_selected
_onboarding = st.session_state.get('show_onboarding', False) or st.session_state.get('show_guest_onboarding', False)
_is_landing = st.session_state.get('show_landing', not (_user_logged or _guest_with_farm))
_hide_sidebar = _is_landing or _onboarding or not _farm_selected
inject_css(is_login=_hide_sidebar)

from src.ui.components.auth import render_auth_page



from src.ui.components.onboarding import render_farm_selector, render_guest_onboarding, render_onboarding

# 3. Função do App Principal
def render_main_app():
    cfg = load_config()
    from src.core.crop_config import normalize_crop_id
    crop_id = cfg.get("crop_id") or normalize_crop_id(cfg.get("tipo_cultura", "sugarcane"))

    with st.spinner("Buscando dados reais da sua fazenda via satelite..."):
        try:
            df, today = fetch_farm_data(cfg["lat"], cfg["lon"], crop_id=crop_id)
        except Exception as e:
            st.warning("⚠️ Ops! A API meteorológica não está respondendo. Verifique sua conexão com a internet ou tente novamente mais tarde.")
            st.stop()

    payload   = build_payload(today)
    resultado = get_prediction(payload, crop_id=crop_id)

    render_sidebar(today, resultado)
    render_page_header(
        cfg.get("farm_name", "Dashboard"),
        f"MONITORAMENTO OPERACIONAL · {cfg['lat']:.4f}, {cfg['lon']:.4f} · DADOS REAIS OPEN-METEO"
    )

    pdf_key = f"pdf_bytes_{cfg.get('id', 'default')}"
    flag_key = f"flag_generate_{cfg.get('id', 'default')}"

    if pdf_key not in st.session_state:
        st.button(
            "Solicitar Relatório à IA (Gerar PDF)", 
            type="primary", 
            key=f"btn_gerar_pdf_{cfg.get('id', 'default')}",
            on_click=lambda: st.session_state.update({flag_key: True})
        )
        
        if st.session_state.get(flag_key):
            with st.spinner("Analisando dados com IA e compilando PDF..."):
                from src.ui.components.pdf_generator import generate_pdf_report

                # Resgata KPIs da Camada Ouro e XAI se disponíveis
                gold_kpis = None
                farm_id = cfg.get("id")
                if farm_id:
                    try:
                        from src.data.db import get_latest_farm_gold_kpi
                        gold_kpis = get_latest_farm_gold_kpi(farm_id)
                    except Exception:
                        gold_kpis = None

                sim_salva = st.session_state.get("ultima_simulacao")
                xai_res = sim_salva.get("xai") if sim_salva else None

                pdf_bytes = generate_pdf_report(
                    cfg.get("farm_name", "Minha Fazenda"),
                    cfg.get("city", "Desconhecida"),
                    today,
                    resultado,
                    df=df,
                    gold_kpis=gold_kpis,
                    xai_res=xai_res,
                )
                if pdf_bytes:
                    st.session_state[pdf_key] = pdf_bytes
                    st.session_state[flag_key] = False
                    try:
                        from src.data.db import log_audit_event
                        if st.session_state.get('user'):
                            log_audit_event(
                                user_id=st.session_state['user'].id,
                                action="EXPORT_PDF_REPORT",
                                entity_type="report",
                                entity_id=str(farm_id) if farm_id else None,
                                farm_id=str(farm_id) if farm_id else None,
                                details={"farm_name": cfg.get("farm_name"), "city": cfg.get("city")},
                                access_token=st.session_state.get('access_token'),
                            )
                    except Exception:
                        pass
                    st.rerun()
                else:
                    # Se falhou (ex: rate limit), apenas reseta a flag e não faz rerun
                    # para que o st.error() continue visível e o resto da página carregue.
                    st.session_state[flag_key] = False
    else:
        st.download_button(
            label="Baixar Relatório em PDF",
            data=st.session_state[pdf_key],
            file_name=f"Relatorio_{cfg.get('farm_name', 'Fazenda')}.pdf".replace(" ", "_"),
            mime="application/pdf",
            type="primary"
        )
        def reset_pdf():
            st.session_state.pop(pdf_key, None)
            st.session_state.pop(flag_key, None)
            
        st.button("Refazer Relatório", key=f"btn_reset_pdf_{cfg.get('id', 'default')}", on_click=reset_pdf)
    
    st.markdown("<br>", unsafe_allow_html=True)

    with st.expander("Dicionário Agronômico: O que significam essas siglas?"):
        st.markdown('''
        O **OmniCrop AI** atua como um **Satélite Virtual** (um *DSS* - Sistema de Suporte à Decisão). 
        Ele utiliza Inteligência Artificial para ler o clima e prever a saúde da sua lavoura, ajudando você a tomar decisões mesmo de longe.
        
        **Dicionário de Termos do Agro:**
        - **NDVI (Índice de Vigor Vegetativo):** Uma "nota de saúde" de 0 a 1 que o satélite dá para a planta. 
          * Valores altos (próximos a 1) significam cana verde, alta e crescendo saudável. 
          * Valores baixos (abaixo de 0.4) indicam que a planta está seca, estressada ou já madura e pronta para ser cortada.
        - **GDA (Graus-Dia Acumulados):** É o "relógio biológico" da planta. Mede a quantidade de calor que a cana recebeu do sol. Dias frios não geram calor útil, o que "trava" o crescimento da lavoura.
        - **Precipitação / Lâmina (mm):** É a quantidade de água da chuva ou irrigação. 1 milímetro equivale a jogar 1 litro de água espalhado em 1 metro quadrado de terra.
        - **Déficit Hídrico:** A "conta bancária" de água da fazenda. Fica no vermelho quando a planta transpira mais água do que chove.
        - **ROI (Retorno sobre Investimento):** O cálculo de quanto dinheiro uma ação (como ligar o pivô de irrigação) vai custar versus o quanto vai salvar de safra.
        ''')





    # ── KPIs ──────────────────────────────────────────────────────
    st.markdown('<div class="sec-header">Condições do Talhão Hoje</div>', unsafe_allow_html=True)
    k1, k2, k3, k4, k5 = st.columns(5)
    k1.metric("Temperatura Média",   f"{today['t_mean']:.1f} °C",
              f"Max {today['t_max']:.0f} / Min {today['t_min']:.0f} °C", 
              help="Média de calor do dia.\n\nPARÂMETROS:\n• Ideal: 25°C a 30°C\n• Abaixo de 20°C: Crescimento trava\n• Acima de 35°C: Estresse térmico")
    
    k2.metric("Precipitação",        f"{today['precipitacao_total']:.1f} mm", 
              help="Chuva de hoje (1mm = 1 Litro/m²).\n\nPARÂMETROS:\n• > 10mm: Chuva boa\n• > 50mm: Chuva forte (risco de atolamento para máquinas)")
    
    k3.metric("Chuva Acum. 30d", f"{today.get('chuva_acumulada_30d',0):.1f} mm", 
              help="Reserva de chuva do último mês.\n\nPARÂMETROS:\n• Ideal (Crescimento): > 120mm/mês\n• Crítico: < 50mm/mês (Déficit Hídrico)")
    
    k4.metric("Umidade do Solo",     f"{today['umidade_solo_mean']:.2f}", 
              help="Água disponível na raiz (escala 0 a 1).\n\nPARÂMETROS:\n• 0.0 a 0.2: Seca extrema\n• 0.3 a 0.6: Ideal para crescimento\n• > 0.8: Solo encharcado/alagado")
    
    k5.metric("Radiação Solar",      f"{today['radiacao_solar_mean']:.0f} W/m²", 
              help="Energia solar para fotossíntese.\n\nPARÂMETROS:\n• > 200 W/m²: Excelente\n• < 100 W/m²: Dias muito nublados (atrasam a maturação)")

    st.markdown("<br>", unsafe_allow_html=True)

    # ── Gauge + DSS ───────────────────────────────────────────────
    st.markdown('<div class="sec-header">Satellite Virtual · Diagnóstico IA</div>', unsafe_allow_html=True)

    col_g, col_d = st.columns([1, 2], gap="large")
    with col_g:
        if resultado:
            st.plotly_chart(ndvi_gauge(resultado["ndvi_previsto"]),
                            use_container_width=True, config={"displayModeBar": False})
            st.markdown(badge_html(resultado["status_vigor"]), unsafe_allow_html=True)
            st.caption(f"Variedade: {cfg.get('variedade','—')} · Area: {cfg.get('area_ha','—')} ha")
        else:
            st.warning("⚠️ Não foi possível gerar a previsão agronômica para este talhão. Verifique a configuração da cultura ou tente novamente.")

    with col_d:
        if resultado:
            mes_atual = today["date"].month if hasattr(today.get("date", ""), "month") else 8
            dss = calcular_dss(mes_atual, resultado["ndvi_previsto"], resultado["ndvi_previsto"])
            
            for alerta in resultado["fatores_de_risco_identificados"]:
                st.warning(f"⚠️ {alerta}")
                
            st.info(f"**Plano de Acao ({dss['status_title']}):**  \n{dss['mensagem_recomendacao']}")
            
            st.markdown("**Ações Sugeridas (Checklist):**")
            status_titulo = dss['status_title']
            chuva_30 = f"{today.get('chuva_acumulada_30d', 0):.1f}"
            umidade = f"{today.get('umidade_solo_mean', 0):.2f}"
            
            # Inicializa chaves de sessao se nao existirem (prefixo por talhao para isolar checkboxes)
            c_talhao = cfg.get('farm_name', 'default')
            k1, k2, k3 = f'chk_1_{c_talhao}', f'chk_2_{c_talhao}', f'chk_3_{c_talhao}'
            if k1 not in st.session_state: st.session_state[k1] = False
            if k2 not in st.session_state: st.session_state[k2] = False
            if k3 not in st.session_state: st.session_state[k3] = False
            
            # Calcula progresso
            tasks_done = sum([st.session_state[k1], st.session_state[k2], st.session_state[k3]])
            porcentagem = int((tasks_done / 3) * 100)
            
            # Renderiza barra de progresso
            st.progress(porcentagem, text=f'Progresso das Ações Diárias ({porcentagem}%)')
            if porcentagem == 100:
                st.success('Todas as ações de mitigação foram validadas para este talhão hoje!')
                
            st.markdown("<br>", unsafe_allow_html=True)
            
            # Renderiza 3 tarefas dependendo do contexto
            if "Pronto p/ Corte" in status_titulo or "Critico" in status_titulo:
                t1 = st.checkbox('Liberar frente de corte mecanizado', key=k1)
                st.caption(f'Trafegabilidade excelente devido ao baixo acúmulo de apenas {chuva_30}mm de chuva recente.')
                
                t2 = st.checkbox('Agendar voo de drone pré-colheita', key=k2)
                st.caption('Necessário para mapear as linhas de plantio e configurar piloto automático (evita pisoteio da soqueira).')
                
                t3 = st.checkbox('Alertar brigada de incêndio', key=k3)
                st.caption(f'Risco crítico de fogo devido à palhada seca e umidade do solo perigosamente baixa ({umidade}).')
            else:
                t1 = st.checkbox('Acionar programa de irrigação', key=k1)
                st.caption('Verifique o módulo Simulador para calcular a lâmina exata em milímetros que maximiza o vigor sem desperdício.')
                
                t2 = st.checkbox('Programar adubação de cobertura', key=k2)
                st.caption('Recomenda-se aplicar fertilizante nitrogenado antes da próxima chuva para garantir incorporação no solo e evitar volatilização.')
                
                t3 = st.checkbox('Inspecionar pragas (Broca-da-Cana)', key=k3)
                st.caption('Fase de alto vigor vegetativo é o prato principal para pragas. Desloque um técnico para amostragem destrutiva.')

            st.caption("Inteligência Agronômica baseada na Matriz de Fases de Safra")

    st.markdown("<br>", unsafe_allow_html=True)

    # ── Histórico 90 dias (dados reais) ───────────────────────────
    st.markdown('<div class="sec-header">Histórico Real · Últimos 90 Dias (Open-Meteo)</div>',
                unsafe_allow_html=True)

    hist = df.iloc[-90:]
    h1, h2, h3 = st.columns(3)
    with h1:
        st.markdown("**Temperatura (°C)**")
        st.plotly_chart(temp_lines(hist), use_container_width=True, config={"displayModeBar": False})
    with h2:
        st.markdown("**Precipitação Diária (mm)**")
        st.plotly_chart(rain_bars(hist), use_container_width=True, config={"displayModeBar": False})
    with h3:
        st.markdown("**GDA Acumulado 30d**")
        import plotly.express as px
        fig_bh = px.line(hist, x="date", y="GDA_mensal",
                         color_discrete_sequence=["#64B5F6"])
        fig_bh.add_hline(y=0, line=dict(color="rgba(255,255,255,.3)", dash="dash", width=1))
        fig_bh.update_layout(height=200, margin=dict(t=10,b=10,l=10,r=10),
                             paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)",
                             font_color="rgba(180,230,180,.80)",
                             xaxis=dict(showgrid=False, tickfont=dict(size=9)),
                             yaxis=dict(showgrid=True, gridcolor="rgba(100,200,100,.10)",
                                        tickfont=dict(size=9)),
                             showlegend=False)
        st.plotly_chart(fig_bh, use_container_width=True, config={"displayModeBar": False})


# ── Página Isolada: Cultura em Treinamento ──────────────────────────────────
def render_cultura_em_treinamento(tipo_cultura: str) -> None:
    """Página dedicada para culturas ainda não suportadas.
    Esconde as ferramentas de cana desabilitando os links na sidebar."""
    
    # We will pass a dummy today dict just so the sidebar renders
    from datetime import datetime
    today = {"date": datetime.now()}
    from src.ui.components.header import render_sidebar
    render_sidebar(today, None)

    from src.core.crop_config import normalize_crop_id
    cid = normalize_crop_id(tipo_cultura)
    icones = {"soybean": "🫘", "coffee": "☕", "corn": "🌽", "pasture": "🐄", "sugarcane": "🌾"}
    icone = icones.get(cid, "🌱")

    # Conteúdo centralizado
    _, col, _ = st.columns([1, 2, 1])
    with col:
        st.markdown("<br><br>", unsafe_allow_html=True)
        st.markdown(f"""
<div style="
    background: rgba(10, 30, 15, 0.65);
    border: 1px solid rgba(100, 220, 100, 0.15);
    backdrop-filter: blur(10px);
    border-radius: 16px;
    padding: 40px;
    text-align: center;
">
    <div style="font-size: 64px; margin-bottom: 20px;">{icone}</div>
    <h2 style="color: #fff; font-weight: 700; margin-bottom: 16px;">
        Módulo {tipo_cultura} em Treinamento
    </h2>
    <p style="color: rgba(255,255,255,0.7); font-size: 15px; line-height: 1.6; margin-bottom: 30px;">
        A Inteligência Artificial preditiva e os modelos agronômicos para esta 
        cultura estarão disponíveis na <b>versão 2.0</b> do OmniCrop AI.
        <br><br>
        Estamos coletando dados e treinando modelos específicos para 
        maximizar a precisão das recomendações.
    </p>
    <div style="
        border: 1px solid rgba(105, 240, 174, 0.25);
        border-radius: 10px; padding: 14px 28px;
        font-size: 13px; color: rgba(180,230,180,0.85); margin-bottom: 36px;
    ">
        <strong>OmniCrop AI v2.0</strong> — Multi-Cultura · Disponível em breve
    </div>
</div>
""", unsafe_allow_html=True)

        st.markdown("<br>", unsafe_allow_html=True)

        # Seletor de fazendas para trocar sem acessar a sidebar
        farms = get_user_farms(st.session_state['user'].id)
        if farms and len(farms) > 1:
            farm_names = [f.get("farm_name", f"Fazenda {i}") for i, f in enumerate(farms)]
            active_name = st.session_state.get('active_farm', {}).get('farm_name', farm_names[0])
            active_idx = next((i for i, n in enumerate(farm_names) if n == active_name), 0)

            chosen = st.selectbox("Trocar de Fazenda", farm_names, index=active_idx,
                                  key="switch_farm_treinamento")
            if chosen != active_name:
                selected_farm = next(f for f in farms if f.get("farm_name") == chosen)
                from src.core.crop_config import normalize_crop_id
                selected_farm["crop_id"] = normalize_crop_id(selected_farm.get("crop_id") or selected_farm.get("tipo_cultura", "sugarcane"))
                st.session_state['active_farm'] = selected_farm
                st.rerun()

        st.markdown("<br>", unsafe_allow_html=True)
        if st.button("Sair (Logout)", use_container_width=True, key="logout_treinamento"):
            st.session_state['user'] = None
            st.session_state['show_login'] = False
            st.session_state['active_farm'] = None
            try:
                from streamlit_cookies_controller import CookieController
                controller = CookieController()
                controller.remove('sb-access-token')
                controller.remove('sb-refresh-token')
            except Exception:
                pass
            st.rerun()


# ── Culturas que ainda não têm módulo completo ──────────────────────────────
CULTURAS_EM_TREINAMENTO: list[str] = []  # Todas as 5 culturas estão operacionais (v2.0)

# 4. Gatilho Final
from src.utils.analytics import track_session_visit
track_session_visit()
_is_guest = st.session_state.get('is_guest', False)
_has_active_farm = bool(st.session_state.get('active_farm'))
_guest_with_farm = _is_guest and _has_active_farm

if st.session_state.get('show_guest_onboarding'):
    render_guest_onboarding()
elif st.session_state.get('show_landing', not st.session_state.get('user') and not _guest_with_farm):
    if not st.session_state.get('user') and st.session_state.get('show_login', False):
        render_auth_page()
    else:
        from src.ui.components.landing import render_landing_page
        render_landing_page()
elif _guest_with_farm:
    # Guest user with farm set → go straight to main dashboard
    _tipo = (st.session_state.get('active_farm') or {}).get('tipo_cultura') or ""
    if _tipo in CULTURAS_EM_TREINAMENTO:
        render_cultura_em_treinamento(_tipo)
    else:
        render_main_app()
elif not st.session_state.get('user'):
    render_auth_page()
elif st.session_state.get('show_onboarding'):
    render_onboarding()
elif not st.session_state.get('active_farm'):
    render_farm_selector()
else:
    _tipo = (st.session_state.get('active_farm') or {}).get('tipo_cultura') or ""
    if _tipo in CULTURAS_EM_TREINAMENTO:
        render_cultura_em_treinamento(_tipo)
    else:
        render_main_app()
