"""Journal au même format que les services Java : ``[corrId] date niveau [thread] logger : message``.

L'identifiant de corrélation est porté par une ContextVar : elle suit la requête dans les coroutines (y compris le
générateur du flux SSE, exécuté dans le contexte de la requête) et elle est recopiée dans chaque appel à la gateway.
"""

from __future__ import annotations

import logging
import re
import uuid
from contextvars import ContextVar
from datetime import datetime

from .config import FUSEAU

ENTETE = "X-Correlation-Id"
_VALEUR_ACCEPTEE = re.compile(r"[A-Za-z0-9._:-]{1,64}")
correlation: ContextVar[str] = ContextVar("correlation", default="-")


def valider(valeur: str | None) -> str:
    """Valeur reçue si elle est courte et sans caractère de contrôle (pas d'injection dans les logs), sinon UUID."""
    if valeur and _VALEUR_ACCEPTEE.fullmatch(valeur):
        return valeur
    return str(uuid.uuid4())


class _FiltreCorrelation(logging.Filter):
    def filter(self, record: logging.LogRecord) -> bool:
        record.correlationId = correlation.get()
        return True


class _Format(logging.Formatter):
    def formatTime(self, record: logging.LogRecord, datefmt: str | None = None) -> str:  # noqa: N802 (API logging)
        return datetime.fromtimestamp(record.created, FUSEAU).isoformat(timespec="milliseconds")


FORMAT = "[%(correlationId)s] %(asctime)s %(levelname)5s [%(threadName)15.15s] %(name)-40.40s : %(message)s"


def configurer(niveau: int = logging.INFO) -> None:
    gestionnaire = logging.StreamHandler()
    gestionnaire.addFilter(_FiltreCorrelation())
    gestionnaire.setFormatter(_Format(FORMAT))
    racine = logging.getLogger()
    racine.handlers[:] = [gestionnaire]
    racine.setLevel(niveau)
    # uvicorn : mêmes lignes que le reste ; le journal d'accès est remplacé par une ligne par requête (middleware)
    for nom in ("uvicorn", "uvicorn.error"):
        journal = logging.getLogger(nom)
        journal.handlers[:] = []
        journal.propagate = True
    logging.getLogger("uvicorn.access").disabled = True
    # bibliothèques HTTP : pas de ligne par requête (les en-têtes pourraient contenir le jeton)
    for nom in ("httpx", "httpcore", "httpx2", "anthropic"):
        logging.getLogger(nom).setLevel(logging.WARNING)
