"""
Injeção de dependências para autenticação, multi-tenancy e clientes de dados.
"""
from dataclasses import dataclass
import hmac
import os
from typing import Optional

from fastapi import Header, HTTPException, status

from src.data.db import get_supabase

DEFAULT_TEST_USER_ID = "00000000-0000-0000-0000-000000000000"


@dataclass
class AuthContext:
    """Contexto de autenticação e identidade do usuário multi-tenant."""
    user_id: str
    access_token: Optional[str] = None
    is_authenticated: bool = False


def get_auth_context(
    authorization: Optional[str] = Header(default=None, description="Header Bearer JWT do Supabase"),
    x_user_id: Optional[str] = Header(default=None, description="Header opcional com o UUID do usuário"),
) -> AuthContext:
    """
    Resolve o contexto de autenticação a partir dos headers HTTP.
    Com `API_AUTH_STRICT=1`, exige Bearer JWT válido verificado pelo Supabase Auth
    e ignora `X-User-ID` para prevenir falsificação de identidade.
    """
    token: Optional[str] = None
    if authorization and authorization.lower().startswith("bearer "):
        token = authorization[7:].strip()

    strict_mode = os.getenv("API_AUTH_STRICT", "0").lower() in ("1", "true", "yes")
    if strict_mode:
        if not token:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Token de autenticação Bearer JWT obrigatório.",
            )
        try:
            res = get_supabase(token).auth.get_user(token)
            user_obj = getattr(res, "user", None)
            if not user_obj or not getattr(user_obj, "id", None):
                raise HTTPException(
                    status_code=status.HTTP_401_UNAUTHORIZED,
                    detail="Token JWT inválido ou expirado.",
                )
            return AuthContext(
                user_id=str(user_obj.id),
                access_token=token,
                is_authenticated=True,
            )
        except HTTPException:
            raise
        except Exception:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Falha ao validar token JWT no Supabase Auth.",
            )

    # Modo desenvolvimento / CI: mantém compatibilidade com mocks e headers locais
    resolved_user_id = x_user_id
    if not resolved_user_id:
        if token:
            resolved_user_id = f"user_{token[:8]}"
        else:
            resolved_user_id = DEFAULT_TEST_USER_ID

    is_auth = bool(token or x_user_id)
    return AuthContext(
        user_id=resolved_user_id,
        access_token=token,
        is_authenticated=is_auth,
    )


def require_iot_api_key(
    x_iot_api_key: Optional[str] = Header(default=None, alias="X-IoT-API-Key", description="Chave M2M do gateway IoT"),
) -> None:
    """Exige chave de API M2M para ingestão IoT quando `IOT_API_KEY` está configurada."""
    expected = os.getenv("IOT_API_KEY", "").strip()
    if expected and not hmac.compare_digest(x_iot_api_key or "", expected):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Chave de API IoT inválida ou ausente.",
        )
