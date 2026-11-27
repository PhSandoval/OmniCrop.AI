import streamlit as st
import json
from pathlib import Path
from src.core.logger import logger

CONFIG_PATH = Path(__file__).resolve().parents[1] / "data" / "farm_config.json"

def get_user_farms_db():
    if 'user' in st.session_state:
        try:
            from src.data.db import get_user_farms
            return get_user_farms(st.session_state['user'].id)
        except Exception:
            pass
    return []

def load_config() -> dict | None:
    if 'active_farm' in st.session_state and st.session_state['active_farm']:
        from src.core.crop_config import normalize_crop_id
        st.session_state['active_farm']["crop_id"] = normalize_crop_id(
            st.session_state['active_farm'].get("crop_id") or st.session_state['active_farm'].get("tipo_cultura", "sugarcane")
        )
        return st.session_state['active_farm']
        
    if st.session_state.get('is_guest'):
        return None

    farms = get_user_farms_db()
    
    # --- AUTO-CLEANUP FIX ---
    # Remove as fazendas "Nova Fazenda" que foram criadas acidentalmente pelo bug anterior
    if not st.session_state.get('cleaned_up_nova_fazenda') and 'user' in st.session_state:
        deleted_any = False
        for f in farms:
            if f.get("farm_name") == "Nova Fazenda":
                try:
                    from src.data.db import delete_farm
                    delete_farm(f["id"], st.session_state['user'].id)
                    deleted_any = True
                except Exception:
                    pass
        st.session_state['cleaned_up_nova_fazenda'] = True
        if deleted_any:
            farms = get_user_farms_db() # re-fetch after cleaning
    # ------------------------

    if farms and len(farms) > 0:
        st.session_state['user_farms'] = farms
        # Removemos a auto-seleção (st.session_state['active_farm'] = farms[0]) 
        # para que o usuário seja levado à tela de seleção de fazendas corretamente.
        return None
        
    return None

def save_config(config: dict) -> None:
    if st.session_state.get('is_guest'):
        if 'active_farm' in st.session_state and st.session_state['active_farm']:
            st.session_state['active_farm'].update(config)
        else:
            st.session_state['active_farm'] = config
        return

    if 'user' in st.session_state:
        try:
            from src.data.db import insert_farm, update_farm
            from src.core.crop_config import normalize_crop_id
            user_id = st.session_state['user'].id
            
            # Se ja tem uma fazenda ativa, so atualiza as configs dela
            if 'active_farm' in st.session_state and st.session_state['active_farm'] and 'id' in st.session_state['active_farm']:
                farm_id = st.session_state['active_farm']['id']
                
                # Prepara dicionario so com as colunas que podem ser atualizadas
                update_data = {}
                if 'area_ha' in config: update_data['area_ha'] = config['area_ha']
                if 'variedade' in config: update_data['variedade'] = config['variedade']
                if 'ndvi_medio_lim' in config: update_data['alert_amarelo'] = config['ndvi_medio_lim']
                if 'ndvi_critico_lim' in config: update_data['alert_vermelho'] = config['ndvi_critico_lim']
                if 'deficit_lim' in config: update_data['chuva_critica'] = abs(config['deficit_lim'])
                if 'dias_calor_lim' in config: update_data['gda_critico'] = config['dias_calor_lim'] * 10 # aprox
                if 'tipo_cultura' in config:
                    update_data['tipo_cultura'] = config['tipo_cultura']
                    update_data['crop_id'] = normalize_crop_id(config['tipo_cultura'])
                if 'crop_id' in config:
                    update_data['crop_id'] = config['crop_id']
                
                res = update_farm(farm_id, user_id, update_data)
                
                # Merge local state
                farm = st.session_state['active_farm']
                farm.update(config)
                if 'crop_id' not in farm:
                    farm['crop_id'] = normalize_crop_id(farm.get('tipo_cultura', 'sugarcane'))
                st.session_state['active_farm'] = farm
                st.session_state['user_farms'] = get_user_farms_db()
                return
            else:
                # Onboarding já chama insert_farm diretamente em app.py.
                # Aqui só atualizamos o session_state para não duplicar no banco.
                st.session_state['active_farm'] = config
                st.session_state['user_farms'] = get_user_farms_db()
                return
        except Exception:
            logger.error("Erro ao salvar configurações da fazenda na nuvem.", exc_info=True)
            st.error("Erro ao salvar configurações na nuvem. Tente novamente.")

    if 'active_farm' in st.session_state and st.session_state['active_farm']:
        st.session_state['active_farm'].update(config)
    else:
        st.session_state['active_farm'] = config

def is_configured() -> bool:
    return load_config() is not None
