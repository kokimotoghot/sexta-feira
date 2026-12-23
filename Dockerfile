FROM python:3.13-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    SEXTA_HOME=/data \
    SEXTA_HOST=0.0.0.0 \
    SEXTA_PORT=8100

WORKDIR /app

# Dependencias de build minimas
RUN apt-get update && apt-get install -y --no-install-recommends curl ca-certificates \
    && rm -rf /var/lib/apt/lists/*

COPY pyproject.toml README.md LICENSE ./
COPY sexta ./sexta
RUN pip install --no-cache-dir . && pip cache purge

VOLUME ["/data"]
EXPOSE 8100

HEALTHCHECK --interval=30s --timeout=5s --start-period=15s --retries=3 \
  CMD python -c "import urllib.request;urllib.request.urlopen('http://127.0.0.1:8100/health',timeout=3)" || exit 1

CMD ["sexta-web"]
