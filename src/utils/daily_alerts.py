import os
import sys
import smtplib
from email.message import EmailMessage
from pathlib import Path

# Add project root to path
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from src.data.db import get_supabase
from src.data.fetch_api import fetch_farm_data
from src.models.predict import build_payload, get_prediction

def send_alert_email(email_to: str, farm_name: str, alertas: list[str]) -> bool:
    msg = EmailMessage()
    msg['Subject'] = f"🚨 Alerta Operacional: {farm_name} (OmniCrop AI)"
    msg['From'] = os.getenv("SMTP_FROM", "alertas@omnicrop.ai")
    msg['To'] = email_to
    
    alertas_str = "\n".join([f"- {a}" for a in alertas])
    content = f"""Bom dia!
    
O Satélite Virtual detectou os seguintes riscos iminentes na fazenda {farm_name} hoje:

{alertas_str}

Por favor, acesse o Dashboard para redirecionar a operação ou iniciar o Simulador de Salvamento.

Atenciosamente,
IA do OmniCrop AI
"""
    msg.set_content(content)
    
    host = os.getenv("SMTP_HOST", "smtp.gmail.com")
    port = int(os.getenv("SMTP_PORT", 587))
    try:
        with smtplib.SMTP(host, port, timeout=10) as server:
            smtp_user = os.getenv("SMTP_USER")
            smtp_pass = os.getenv("SMTP_PASS")
            if smtp_user and smtp_pass:
                server.starttls()
                server.login(smtp_user, smtp_pass)
            server.send_message(msg)
        return True
    except Exception as e:
        print(f"Falha ao enviar e-mail via SMTP ({e}).")
        return False

def is_safe_webhook_url(url: str) -> bool:
    """Valida se a URL de webhook é segura (HTTPS/HTTP sem IPs privados/locais), prevenindo SSRF e DNS rebinding."""
    if not url or not isinstance(url, str):
        return False
    from urllib.parse import urlparse
    import ipaddress
    import socket
    try:
        parsed = urlparse(url.strip())
        if parsed.scheme not in ("http", "https"):
            return False
        hostname = parsed.hostname
        if not hostname:
            return False
        if hostname.lower() in ("localhost", "127.0.0.1", "0.0.0.0", "::1"):
            return False
        try:
            ip = ipaddress.ip_address(hostname)
            if ip.is_private or ip.is_loopback or ip.is_link_local or ip.is_reserved:
                return False
        except ValueError:
            # hostname é domínio DNS: resolve IPs e bloqueia se algum apontar para rede privada/interna
            try:
                addr_infos = socket.getaddrinfo(hostname, None)
            except socket.gaierror:
                return False
            if not addr_infos:
                return False
            for info in addr_infos:
                resolved_ip = ipaddress.ip_address(info[4][0].split("%")[0])
                if (
                    resolved_ip.is_private
                    or resolved_ip.is_loopback
                    or resolved_ip.is_link_local
                    or resolved_ip.is_reserved
                ):
                    return False
        return True
    except Exception:
        return False


def send_webhook_alert(webhook_url: str, farm_name: str, alertas: list[str], ndvi: float = None) -> bool:
    """Dispara notificação operacional estruturada para Webhooks (Discord, Slack, Telegram, Zapier)."""
    import requests
    if not is_safe_webhook_url(webhook_url):
        return False
    
    # Formato compatível com Discord e Slack
    if "discord.com" in webhook_url or "slack.com" in webhook_url:
        alertas_txt = "\n".join([f"• {a}" for a in alertas])
        payload = {
            "content": f"🚨 **Alerta OmniCrop AI · Fazenda {farm_name}**\n**NDVI Atual/Projetado:** {ndvi if ndvi is not None else 'N/A'}\n**Riscos Detectados:**\n{alertas_txt}\n👉 *Acesse o dashboard para simular intervenções no pivô/adubação.*"
        }
    else:
        payload = {
            "title": f"🚨 Alerta Operacional: {farm_name} (OmniCrop AI)",
            "farm_name": farm_name,
            "ndvi_atual": ndvi,
            "alertas": alertas,
            "action_required": "Acessar Dashboard para simular intervenção e ajustar manejo."
        }
        
    try:
        r = requests.post(webhook_url, json=payload, timeout=6, allow_redirects=False)
        return r.status_code in [200, 204]
    except Exception as e:
        print(f"Erro ao enviar webhook: {e}")
        return False

def dispatch_alert(destination: str, farm_name: str, alertas: list[str], ndvi: float = None) -> dict:
    """
    Roteador inteligente de alertas:
    Identifica automaticamente se o canal é Webhook ou E-mail e despacha a notificação.
    """
    if not destination:
        return {"success": False, "channel": "none", "message": "Destino não informado."}
    
    dest_clean = destination.strip()
    if dest_clean.startswith("http://") or dest_clean.startswith("https://"):
        ok = send_webhook_alert(dest_clean, farm_name, alertas, ndvi)
        return {
            "success": ok,
            "channel": "webhook",
            "message": "Notificação enviada ao Webhook com sucesso!" if ok else "Falha ao enviar webhook (verifique a URL)."
        }
    else:
        send_alert_email(dest_clean, farm_name, alertas)
        return {
            "success": True,
            "channel": "email",
            "message": f"E-mail operacional despachado para {dest_clean}."
        }


def run_daily_cron():
    print("Iniciando rotina de checagem diária...")
    supabase = get_supabase()
    
    # Busca todos os usuarios (precisa de secret service role, mas assumimos permissao de admin aqui)
    try:
        users = supabase.auth.admin.list_users()
    except Exception:
        # Fallback para desenvolvimento sem admin_role
        print("Mockando usuarios...")
        users = [{"id": "user123", "email": "diretor@usina.com"}]

    user_email_map: dict[str, str] = {}
    user_list = getattr(users, "users", users) or []
    for u in user_list:
        uid = u.get("id") if isinstance(u, dict) else getattr(u, "id", None)
        uemail = u.get("email") if isinstance(u, dict) else getattr(u, "email", None)
        if uid and uemail:
            user_email_map[str(uid)] = str(uemail)
        
    # Busca todas as fazendas registradas
    res = supabase.table("fazendas").select("*").execute()
    farms = res.data
    
    for farm in farms:
        print(f"Analisando fazenda: {farm['farm_name']}")
        try:
            # 1. Puxa os dados climáticos reais dos satelites
            df_live, today = fetch_farm_data(farm['lat'], farm['lon'])
            
            # 2. Roda pelo Gradient Boosting
            payload = build_payload(today)
            resultado = get_prediction(payload)
            
            # 3. Dispara alertas se houver riscos (e se estiver ativo para a fazenda)
            alertas = resultado.get("fatores_de_risco_identificados", [])
            if len(alertas) > 0:
                if farm.get('receber_alertas', True) == False:
                    print(f"🔕 Avisos desativados pelo usuario para {farm['farm_name']}. Pulando...")
                    continue

                print(f"⚠️ {len(alertas)} alertas disparados! Despachando notificações...")
                webhook_url = farm.get("webhook_url")
                if webhook_url:
                    send_webhook_alert(webhook_url, farm["farm_name"], alertas)

                email_dono = user_email_map.get(str(farm.get("user_id", "")))
                if email_dono:
                    send_alert_email(email_dono, farm['farm_name'], alertas)
            else:
                print("✅ Tudo OK. Sem alertas para enviar.")
                
        except Exception as e:
            print(f"Erro ao processar {farm['farm_name']}: {e}")

if __name__ == "__main__":
    run_daily_cron()
