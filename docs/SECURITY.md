# 🛡️ Política de Segurança & Governança — OmniCrop AI

[⬅️ Voltar ao Índice de Documentação](README.md)

Este documento descreve a política de reporte responsável de vulnerabilidades, os controles defensivos efetivamente implementados no **OmniCrop AI** e as diretrizes operacionais de segurança.

---

## 1. Versões Suportadas

Apenas a versão ativa na branch `main` recebe atualizações e correções contínuas de segurança:

| Componente | Suporte | Ambiente de Referência |
| :--- | :---: | :--- |
| **OmniCrop Web (Streamlit v2.0)** | ✅ Ativo | [omnicropai.streamlit.app](https://omnicropai.streamlit.app) |
| **Headless REST API (FastAPI v1.0)** | ✅ Ativo | Container / Microsserviço |
| **Versões anteriores / legadas** | ❌ Encerrado | N/A |

---

## 2. Reporte Responsável de Vulnerabilidades

Caso identifique uma falha de segurança no projeto:

1. **Não abra uma issue pública** contendo detalhes técnicos ou passos de exploração.
2. Utilize o canal confidencial **[Private Vulnerability Reporting](https://github.com/PhSandoval/OmniCrop.AI/security/advisories/new)** na aba *Security* do repositório no GitHub.
3. Inclua o componente afetado, impacto estimado e passos mínimos para verificação segura.

> **Diretriz Ética:** Não realize testes de negação de serviço (DoS/DDoS), varreduras automatizadas agressivas contra a instância pública ou tentativas de acesso a dados de terceiros.

---

## 3. Controles Defensivos Ativos no Código

- **Isolamento Multi-Tenant no Banco de Dados (RLS):** Políticas estritas no Supabase PostgreSQL (`infra/sql/supabase_schema.sql`) garantem que `fazendas`, `kpis_gold` e `audit_logs` exijam correspondência criptográfica com `auth.uid()` para usuários autenticados.
- **Auditoria Contínua de Dependências (SCA):** Gate automatizado com `pip-audit` em `.github/workflows/ci.yml` contra vulnerabilidades conhecidas (CVEs), sob permissões mínimas (`contents: read`).
- **Validação de Contratos e Limites Físicos (Pydantic v2):** Limites estritos de plausibilidade termodinâmica, tamanho de lote IoT (`max_length=1000`), tamanho de prompts no Copilot (`max_length=2000`) e sanitização contra *Path Traversal* em identificadores de hardware (`infra/simulate_iot_sensors.py`).
- **Prevenção de XSS no Frontend:** Escapamento HTML sistemático (`html.escape()`) na renderização de nomes de fazendas, municípios e cabeçalhos customizados.
- **Segurança de Containers e Segredos:**
  - `.dockerignore` e `.gitignore` bloqueiam o empacotamento ou versionamento de `.env`, `.streamlit/secrets.toml` e artefatos locais;
  - Execução do container sob usuário dedicado sem privilégios (`appuser`, UID `10001`) e bind local restrito (`127.0.0.1`) para o Redis no `docker-compose.yml`;
  - Mascaramento recursivo no `JSONFormatter` (`src/core/logger.py`) para chaves sensíveis (`token`, `password`, `secret`, `api_key`, `connection_string`, `supabase_key`, `cookie`, `jwt`).
- **Encerramento Completo de Sessão:** Limpeza explícita de tokens em sessão, revogação no Supabase Auth e remoção de cookies no fluxo de logout.

---

## 4. Recomendações de Hardening para Deploy Corporativo da API REST

Ao expor o microsserviço FastAPI (`src/api/`) diretamente na internet pública (fora de rede privada/VPN), recomenda-se habilitar na camada de gateway/aplicação:
1. **Validação Criptográfica Estrita de JWT:** Verificação da assinatura do Bearer Token contra o JWKS/JWT Secret do Supabase em `src/api/dependencies.py` e bloqueio (`HTTP 401/403`) de requisições anônimas em rotas de escrita/administração.
2. **Autenticação M2M para Gateways IoT:** Exigência de chave de API ou mTLS no endpoint `POST /api/v1/telemetry/iot`.
3. **Resolução DNS Anti-Rebinding em Webhooks:** Validação do IP resolvido via `socket.getaddrinfo()` e `allow_redirects=False` em `src/utils/daily_alerts.py`.
4. **Rate Limiting e WAF:** Limitação de taxa por IP/usuário nos endpoints que acionam LLMs (`/api/v1/copilot/ask`, `/api/v1/reports/pdf`) para prevenção de *Denial of Wallet*.
