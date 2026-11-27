# 📚 Central de Documentação Técnica — OmniCrop AI

Bem-vindo à documentação de engenharia, arquitetura, segurança e operação do **OmniCrop AI**. Os documentos abaixo organizam o conhecimento técnico do sistema por domínio de responsabilidade:

---

## 🧭 Índice de Documentos

| Documento | Público-Alvo | Escopo |
| :--- | :--- | :--- |
| **[`ARCHITECTURE.md`](ARCHITECTURE.md)** | Engenheiros de Software, Dados & ML | Visão Clean Architecture, fluxo Medallion, catálogo completo da API RESTful (FastAPI), Cache Híbrido, Background Jobs e Modelos Multi-Cultura. |
| **[`BIG_DATA_ARCHITECTURE.md`](BIG_DATA_ARCHITECTURE.md)** | Arquitetos de Dados, Tech Leads & Usinas | Blueprint de escalabilidade horizontal Dual-Engine (`Pandas + PyArrow` vs. `Apache Spark / PySpark`), janelas distribuídas e estimativa de custos em larga escala. |
| **[`OPERATIONS.md`](OPERATIONS.md)** | DevOps, SRE & Desenvolvedores | Guia prático de configuração local (`.env`), deploy no Streamlit Cloud, containerização com Docker Compose, pipelines GitHub Actions e banco Supabase. |
| **[`SECURITY.md`](SECURITY.md)** | Segurança da Informação & Auditoria | Política de divulgação responsável, matriz real de controles ativos (RLS, SCA, SSRF, sanitização), trilha LGPD e roadmap de hardening. |

---

## 🗂️ Recursos Adicionais em `docs/`

- **[`notebooks/`](notebooks/)**: Notebooks de exploração científica de NDVI (`01_eda_ndvi.ipynb`) e extração geoespacial (`earthengine_geemap_starter.ipynb`).
- **[`prints/`](prints/)**: Capturas técnicas de evidência da esteira de qualidade (`100.0% coverage`) e auditoria estatística de Data Drift (`KS-test` e `PSI`).
