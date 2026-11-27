"""Componentes de seleção de fazenda e onboarding georreferenciado."""
from __future__ import annotations

from datetime import datetime
from typing import Tuple

import folium
import requests
import streamlit as st
from folium.plugins import LocateControl
from streamlit_folium import st_folium

from src.core.crop_config import normalize_crop_id
from src.data.db import get_supabase, get_user_farms, insert_farm
from src.data.fetch_api import search_location
from src.ui.components.header import render_sidebar

CULTURAS = ["Cana-de-Açúcar", "Soja", "Milho", "Café", "Pastagem"]

_HIDE_SIDEBAR_CSS = """
    <style>
        [data-testid="stSidebar"] { display: none; }
        [data-testid="collapsedControl"] { display: none; }
    </style>
"""


def _clear_session_cookies() -> None:
    try:
        get_supabase().auth.sign_out()
    except Exception:
        pass
    try:
        from streamlit_cookies_controller import CookieController

        controller = CookieController()
        controller.remove("sb-access-token")
        controller.remove("sb-refresh-token")
    except Exception:
        pass


def _reverse_geocode_city(lat: float, lon: float) -> str:
    try:
        resp = requests.get(
            f"https://nominatim.openstreetmap.org/reverse?format=json&lat={lat}&lon={lon}",
            headers={"User-Agent": "OmniCropAI"},
            timeout=8,
        )
        return resp.json().get("address", {}).get("city", "Fazenda")
    except Exception:
        return "Local Desconhecido"


def _render_location_picker(key_prefix: str) -> Tuple[float | None, float | None]:
    """Renderiza busca por endereço/coordenadas + mapa Folium satélite/ruas."""
    st.markdown("**Como deseja encontrar sua lavoura?**")
    tab_busca, tab_coord = st.tabs(["Buscar por Endereço/CEP", "Inserir Coordenadas Manuais"])

    with tab_busca:
        busca = st.text_input(
            "Buscar Endereço, CEP ou Cidade:",
            placeholder="Ex: 14020-000 ou Avenida Paulista, SP",
            label_visibility="collapsed",
            key=f"{key_prefix}_busca",
        )
        if busca and busca != st.session_state.get("last_busca"):
            st.session_state["last_busca"] = busca
            pts = search_location(busca)
            if pts:
                st.session_state["map_center"] = [pts[0]["lat"], pts[0]["lon"]]
                st.session_state["map_zoom"] = 12
                st.rerun()
            else:
                st.warning("Localidade não encontrada.")

    with tab_coord:
        c1, c2, c3 = st.columns([2, 2, 1])
        man_lat = c1.number_input(
            "Latitude:",
            value=float(st.session_state["map_center"][0]),
            step=1e-6,
            key=f"{key_prefix}_man_lat",
        )
        man_lon = c2.number_input(
            "Longitude:",
            value=float(st.session_state["map_center"][1]),
            step=1e-6,
            key=f"{key_prefix}_man_lon",
        )
        if c3.button("Pular para Coordenada", use_container_width=True, key=f"{key_prefix}_pular_coord"):
            st.session_state["map_center"] = [man_lat, man_lon]
            st.session_state["clicked_lat"] = man_lat
            st.session_state["clicked_lon"] = man_lon
            st.session_state["map_zoom"] = 15
            st.rerun()

    m = folium.Map(
        location=st.session_state["map_center"],
        zoom_start=st.session_state["map_zoom"],
        tiles=None,
    )
    folium.TileLayer(
        tiles="https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/{z}/{y}/{x}",
        attr="Esri",
        name="Satélite (Esri)",
        overlay=False,
        control=False,
    ).add_to(m)
    folium.TileLayer(
        tiles="OpenStreetMap",
        name="Ruas e Cidades (OpenStreetMap)",
        overlay=False,
        control=False,
    ).add_to(m)
    folium.LayerControl().add_to(m)
    LocateControl(auto_start=False, position="bottomright").add_to(m)

    clicked_lat = st.session_state.get("clicked_lat")
    clicked_lon = st.session_state.get("clicked_lon")
    if clicked_lat and clicked_lon:
        folium.Marker(
            [clicked_lat, clicked_lon],
            tooltip="Nova Fazenda",
            icon=folium.Icon(color="green", icon="leaf"),
        ).add_to(m)

    st.markdown(
        "<p style='font-size:14px; color:#69F0AE;'><b>Dica:</b> Clique no ícone de 'Camadas' "
        "(canto superior direito do mapa) para alternar entre <b>Satélite</b> e mapa de <b>Ruas</b>, "
        "facilitando encontrar sua fazenda.</p>",
        unsafe_allow_html=True,
    )

    map_data = st_folium(m, height=500, use_container_width=True, key=f"{key_prefix}_map")
    if map_data and map_data.get("last_clicked"):
        new_lat = map_data["last_clicked"]["lat"]
        new_lon = map_data["last_clicked"]["lng"]
        if new_lat != clicked_lat or new_lon != clicked_lon:
            st.session_state["clicked_lat"] = new_lat
            st.session_state["clicked_lon"] = new_lon
            st.rerun()

    if clicked_lat and clicked_lon:
        st.success(f"Ponto de Monitoramento Capturado: Latitude {clicked_lat:.6f} | Longitude {clicked_lon:.6f}")

    return clicked_lat, clicked_lon


def render_farm_selector() -> None:
    render_sidebar({"date": datetime.now()}, None)

    st.markdown(
        """
    <style>
    .glass-label {
        background: rgba(8, 20, 12, 0.70) !important;
        border: 1px solid rgba(255, 255, 255, 0.1) !important;
        border-radius: 12px;
        padding: 12px 24px;
        backdrop-filter: blur(12px);
        -webkit-backdrop-filter: blur(12px);
        display: inline-block;
    }
    </style>
    """,
        unsafe_allow_html=True,
    )

    st.markdown(
        """
    <div style="text-align: center; margin-bottom: 20px;">
        <div class="glass-label">
            <h2 style='margin: 0; color: #fff;'>Suas Fazendas</h2>
        </div>
    </div>
    """,
        unsafe_allow_html=True,
    )

    farms = get_user_farms(st.session_state["user"].id)

    _, col2, _ = st.columns([1, 2, 1])
    with col2:
        if farms:
            st.markdown(
                """
            <div style="text-align: center; margin-bottom: 16px;">
                <div class="glass-label" style="padding: 8px 16px;">
                    <p style='margin: 0; color: #E2E8F0; font-size: 16px;'>Selecione um talhão para monitorar:</p>
                </div>
            </div>
            """,
                unsafe_allow_html=True,
            )
            for f in farms:
                btn_label = f"{f['farm_name']} ({f['city']})"
                if st.button(btn_label, key=f"select_farm_{f['id']}", use_container_width=True):
                    cfg = f.copy()
                    cfg["crop_id"] = normalize_crop_id(cfg.get("crop_id") or cfg.get("tipo_cultura", "sugarcane"))
                    st.session_state["active_farm"] = cfg
                    st.session_state["farm_name"] = cfg["farm_name"]
                    st.session_state["city"] = cfg["city"]
                    st.rerun()
            st.markdown("<hr>", unsafe_allow_html=True)

        st.markdown(
            """
        <div style="text-align: center; margin-bottom: 16px; margin-top: 16px;">
            <div class="glass-label" style="padding: 8px 16px;">
                <p style='margin: 0; color: #E2E8F0; font-size: 16px;'>Ou adicione uma nova área de manejo:</p>
            </div>
        </div>
        """,
            unsafe_allow_html=True,
        )
        if st.button("Cadastrar Novo Talhão", type="primary", use_container_width=True, key="btn_cadastrar_novo_talhao"):
            st.session_state["show_onboarding"] = True
            st.rerun()

        st.write("")
        if st.button("Sair (Logout)", use_container_width=True, key="btn_logout_farm_selector"):
            _clear_session_cookies()
            st.session_state["user"] = None
            st.session_state["access_token"] = None
            st.session_state["user_farms"] = None
            st.session_state["show_login"] = False
            st.session_state["active_farm"] = None
            st.rerun()


def render_guest_onboarding() -> None:
    st.markdown(_HIDE_SIDEBAR_CSS, unsafe_allow_html=True)
    st.write("")
    st.write("")

    _, col2, _ = st.columns([1, 3, 1])
    with col2:
        st.markdown("<h1 style='text-align: center;'>Explorar Talhão Demo</h1>", unsafe_allow_html=True)
        st.markdown(
            "<p style='text-align: center; color: rgba(180,230,180,.8); font-size: 16px; margin-bottom: 20px;'>"
            "Busque sua cidade e clique no mapa para marcar a localização exata da lavoura.</p>",
            unsafe_allow_html=True,
        )

        clicked_lat, clicked_lon = _render_location_picker("guest")

        col_f, col_a = st.columns([3, 1])
        fazenda = col_f.text_input("Nome do Talhão Demo:", placeholder="Ex: Meu Talhão Demo", key="guest_fazenda")
        col_a.number_input("Área (ha):", min_value=1, value=100, key="guest_area_ha")

        tipo_cultura = st.selectbox("Selecione a Cultura Principal", CULTURAS, key="guest_tipo_cultura")

        if st.button("Explorar Talhão →", type="primary", use_container_width=True, key="guest_save"):
            if not clicked_lat or not clicked_lon:
                st.error("Clique no mapa para marcar o ponto exato da fazenda!")
            else:
                city = _reverse_geocode_city(clicked_lat, clicked_lon)
                crop_id = normalize_crop_id(tipo_cultura)
                st.session_state["active_farm"] = {
                    "farm_name": fazenda or "Meu Talhão Demo",
                    "city": city,
                    "lat": clicked_lat,
                    "lon": clicked_lon,
                    "tipo_cultura": tipo_cultura,
                    "crop_id": crop_id,
                    "id": None,
                }
                st.session_state["is_guest"] = True
                st.session_state["show_guest_onboarding"] = False
                from src.utils.analytics import EVENT_DEMO, track_event

                track_event(EVENT_DEMO)
                st.rerun()

        if st.button("← Voltar ao Início", use_container_width=True, key="guest_back"):
            st.session_state["show_guest_onboarding"] = False
            st.session_state["show_landing"] = True
            st.session_state["is_guest"] = False
            st.rerun()


def render_onboarding() -> None:
    st.markdown(_HIDE_SIDEBAR_CSS, unsafe_allow_html=True)
    st.write("")
    st.write("")

    _, col2, _ = st.columns([1, 3, 1])
    with col2:
        st.markdown("<h1 style='text-align: center;'>Mapear Novo Talhão</h1>", unsafe_allow_html=True)
        st.markdown(
            "<p style='text-align: center; color: rgba(180,230,180,.8); font-size: 16px; margin-bottom: 20px;'>"
            "Busque sua cidade e clique no mapa para marcar a localização exata da lavoura.</p>",
            unsafe_allow_html=True,
        )

        clicked_lat, clicked_lon = _render_location_picker("auth")

        col_f, col_a = st.columns([3, 1])
        fazenda = col_f.text_input("Nome do Novo Talhão:", placeholder="Ex: Talhão Sul")
        area_ha = col_a.number_input("Área (ha):", min_value=1, value=100)

        tipo_cultura = st.selectbox("Selecione a Cultura Principal", CULTURAS)

        if st.button("Salvar Fazenda", type="primary", use_container_width=True):
            if not fazenda:
                st.error("Dê um nome para o talhão!")
            elif not clicked_lat or not clicked_lon:
                st.error("Clique no mapa para marcar o ponto exato da fazenda!")
            else:
                city = _reverse_geocode_city(clicked_lat, clicked_lon)
                user_id = st.session_state["user"].id
                crop_id = normalize_crop_id(tipo_cultura)

                res = insert_farm(
                    user_id,
                    fazenda,
                    city,
                    clicked_lat,
                    clicked_lon,
                    tipo_cultura=tipo_cultura,
                    area_ha=area_ha,
                    crop_id=crop_id,
                )

                if hasattr(res, "data") and res.data:
                    st.session_state["active_farm"] = res.data[0]
                else:
                    st.session_state["active_farm"] = {
                        "farm_name": fazenda,
                        "city": city,
                        "lat": clicked_lat,
                        "lon": clicked_lon,
                        "tipo_cultura": tipo_cultura,
                        "crop_id": crop_id,
                        "id": None,
                    }

                st.session_state["user_farms"] = get_user_farms(user_id)
                st.session_state["show_onboarding"] = False
                st.rerun()

        if st.button("Cancelar", use_container_width=True):
            st.session_state["show_onboarding"] = False
            st.rerun()
