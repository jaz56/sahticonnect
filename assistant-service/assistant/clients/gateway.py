"""Accès à l'API Gateway, seul point d'entrée vers les services.

Chaque requête porte :
- ``Authorization: Bearer <jeton de l'utilisateur>`` : le MÊME jeton que celui reçu (relais du jeton). La gateway
  applique donc sa matrice de rôles et ajoute ``X-Patient-Id`` pour un patient : l'assistant ne peut rien faire
  que l'utilisateur ne pourrait faire lui-même depuis le client web ;
- ``X-Correlation-Id`` : l'identifiant de la requête reçue, pour suivre l'appel de service en service.

Les durées des appels sont cumulées dans ``Mesures`` : elles alimentent l'événement ``outil_appele``.
"""

from __future__ import annotations

import time
from dataclasses import dataclass, field

import httpx

from .. import journal


class ErreurService(Exception):
    """Erreur d'un service (ou de la gateway) : statut HTTP, code stable du contrat, message lisible."""

    def __init__(self, statut: int, code: str, message: str) -> None:
        super().__init__(message)
        self.statut = statut
        self.code = code
        self.message = message


@dataclass
class Mesures:
    """Appels réels effectués pour un outil : nombre et durée cumulée."""
    appels: int = 0
    duree_ms: int = 0
    codes: list[str] = field(default_factory=list)


class Gateway:
    def __init__(self, base_url: str, delai_s: float = 10.0, transport: httpx.AsyncBaseTransport | None = None) -> None:
        self._client = httpx.AsyncClient(base_url=base_url, timeout=delai_s, transport=transport)

    async def fermer(self) -> None:
        await self._client.aclose()

    async def envoyer(self, methode: str, chemin: str, jeton: str, mesures: Mesures, *,
                      params: dict | None = None, json: object = None, contenu: str | None = None,
                      entetes: dict[str, str] | None = None) -> httpx.Response:
        tous = {"Authorization": f"Bearer {jeton}", journal.ENTETE: journal.correlation.get(), **(entetes or {})}
        debut = time.perf_counter()
        try:
            return await self._client.request(methode, chemin, params=_sans_vides(params), json=json,
                                              content=contenu.encode("utf-8") if contenu is not None else None,
                                              headers=tous)
        except httpx.TimeoutException:
            raise ErreurService(504, "SERVICE_INDISPONIBLE", "La gateway n'a pas répondu à temps") from None
        except httpx.TransportError as e:
            raise ErreurService(503, "SERVICE_INDISPONIBLE", f"Gateway injoignable : {type(e).__name__}") from None
        finally:
            mesures.appels += 1
            mesures.duree_ms += round((time.perf_counter() - debut) * 1000)


def _sans_vides(params: dict | None) -> dict | None:
    return {k: v for k, v in params.items() if v is not None} if params else None


def erreur_depuis_reponse(reponse: httpx.Response, service: str) -> ErreurService:
    """Réponse non 2xx → ErreurService, à partir du schéma Erreur (portail, orchestrateur, fallback de la gateway)."""
    try:
        corps = reponse.json()
    except ValueError:
        corps = {}
    code = corps.get("code") if isinstance(corps, dict) else None
    message = corps.get("message") if isinstance(corps, dict) else None
    if not code:
        code = {401: "NON_AUTHENTIFIE", 403: "ACCES_REFUSE", 404: "RESSOURCE_INTROUVABLE",
                503: "SERVICE_INDISPONIBLE", 504: "SERVICE_INDISPONIBLE"}.get(reponse.status_code, "ERREUR_SERVICE")
    return ErreurService(reponse.status_code, code, message or f"{service} a répondu HTTP {reponse.status_code}")
