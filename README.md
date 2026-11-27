# 🌱 OmniCrop AI

[![CI Status](https://github.com/PhSandoval/OmniCrop.AI/actions/workflows/ci.yml/badge.svg?branch=main)](https://github.com/PhSandoval/OmniCrop.AI/actions/workflows/ci.yml)
[![Tests](https://img.shields.io/badge/pytest-203%20passed-brightgreen?logo=pytest&logoColor=white)](https://github.com/PhSandoval/OmniCrop.AI/actions/workflows/ci.yml)
[![Core Coverage](https://img.shields.io/badge/coverage-100.0%25%20core-brightgreen?logo=codecov&logoColor=white)](https://github.com/PhSandoval/OmniCrop.AI/actions/workflows/ci.yml)
[![Security Policy](https://img.shields.io/badge/security-policy-blue?logo=shield&logoColor=white)](docs/SECURITY.md)
[![Python](https://img.shields.io/badge/Python-3.10%20%7C%203.11%20%7C%203.14-3776AB?logo=python&logoColor=white)](https://www.python.org/)
[![Cloud](https://img.shields.io/badge/Azure-Data%20Lake%20Medallion-0078D4?logo=microsoftazure&logoColor=white)](https://azure.microsoft.com/)
[![Streamlit](https://img.shields.io/badge/Streamlit-Live%20App-FF4B4B?logo=streamlit&logoColor=white)](https://omnicropai.streamlit.app)

**OmniCrop AI** é um **SaaS de Inteligência Agronômica e Sistema de Suporte à Decisão (DSS)** para agricultura de precisão. Suporta **5 culturas agrícolas** com calibração biofísica e modelos dedicados (**Cana-de-Açúcar, Soja, Milho, Café e Pastagem**), combinando modelos preditivos, engenharia de dados Medallion na nuvem Azure, explicabilidade matemática (XAI) e IA generativa fundamentada.

👉 **Aplicação em produção:** [omnicropai.streamlit.app](https://omnicropai.streamlit.app)  
📚 **Central de Documentação Técnica:** [`docs/README.md`](docs/README.md)

---

## ✨ Pilares da Plataforma

- **Satélite Virtual Preditivo (`HistGradientBoostingRegressor`):** Projeção diária do vigor vegetativo (NDVI) sem depender de janelas orbitais livres de nuvens.
- **Data Lake Medallion (Azure Blob Storage):** Pipeline automatizado em camadas **Bronze** (JSON bruto e IoT), **Silver** (Parquet tipado e features) e **Gold** (KPIs executivos quinzenais), com motor híbrido `Pandas + PyArrow` / `PySpark`.
- **Explicabilidade Matemática (XAI Waterfall) & MLOps:** Decomposição marginal do efeito de cada variável climática e auditoria contínua de Data Drift via **Kolmogorov-Smirnov (`ks_2samp`)** e **Population Stability Index (`PSI`)**.
- **Copilot Agronômico & Laudos PDF:** Assistente generativo *Grounded RAG* (Google Gemini com fallback determinístico offline) e emissão instantânea de relatórios técnicos executivos.
- **Headless REST API (`FastAPI`):** Microsserviços desacoplados com validação Pydantic v2, cache híbrido (`Redis` + memória TTL), jobs assíncronos e trilha de auditoria LGPD.

---

## 🗂️ Organização do Repositório (Clean Architecture)

```text
OmniCrop/
├── .github/workflows/           # Pipelines CI (100% coverage + pip-audit) e CRON Medallion Azure
├── app.py                       # Entrada principal do Dashboard Web (Streamlit)
├── pages/                       # Módulos visuais (Simulador, Análise, Minha Fazenda, Configurações, Copilot)
│
├── src/                         # Núcleo de Domínio, Engenharia de Dados e MLOps
│   ├── api/                     # API RESTful Headless (FastAPI, Routers /api/v1 e Schemas Pydantic v2)
│   ├── core/                    # Registro biológico (5 culturas), Cache Redis/Memória, Jobs, Logger JSON e Circuit Breakers
│   ├── data/                    # Cliente Supabase (PostGIS + RLS), Ingestão Azure Medallion e Contratos
│   ├── features/                # Engenharia de features biofísicas (GDA dinâmico, lags de precipitação)
│   ├── mlops/                   # Auditoria estatística de Data Drift (KS + PSI) e Hugging Face Model Registry
│   ├── models/                  # Inferência multi-cultura, artefatos .pkl, XAI Waterfall e matriz DSS
│   ├── pipelines/               # Dispatcher híbrido Gold Engine e jobs distribuídos Apache Spark (spark/)
│   ├── reports/                 # Gerador corporativo de relatórios executivos em PDF (FPDF2)
│   ├── ui/                      # Componentes visuais reutilizáveis e identidade gráfica
│   └── utils/                   # Geoprocessamento geodésico, contexto RAG e despacho de alertas
│
├── infra/                       # Infraestrutura, Containers e Banco de Dados
│   ├── docker/                  # Dockerfile non-root e docker-compose.yml (API + Web + Redis)
│   ├── sql/                     # DDL PostgreSQL + PostGIS + Políticas Multi-Tenant RLS (supabase_schema.sql)
│   └── simulate_iot_sensors.py  # Simulador biofísico de sensores de campo (umidade, solo e folha)
│
├── docs/                        # Central de Documentação Técnica Organizada
│   ├── README.md                # Índice navegável da documentação
│   ├── ARCHITECTURE.md          # Arquitetura C4, fluxo Medallion e catálogo completo da API REST
│   ├── BIG_DATA_ARCHITECTURE.md # Blueprint de escala corporativa (Pandas Edge vs. Cluster PySpark)
│   ├── OPERATIONS.md            # Guia de variáveis (.env), deploy, Docker e rotinas operacionais
│   ├── SECURITY.md              # Política de segurança, matriz de controles ativos e hardening
│   ├── notebooks/               # Pesquisa exploratória e geoprocessamento
│   └── prints/                  # Evidências visuais de cobertura de testes e motor de Data Drift
│
├── tests/                       # Pirâmide de Testes Automatizados (203 testes · 100.0% de cobertura)
│   ├── unit/                    # 15 suítes unitárias (Modelos, XAI, Drift, Cache/Jobs, PDF, Geo, IoT, Auth)
│   ├── integration/             # Contratos Pydantic, Azure Medallion, Supabase RLS e Endpoints FastAPI
│   └── e2e/                     # Testes de interface com Streamlit AppTest
│
├── .dockerignore                # Isolamento estrito de segredos e dados locais no build de containers
├── .env.example                 # Template documentado de variáveis de ambiente
├── pyproject.toml               # Configuração PEP 621, dependências [dev, spark] e regras de cobertura
└── requirements.txt             # Dependências de produção (compatível nativamente com Streamlit Cloud)
```

---

## 📊 Performance Científica Multi-Cultura (Walk-Forward 2024–2026)

| Cultura | `crop_id` | Algoritmo | $R^2$ | MAE | RMSE | Dinâmica Agronômica Modelada |
| :--- | :---: | :--- | :---: | :---: | :---: | :--- |
| **Cana-de-Açúcar** | `sugarcane` | HistGradientBoosting | **0.8520** | **0.0217** | **0.0315** | Ciclo semi-perene e maturação sacarina ($T_b = 18^\circ\text{C}$). |
| **Soja** | `soybean` | HistGradientBoosting | **0.8685** | **0.0557** | **0.1122** | Fechamento de dossel e enchimento de grãos R1–R6 ($T_b = 10^\circ\text{C}$). |
| **Milho** | `corn` | HistGradientBoosting | **0.7053** | **0.1022** | **0.1460** | Sensibilidade hídrica aguda no pendoamento VT–R3 ($T_b = 10^\circ\text{C}$). |
| **Café** | `coffee` | HistGradientBoosting | **0.8801** | **0.0254** | **0.0391** | Estabilidade de vigor em lavoura perene ($T_b = 10^\circ\text{C}$). |
| **Pastagem** | `pasture` | HistGradientBoosting | **0.9674** | **0.0238** | **0.0389** | Rebrote estival e manejo de biomassa forrageira ($T_b = 15^\circ\text{C}$). |

---

## 🚀 Início Rápido

```bash
# 1. Clonar e preparar ambiente virtual
git clone https://github.com/PhSandoval/OmniCrop.AI.git
cd OmniCrop.AI
python3 -m venv .venv && source .venv/bin/activate

# 2. Instalar dependências completas de desenvolvimento e configurar variáveis
pip install -r requirements.txt && pip install -e ".[dev]"
cp .env.example .env

# 3. Validar segurança de pacotes e suíte de testes (203 testes · 100.0% cobertura)
pip-audit -r requirements.txt --desc
pytest --cov=src --cov=infra --cov-fail-under=100 -v

# 4. Executar Dashboard Web ou API RESTful
streamlit run app.py
# Ou: uvicorn src.api.main:app --host 127.0.0.1 --port 8000 --reload
```

---

## 📚 Documentação Detalhada

- **[Arquitetura & Catálogo de Endpoints REST](docs/ARCHITECTURE.md)**
- **[Escalabilidade Big Data & PySpark](docs/BIG_DATA_ARCHITECTURE.md)**
- **[Operação, Variáveis de Ambiente & Docker](docs/OPERATIONS.md)**
- **[Política de Segurança & Governança LGPD](docs/SECURITY.md)**
