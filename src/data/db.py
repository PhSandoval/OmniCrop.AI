import os
import streamlit as st
from supabase import create_client, Client

def _get_credential(key: str, default: str = "") -> str:
    """Busca credenciais por variável de ambiente ou st.secrets de forma segura para CI/CD."""
    env_val = os.environ.get(key)
    if env_val:
        return env_val
    try:
        return st.secrets.get(key, default)
    except Exception:
        return default

def get_supabase(access_token=None) -> Client:
    """
    Retorna cliente Supabase com isolamento de sessão por usuário.
    Injeta o token JWT no cabeçalho PostgREST para fazer valer o Row Level Security (RLS) no PostgreSQL.
    """
    url = _get_credential("SUPABASE_URL", "https://placeholder.supabase.co")
    key = _get_credential("SUPABASE_KEY", "placeholder-key")
    client = create_client(url, key)
    
    token = access_token
    if not token:
        try:
            token = st.session_state.get('access_token')
        except Exception:
            token = None

    if token:
        client.postgrest.auth(token)
        
    return client

def login_user(email, password):
    supabase = get_supabase()
    return supabase.auth.sign_in_with_password({"email": email, "password": password})

def register_user(email, password):
    supabase = get_supabase()
    return supabase.auth.sign_up({"email": email, "password": password})

def get_user_farms(user_id, access_token=None):
    supabase = get_supabase(access_token)
    res = supabase.table("fazendas").select("*").eq("user_id", user_id).order("farm_name").execute()
    farms = res.data if hasattr(res, "data") and res.data is not None else []
    
    # Normalização de crop_id em todas as fazendas carregadas
    from src.core.crop_config import normalize_crop_id
    for f in farms:
        if not f.get("crop_id"):
            f["crop_id"] = normalize_crop_id(f.get("tipo_cultura", "sugarcane"))

    try:
        from src.utils.geo import ensure_farm_boundary
        return [ensure_farm_boundary(f) for f in farms]
    except Exception:
        return farms

# Variedade/cultivar padrão por cultura — evita hardcoding de RB867515 para não-cana
_DEFAULT_VARIETY_BY_CROP: dict = {
    "sugarcane": "RB867515 (Cana)",
    "soybean": "TMG 7062 (Soja)",
    "corn": "DKB 390 (Milho)",
    "coffee": "Catuaí Vermelho 144 (Café)",
    "pasture": "Brachiaria brizantha cv. Marandu (Pecuária)",
}


def insert_farm(user_id, farm_name, city, lat, lon, tipo_cultura="Cana-de-Açúcar", area_ha=100, boundary_geojson=None, access_token=None, crop_id=None, variedade=None):
    supabase = get_supabase(access_token)
    from src.core.crop_config import normalize_crop_id
    resolved_crop_id = crop_id or normalize_crop_id(tipo_cultura)

    clean_name = str(farm_name).strip()[:120] if farm_name else "Talhão Sem Nome"
    clean_city = str(city).strip()[:100] if city else "Não informado"
    clean_area = max(0.1, min(1_000_000.0, float(area_ha))) if area_ha is not None else 100.0

    if boundary_geojson is None:
        try:
            from src.utils.geo import generate_parcel_polygon
            boundary_geojson = generate_parcel_polygon(lat, lon, clean_area)
        except Exception:
            boundary_geojson = None

    default_variety = _DEFAULT_VARIETY_BY_CROP.get(resolved_crop_id, "RB867515 (Cana)")
    chosen_variety = str(variedade).strip()[:100] if variedade else default_variety

    data = {
        "user_id": user_id,
        "farm_name": clean_name,
        "city": clean_city,
        "lat": float(lat),
        "lon": float(lon),
        "boundary_geojson": boundary_geojson,
        "variedade": chosen_variety,
        "area_ha": clean_area,
        "alert_amarelo": 0.6,
        "alert_vermelho": 0.4,
        "chuva_critica": 30,
        "gda_critico": 150,
        "tipo_cultura": tipo_cultura,
        "crop_id": resolved_crop_id
    }
    try:
        return supabase.table("fazendas").insert(data).execute()
    except Exception as e:
        if "crop_id" in str(e) and "crop_id" in data:
            data_no_crop = dict(data)
            data_no_crop.pop("crop_id", None)
            return supabase.table("fazendas").insert(data_no_crop).execute()
        raise

def update_farm_boundary(farm_id, user_id, boundary_geojson, access_token=None):
    supabase = get_supabase(access_token)
    return supabase.table("fazendas").update({"boundary_geojson": boundary_geojson}).eq("id", farm_id).eq("user_id", user_id).execute()

_OPTIONAL_FARM_COLS = ("crop_id", "webhook_url", "receber_alertas")


def update_farm(farm_id, user_id, update_data, access_token=None):
    supabase = get_supabase(access_token)
    payload = dict(update_data)
    if "farm_name" in payload and payload["farm_name"] is not None:
        payload["farm_name"] = str(payload["farm_name"]).strip()[:120]
    if "city" in payload and payload["city"] is not None:
        payload["city"] = str(payload["city"]).strip()[:100]
    if "area_ha" in payload and payload["area_ha"] is not None:
        payload["area_ha"] = max(0.1, min(1_000_000.0, float(payload["area_ha"])))
    if "tipo_cultura" in payload and "crop_id" not in payload:
        from src.core.crop_config import normalize_crop_id
        payload["crop_id"] = normalize_crop_id(payload["tipo_cultura"])
    try:
        return supabase.table("fazendas").update(payload).eq("id", farm_id).eq("user_id", user_id).execute()
    except Exception as e:
        err_msg = str(e)
        missing_cols = [col for col in _OPTIONAL_FARM_COLS if col in err_msg and col in payload]
        if missing_cols:
            payload_fallback = dict(payload)
            for col in missing_cols:
                payload_fallback.pop(col, None)
            return supabase.table("fazendas").update(payload_fallback).eq("id", farm_id).eq("user_id", user_id).execute()
        raise

def delete_farm(farm_id, user_id, access_token=None):
    supabase = get_supabase(access_token)
    return supabase.table("fazendas").delete().eq("id", farm_id).eq("user_id", user_id).execute()

# ── CAMADA OURO MULTI-TENANT (SUPABASE POSTGRESQL + RLS) ──────────────

def insert_farm_gold_kpis(farm_id: str, kpis_data: dict, access_token=None):
    """
    Insere resumo executivo da Camada Ouro associado à fazenda no Supabase.
    Protegido por RLS: O PostgreSQL valida que farm_id pertence ao auth.uid() do access_token.
    """
    supabase = get_supabase(access_token)
    payload = dict(kpis_data)
    payload["farm_id"] = str(farm_id)
    payload.pop("id", None)
    return supabase.table("kpis_gold").insert(payload).execute()

def get_farm_gold_kpis(farm_id: str, limit: int = 15, access_token=None) -> list[dict]:
    """
    Consulta o histórico executivo da Camada Ouro para o talhão.
    Protegido por RLS: A Fazenda A NUNCA receberá dados da Fazenda B.
    """
    supabase = get_supabase(access_token)
    res = (
        supabase.table("kpis_gold")
        .select("*")
        .eq("farm_id", str(farm_id))
        .order("processed_at", desc=True)
        .limit(limit)
        .execute()
    )
    return res.data if hasattr(res, "data") and res.data is not None else []

def get_latest_farm_gold_kpi(farm_id: str, access_token=None) -> dict | None:
    """
    Retorna o KPI executivo mais recente da Camada Ouro para o talhão selecionado.
    """
    records = get_farm_gold_kpis(farm_id, limit=1, access_token=access_token)
    return records[0] if records else None


# ── AUDITORIA LGPD E GOVERNANÇA (SUPABASE POSTGRESQL + RLS) ───────────

def log_audit_event(
    user_id: str,
    action: str,
    entity_type: str,
    entity_id: str | None = None,
    farm_id: str | None = None,
    details: dict | None = None,
    ip_address: str | None = None,
    trace_id: str | None = None,
    access_token: str | None = None,
) -> dict:
    """
    Registra um evento de auditoria imutável (LGPD e Governança) no Supabase PostgreSQL.
    """
    supabase = get_supabase(access_token)
    payload = {
        "user_id": user_id,
        "action": action,
        "entity_type": entity_type,
        "entity_id": str(entity_id) if entity_id else None,
        "farm_id": str(farm_id) if farm_id else None,
        "details": details or {},
        "ip_address": ip_address,
        "trace_id": trace_id,
    }
    return supabase.table("audit_logs").insert(payload).execute()


def get_audit_logs(user_id: str, limit: int = 50, access_token: str | None = None) -> list[dict]:
    """
    Consulta os logs de auditoria do usuário ativo.
    Protegido por RLS no PostgreSQL.
    """
    supabase = get_supabase(access_token)
    res = (
        supabase.table("audit_logs")
        .select("*")
        .eq("user_id", user_id)
        .order("created_at", desc=True)
        .limit(limit)
        .execute()
    )
    return res.data if hasattr(res, "data") and res.data is not None else []


_ALLOWED_INCIDENT_SEVERITIES = ("LOW", "MEDIUM", "HIGH", "CRITICAL")


def log_security_incident(
    user_id: str,
    incident_type: str,
    severity: str = "MEDIUM",
    details: dict | None = None,
    ip_address: str | None = None,
    trace_id: str | None = None,
    access_token: str | None = None,
) -> dict:
    """
    Registra formalmente um incidente de segurança conforme exigência da Diretiva NIS-2 (Artigo 21(2)(b)).
    Classifica o evento em severidades (LOW, MEDIUM, HIGH, CRITICAL) para triagem e notificação em até 24h/72h.
    """
    clean_sev = str(severity).strip().upper()
    if clean_sev not in _ALLOWED_INCIDENT_SEVERITIES:
        clean_sev = "MEDIUM"

    incident_payload = {
        "incident_type": str(incident_type),
        "severity": clean_sev,
        "details": details or {},
    }

    return log_audit_event(
        user_id=user_id,
        action=f"SECURITY_INCIDENT_{clean_sev}",
        entity_type="security_incident",
        entity_id=None,
        farm_id=None,
        details=incident_payload,
        ip_address=ip_address,
        trace_id=trace_id,
        access_token=access_token,
    )
