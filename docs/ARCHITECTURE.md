# 🏗️ Arquitetura do Sistema & Catálogo de Serviços — OmniCrop AI

[⬅️ Voltar ao Índice de Documentação](README.md)

---

## 1. Visão Geral (Clean Architecture)

O **OmniCrop AI** desacopla completamente a camada de apresentação visual da engenharia de dados e inferência preditiva, permitindo que o mesmo núcleo agronômico alimente tanto o **Dashboard Web (Streamlit)** quanto integrações corporativas via **API RESTful Headless (FastAPI)**:

```text
┌────────────────────────────────────────────────────────────────────────────┐
│                        CAMADA DE APRESENTAÇÃO & CLIENTES                   │
│   • Dashboard Web Interativo (Streamlit: app.py + pages/*)                 │
│   • Clientes Externos / ERPs Agrícolas / Nodos IoT (via HTTP REST JSON)    │
└───────────────────┬────────────────────────────────────┬───────────────────┘
                    │                                    │
                    ▼                                    ▼
┌───────────────────────────────────────┐  ┌─────────────────────────────────┐
│     NÚCLEO DE DOMÍNIO & ML (src/)     │◄─┤  HEADLESS REST API (FastAPI)    │
│ • Predict & XAI (src/models/)         │  │  • Routers modulares (/api/v1)  │
│ • Dicionário Biológico (crop_config)  │  │  • Contratos Pydantic v2        │
│ • Motor Híbrido Gold (gold_engine)    │  │  • Middleware Trace-ID & CORS   │
│ • Data Drift KS + PSI (src/mlops/)    │  └─────────────────────────────────┘
│ • Laudos Executivos PDF (src/reports) │
│ • Cache Redis/Memória & Jobs Async    │
└─────────┬───────────────────┬─────────┴───────────────────┬────────────────┘
          │                   │                             │
          ▼                   ▼                             ▼
┌───────────────────┐ ┌───────────────────────────┐ ┌────────────────────────┐
│ SUPABASE POSTGRES │ │ AZURE BLOB DATA LAKE      │ │ PROVEDORES EXTERNOS    │
│ • PostGIS WGS84   │ │ • Bronze (JSON Bruto/IoT) │ │ • Open-Meteo API       │
│ • Multi-Tenant RLS│ │ • Silver (Parquet Limpo)  │ │ • Google Gemini API    │
│ • Trilha LGPD     │ │ • Gold (KPIs Executivos)  │ │ • Hugging Face Hub     │
└───────────────────┘ └───────────────────────────┘ └────────────────────────┘
```

---

## 2. Pipeline de Dados Medallion (Bronze ➔ Silver ➔ Gold)

1. **Camada Bronze (`omnicrop-data-lake-bronze`):**
   - Recebe payloads brutos JSON da API meteorológica Open-Meteo (validados por contrato `OpenMeteoResponse` em `src/data/schemas.py`) e lotes horários de sensores IoT (`infra/simulate_iot_sensors.py`), particionados por `year=YYYY/month=MM/`.
2. **Camada Silver (`omnicrop-data-lake-silver`):**
   - Achatamento tabular, tratamento determinístico de falhas de sensor, tipagem estrita e cálculo vetorizado de Graus-Dia (`GDD`), amplitude térmica e janelas móveis em formato colunar **Apache Parquet**.
3. **Camada Gold (`omnicrop-data-lake-gold` & tabela `kpis_gold`):**
   - Consolida janelas quinzenais de **Balanço Hídrico Líquido** ($\sum P - \sum ET_0$), contagem de veranicos, soma térmica e classificação de risco hídrico (`BAIXO`, `MODERADO`, `CRÍTICO`).
   - Entre Silver e Gold, o módulo `src/mlops/data_drift.py` executa auditoria estatística via **Teste de Kolmogorov-Smirnov (`ks_2samp`)** e **Population Stability Index (`PSI`)**.

> Para detalhes sobre processamento distribuído acima de 500 mil registros com Apache Spark, consulte [`BIG_DATA_ARCHITECTURE.md`](BIG_DATA_ARCHITECTURE.md).

---

## 3. Modelagem Biofísica Multi-Cultura & Explicabilidade (XAI)

O registro biológico central (`src/core/crop_config.py`) parametriza 5 culturas com modelos `HistGradientBoostingRegressor` treinados sob validação temporal *Walk-Forward* (sem *data leakage*):

| Cultura | `crop_id` | $T_b$ (°C) | $K_c$ Médio | MAE | RMSE | $R^2$ |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: |
| **Cana-de-Açúcar** | `sugarcane` | 18.0 | 1.05 | 0.0217 | 0.0315 | 0.8520 |
| **Soja** | `soybean` | 10.0 | 1.15 | 0.0557 | 0.1122 | 0.8685 |
| **Milho** | `corn` | 10.0 | 1.20 | 0.1022 | 0.1460 | 0.7053 |
| **Café** | `coffee` | 10.0 | 1.05 | 0.0254 | 0.0391 | 0.8801 |
| **Pastagem / Pecuária** | `pasture` | 15.0 | 0.90 | 0.0238 | 0.0389 | 0.9674 |

Cada predição é acompanhada pela decomposição marginal `explain_prediction_delta()` (`src/models/predict.py`), que isola o efeito individual das janelas de precipitação (`30d`, `60d`, `90d`) e soma térmica (`GDA_mensal`) no NDVI projetado.

---

## 4. Catálogo da API Headless (`src/api/`)

Documentação interativa automática disponível em `/docs` (Swagger UI) e `/redoc` ao iniciar o serviço FastAPI:

| Domínio | Método | Endpoint | Responsabilidade |
| :--- | :---: | :--- | :--- |
| **Health** | `GET` | `/health` | Prontidão do serviço, versão e estado dos Circuit Breakers (`pybreaker`). |
| **Predict & XAI** | `POST` | `/api/v1/predict/ndvi` | Inferência do Satélite Virtual + Decomposição XAI Waterfall + Recomendação DSS. |
| **Farms & Geo** | `GET` | `/api/v1/farms` | Listagem de fazendas do usuário com polígonos GeoJSON assegurados. |
| **Farms & Geo** | `POST` | `/api/v1/farms` | Cadastro de talhão com autogeração perimetral geodésica caso omitida. |
| **Farms & Geo** | `PUT` | `/api/v1/farms/{farm_id}` | Atualização cadastral, limites de alerta ou geometria do talhão. |
| **Farms & Geo** | `DELETE` | `/api/v1/farms/{farm_id}` | Exclusão de fazenda com registro em trilha de auditoria. |
| **Farms & Geo** | `GET` | `/api/v1/farms/{farm_id}/gold-kpis` | Consulta do resumo executivo mais recente da Camada Ouro. |
| **Copilot** | `POST` | `/api/v1/copilot/ask` | Assistente agronômico RAG Grounded (Google Gemini + fallback determinístico). |
| **IoT Telemetry** | `POST` | `/api/v1/telemetry/iot` | Ingestão validada de sensores de solo e molhamento foliar na Camada Bronze. |
| **Reports** | `POST` | `/api/v1/reports/pdf` | Emissão de laudo técnico executivo em PDF (binário ou Base64). |
| **MLOps** | `GET` | `/api/v1/mlops/drift-status` | Relatório estatístico de estabilidade populacional (PSI e KS p-value). |
| **Audit** | `GET` | `/api/v1/audit/logs` | Histórico cronológico de auditoria LGPD do usuário. |
| **Jobs & Cache** | `POST` | `/api/v1/jobs/batch-kpis` | Processamento assíncrono em lote de balanço hídrico (`HTTP 202`). |
| **Jobs & Cache** | `POST` | `/api/v1/jobs/batch-reports` | Emissão assíncrona em lote de laudos executivos (`HTTP 202`). |
| **Jobs & Cache** | `POST` | `/api/v1/jobs/batch-retrain` | Rotina assíncrona de calibração de modelos (`HTTP 202`). |
| **Jobs & Cache** | `GET` | `/api/v1/jobs` / `/jobs/{id}` | Listagem e acompanhamento percentual de jobs em background. |
| **Jobs & Cache** | `POST` | `/api/v1/jobs/{id}/cancel` | Cancelamento seguro de job pendente ou em execução. |
| **Jobs & Cache** | `GET/POST` | `/api/v1/cache/stats` · `/clear` | Telemetria de hits/misses e invalidação do cache centralizado (Redis/Memória). |
