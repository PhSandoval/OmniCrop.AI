# ==============================================================================
# OmniCrop AI - Production Dockerfile (Hardened Non-Root Runtime)
# Suporta tanto o serviço Headless FastAPI quanto o Dashboard Streamlit
# ==============================================================================
FROM python:3.11-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PYTHONPATH=/app

WORKDIR /app

# Dependências mínimas do sistema
RUN apt-get update && apt-get install -y --no-install-recommends \
    build-essential \
    curl \
    && rm -rf /var/lib/apt/lists/* \
    && useradd --create-home --uid 10001 --shell /usr/sbin/nologin appuser

# Instalação das dependências Python com cache isolado
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Cópia do código-fonte (filtrado por .dockerignore) com ownership sem privilégios
COPY --chown=appuser:appuser . .

# Execução segura sem privilégios de root (CIS Docker Benchmark)
USER appuser

# 8000: FastAPI REST API | 8501: Streamlit Frontend
EXPOSE 8000 8501

CMD ["uvicorn", "src.api.main:app", "--host", "0.0.0.0", "--port", "8000"]
