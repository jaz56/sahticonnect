"""Configuration lue dans l'environnement (12-factor). Aucune valeur secrète n'est journalisée."""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from zoneinfo import ZoneInfo

#: Modèle Haiku le plus récent (documentation Anthropic, décembre 2026) ; remplaçable par ASSISTANT_MODEL.
MODELE_PAR_DEFAUT = "claude-haiku-5-5"
FUSEAU = ZoneInfo("Africa/Tunis")


def _entier(nom: str, defaut: int) -> int:
    valeur = os.environ.get(nom, "").strip()
    return int(valeur) if valeur else defaut


@dataclass(frozen=True)
class Config:
    # Adresse de l'API Gateway : TOUS les appels aux services passent par elle (jamais d'accès direct)
    gateway_url: str = "http://localhost:8080"
    # Keycloak : issuer PUBLIC exigé dans les jetons (même règle que la gateway), clés lues à l'adresse interne
    issuer: str = "http://localhost:8180/realms/sahticonnect"
    jwks_url: str = "http://localhost:8180/realms/sahticonnect/protocol/openid-connect/certs"
    audience: str = "sahticonnect-gateway"
    # Mode IA : actif seulement si la clé est définie. repr=False : jamais dans un log ni une trace
    cle_api: str | None = field(default=None, repr=False)
    modele: str = MODELE_PAR_DEFAUT
    # Sécurité et limites
    limite_par_minute: int = 20
    duree_action_s: int = 300
    duree_conversation_s: int = 1800
    delai_gateway_s: float = 10.0
    # Mode IA indisponible (erreur de l'API) : on reste en mode règles pendant ce délai avant de réessayer
    pause_ia_s: int = 60
    # Délai entre deux morceaux de texte du mode règles (effet de streaming à la démo) ; 0 dans les tests
    delai_morceaux_ms: int = 12

    @property
    def ia_configuree(self) -> bool:
        return bool(self.cle_api)


def charger() -> Config:
    issuer = os.environ.get("KEYCLOAK_ISSUER", Config.issuer)
    return Config(
        gateway_url=os.environ.get("GATEWAY_URL", Config.gateway_url).rstrip("/"),
        issuer=issuer,
        jwks_url=os.environ.get("KEYCLOAK_JWKS", f"{issuer}/protocol/openid-connect/certs"),
        audience=os.environ.get("KEYCLOAK_AUDIENCE", Config.audience),
        cle_api=os.environ.get("ANTHROPIC_API_KEY", "").strip() or None,
        modele=os.environ.get("ASSISTANT_MODEL", "").strip() or MODELE_PAR_DEFAUT,
        limite_par_minute=_entier("ASSISTANT_LIMITE_PAR_MINUTE", Config.limite_par_minute),
        duree_action_s=_entier("ASSISTANT_DUREE_ACTION_S", Config.duree_action_s),
        pause_ia_s=_entier("ASSISTANT_PAUSE_IA_S", Config.pause_ia_s),
        delai_morceaux_ms=_entier("ASSISTANT_DELAI_MORCEAUX_MS", Config.delai_morceaux_ms),
    )
