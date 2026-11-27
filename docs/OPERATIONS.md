# 🛠️ Guia de Operação, Deploy & Infraestrutura — OmniCrop AI

[⬅️ Voltar ao Índice de Documentação](README.md)

---

## 1. Pré-requisitos e Configuração Local

1. **Python:** `3.10`, `3.11` ou `3.14`
2. **Ambiente Virtual e Dependências:**
   ```bash
   python3 -m venv .venv
   source .venv/bin/activate

   # Dependências enxutas de produção (idênticas ao Streamlit Cloud):
   pip install -r requirements.txt

   # Ambiente completo de engenharia (FastAPI, Redis, Pytest, Coverage, pip-audit):
   pip install -e ".[dev]"
   ```
3. **Variáveis de Ambiente:**
   Copie o modelo `.env.example` na raiz para `.env` (ou configure `.streamlit/secrets.toml` para uso local no Streamlit):
   ```bash
   cp .env.example .env
   ```

### Matriz de Variáveis de Ambiente

| Variável | Obrigatória? | Descrição |
| :--- | :---: | :--- |
| `SUPABASE_URL` | Sim (Auth/DB) | URL do projeto Supabase (`https://<id>.supabase.co`). |
| `SUPABASE_KEY` | Sim (Auth/DB) | Chave pública `anon` do Supabase (garante aplicação das políticas RLS). |
| `GEMINI_API_KEY` | Opcional | Chave da API Google Gemini. Se ausente, o Copilot e os laudos PDF operam via fallback determinístico offline. |
| `AZURE_CONNECTION_STRING` | Sim (ETL Cloud) | Connection string do Azure Blob Storage para leitura/escrita nas camadas Bronze, Silver e Gold. |
| `REDIS_URL` | Opcional | URI do Redis (`redis://127.0.0.1:6379/0`). Se indisponível, ativa `MemoryCacheBackend` automaticamente. |
| `USE_HF_HUB` | Opcional | Se `"1"`, prioriza download de modelos `.pkl` do Hugging Face Hub (`HF_MODEL_REPO_ID`). |
| `ALERT_WEBHOOK_URL` | Opcional | Webhook externo (Slack/Discord/Zapier) para alertas operacionais e MLOps Data Drift. |
| `CORS_ORIGINS` | Opcional | Lista separada por vírgulas de origens autorizadas na API FastAPI. |

---

## 2. Banco de Dados (Supabase PostgreSQL + PostGIS)

Para provisionar um novo ambiente Supabase ou atualizar o schema existente, execute o script idempotente [`infra/sql/supabase_schema.sql`](../infra/sql/supabase_schema.sql) no **SQL Editor** do Supabase:
- Habilita a extensão `postgis`;
- Cria as tabelas `public.fazendas`, `public.kpis_gold` e `public.audit_logs`;
- Aplica índices espaciais `GIST` e políticas **Row-Level Security (RLS)** estritas vinculadas a `auth.uid()`.

---

## 3. Execução dos Serviços e Qualidade

```bash
# 1. Auditoria de segurança em dependências (SCA):
pip-audit -r requirements.txt --desc

# 2. Suíte completa de testes com gate estrito de 100% de cobertura:
pytest --cov=src --cov=infra --cov-fail-under=100 -v

# 3. Iniciar Dashboard Web (Streamlit):
streamlit run app.py

# 4. Iniciar Headless REST API (FastAPI):
uvicorn src.api.main:app --host 127.0.0.1 --port 8000 --reload
```

---

## 4. Containerização (Docker & Docker Compose)

A imagem de produção ([`infra/docker/Dockerfile`](../infra/docker/Dockerfile)) executa sob usuário sem privilégios (`appuser`, UID `10001`) e utiliza [`.dockerignore`](../.dockerignore) na raiz para impedir vazamento de `.env`, `.git/` ou dados locais:

```bash
# Subir API FastAPI (:8000), Streamlit Web (:8501) e Redis (127.0.0.1:6379):
docker compose -f infra/docker/docker-compose.yml up -d --build

# Acompanhar logs JSON estruturados:
docker compose -f infra/docker/docker-compose.yml logs -f

# Encerrar containers:
docker compose -f infra/docker/docker-compose.yml down
```

---

## 5. Automação CI/CD (GitHub Actions)

- **[`.github/workflows/ci.yml`](../.github/workflows/ci.yml)**: Executado em todo `push` e `pull_request` na `main`. Roda auditoria SCA (`pip-audit`) e exige aprovação integral dos testes com `--cov-fail-under=100`.
- **[`.github/workflows/ingest_weather_azure.yml`](../.github/workflows/ingest_weather_azure.yml)**: Cron diário às `04:00 UTC` (`01:00 BRT`) que simula sensores de campo (Bronze), ingere clima real, audita Data Drift (Silver) e consolida KPIs executivos (Gold) no Azure Blob Storage.
