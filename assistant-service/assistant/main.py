"""Application FastAPI de l'assistant-service (port 8086).

Lancement : ``uvicorn --factory assistant.main:creer_app --host 0.0.0.0 --port 8086`` (ou ``python -m assistant``).
"""

from __future__ import annotations

import logging
import time
from collections.abc import Callable
from contextlib import asynccontextmanager
from datetime import datetime

import anthropic
import httpx
from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.openapi.utils import get_openapi
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

from . import journal
from .clients.gateway import Gateway
from .config import FUSEAU, Config, charger
from .erreurs import ErreurApi, corps_erreur
from .moteur.assistant import Assistant
from .moteur.conversations import MagasinConversations
from .moteur.llm import MoteurIA
from .moteur.regles import MoteurRegles
from .outils import TOUS, ExecuteurOutils
from .securite.actions import MagasinActions
from .securite.jetons import VerificateurJetons
from .securite.limite import LimiteDebit
from .api.routes import routeur
from .api.schemas import EVENEMENTS

_journal = logging.getLogger("assistant.http")

DESCRIPTION = ("Assistant SahtiConnect : aide chaque rôle en appelant les services existants via l'API Gateway, "
               "avec le jeton de l'utilisateur. Contrat : docs/openapi/assistant.yaml.")


class MiddlewareCorrelation:
    """ASGI pur (pas BaseHTTPMiddleware) : la ContextVar posée ici reste visible dans le générateur du flux SSE.

    X-Correlation-Id repris (s'il est valide) ou généré, renvoyé dans la réponse ; une ligne de journal par requête
    (méthode, chemin, statut, durée), sauf /health (healthcheck toutes les 10 s).
    """

    def __init__(self, app) -> None:
        self.app = app

    async def __call__(self, scope, receive, send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        recu = next((v.decode("latin-1") for k, v in scope["headers"] if k == b"x-correlation-id"), None)
        identifiant = journal.valider(recu)
        jeton = journal.correlation.set(identifiant)
        debut = time.perf_counter()
        statut = 500

        async def envoyer(message) -> None:
            nonlocal statut
            if message["type"] == "http.response.start":
                statut = message["status"]
                message["headers"] = [*message.get("headers", []), (b"x-correlation-id", identifiant.encode())]
            await send(message)

        try:
            await self.app(scope, receive, envoyer)
        finally:
            if scope["path"] != "/health":
                _journal.info("%s %s → %s (%d ms)", scope["method"], scope["path"], statut,
                              (time.perf_counter() - debut) * 1000)
            journal.correlation.reset(jeton)


def _reponse_erreur(request: Request, statut: int, code: str, message: str, entetes: dict | None = None,
                    details: list | None = None) -> JSONResponse:
    return JSONResponse(corps_erreur(statut, code, message, request.url.path, details), status_code=statut,
                        headers=entetes)


def _openapi(app: FastAPI) -> dict:
    """OpenAPI généré, aligné sur le contrat : pas de 422 (les erreurs de validation sont des 400 Erreur), schémas
    des événements SSE ajoutés aux composants."""
    if app.openapi_schema:
        return app.openapi_schema
    schema = get_openapi(title="SahtiConnect – Assistant", version="1.0.0", description=DESCRIPTION, routes=app.routes)
    for chemin in schema["paths"].values():
        for operation in chemin.values():
            operation["responses"].pop("422", None)
    composants = schema.setdefault("components", {}).setdefault("schemas", {})
    for nom in ("HTTPValidationError", "ValidationError"):
        composants.pop(nom, None)
    for modele in EVENEMENTS:
        definition = modele.model_json_schema(ref_template="#/components/schemas/{model}")
        composants.update(definition.pop("$defs", {}))
        composants[modele.__name__] = definition
    # le flux SSE n'a pas de corps JSON
    schema["paths"]["/conversations/messages"]["post"]["responses"]["200"]["content"] = {
        "text/event-stream": {"schema": {"type": "string"}}}
    app.openapi_schema = schema
    return schema


def creer_app(config: Config | None = None, *, verificateur: VerificateurJetons | None = None,
              transport: httpx.AsyncBaseTransport | None = None, client_ia: anthropic.AsyncAnthropic | None = None,
              horloge: Callable[[], datetime] | None = None) -> FastAPI:
    """Fabrique : les tests injectent un vérificateur de jetons, une gateway simulée, un faux client IA, une horloge."""
    journal.configurer()
    config = config or charger()
    horloge = horloge or (lambda: datetime.now(FUSEAU))

    gateway = Gateway(config.gateway_url, config.delai_gateway_s, transport)
    magasin = MagasinActions(config.duree_action_s, horloge)
    executeur = ExecuteurOutils(TOUS, gateway, magasin, horloge)
    regles = MoteurRegles(executeur, horloge, config.delai_morceaux_ms)
    ia = None
    if client_ia is not None or config.ia_configuree:
        # max_retries=1 : en cas de panne, on bascule vite en mode règles plutôt que d'attendre
        client = client_ia or anthropic.AsyncAnthropic(api_key=config.cle_api, timeout=30.0, max_retries=1)
        ia = MoteurIA(client, config.modele, executeur, horloge)

    @asynccontextmanager
    async def cycle_de_vie(_app: FastAPI):
        _journal.info("Assistant démarré : mode %s%s, gateway %s", "IA" if ia else "REGLES",
                      f" ({config.modele})" if ia else "", config.gateway_url)
        yield
        await gateway.fermer()

    app = FastAPI(title="SahtiConnect – Assistant", version="1.0.0", description=DESCRIPTION, lifespan=cycle_de_vie,
                  docs_url="/docs", redoc_url=None)
    app.state.config = config
    app.state.verificateur = verificateur or VerificateurJetons(config.issuer, config.audience, config.jwks_url)
    app.state.limite = LimiteDebit(config.limite_par_minute)
    app.state.magasin_actions = magasin
    app.state.conversations = MagasinConversations(config.duree_conversation_s, horloge)
    app.state.executeur = executeur
    app.state.assistant = Assistant(regles, ia, horloge, config.pause_ia_s)
    app.include_router(routeur)
    app.add_middleware(MiddlewareCorrelation)
    app.openapi = lambda: _openapi(app)

    @app.exception_handler(ErreurApi)
    async def _erreur_api(request: Request, e: ErreurApi) -> JSONResponse:
        return _reponse_erreur(request, e.statut, e.code, e.message, e.entetes, e.details)

    @app.exception_handler(RequestValidationError)
    async def _validation(request: Request, e: RequestValidationError) -> JSONResponse:
        details = [{"champ": ".".join(str(p) for p in err["loc"] if p != "body") or "corps", "message": err["msg"]}
                   for err in e.errors()]
        return _reponse_erreur(request, 400, "REQUETE_INVALIDE", "La requête contient des champs invalides",
                               details=details)

    @app.exception_handler(StarletteHTTPException)
    async def _http(request: Request, e: StarletteHTTPException) -> JSONResponse:
        code = {404: "RESSOURCE_INTROUVABLE", 405: "METHODE_NON_SUPPORTEE"}.get(e.status_code, "ERREUR_HTTP")
        return _reponse_erreur(request, e.status_code, code, str(e.detail))

    @app.exception_handler(Exception)
    async def _inattendue(request: Request, e: Exception) -> JSONResponse:
        _journal.exception("Erreur inattendue")
        return _reponse_erreur(request, 500, "ERREUR_INTERNE", "Erreur inattendue de l'assistant")

    return app
