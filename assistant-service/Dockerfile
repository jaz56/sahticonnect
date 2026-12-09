# Assistant SahtiConnect (FastAPI). À construire depuis la RACINE du dépôt (le contrat est dans docs/openapi) :
#   docker build -f assistant-service/Dockerfile -t sahticonnect/assistant-service .
#   docker build -f assistant-service/Dockerfile --target tests .     (exécute pytest en Python 3.12)

# ---------- Étape 1 : dépendances (compilées une fois, copiées ensuite) ----------
FROM python:3.12-slim AS dependances
ENV PIP_NO_CACHE_DIR=1 PIP_DISABLE_PIP_VERSION_CHECK=1
COPY assistant-service/requirements.txt /tmp/requirements.txt
# 3 essais : un téléchargement interrompu depuis PyPI ne doit pas faire échouer docker compose up --build
RUN pip install --prefix=/install -r /tmp/requirements.txt \
    || (sleep 5 && pip install --prefix=/install -r /tmp/requirements.txt) \
    || (sleep 15 && pip install --prefix=/install -r /tmp/requirements.txt)

# ---------- Étape facultative : tests (gateway simulée, aucun réseau) ----------
FROM python:3.12-slim AS tests
ENV PYTHONDONTWRITEBYTECODE=1 PIP_NO_CACHE_DIR=1 PIP_DISABLE_PIP_VERSION_CHECK=1
COPY --from=dependances /install /usr/local
WORKDIR /src/assistant-service
COPY assistant-service/requirements-dev.txt assistant-service/requirements.txt ./
RUN pip install -r requirements-dev.txt
COPY docs/openapi/assistant.yaml /src/docs/openapi/assistant.yaml
COPY assistant-service/pytest.ini ./
COPY assistant-service/assistant assistant
COPY assistant-service/tests tests
RUN python -m pytest -q -p no:cacheprovider

# ---------- Étape 2 : exécution ----------
FROM python:3.12-slim
ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1 PORT=8086
COPY --from=dependances /install /usr/local
WORKDIR /app
COPY assistant-service/assistant assistant

# Utilisateur sans privilèges
RUN useradd --system --uid 10086 --no-create-home assistant
USER assistant

EXPOSE 8086
# Pas de curl dans l'image slim : sonde en Python (GET /health, public)
HEALTHCHECK --interval=10s --timeout=3s --start-period=10s --retries=6 \
    CMD ["python", "-c", "import urllib.request,sys; sys.exit(0 if urllib.request.urlopen('http://localhost:8086/health', timeout=2).status == 200 else 1)"]

ENTRYPOINT ["python", "-m", "assistant"]
