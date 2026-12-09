"""Vérification des jetons Keycloak, par l'assistant lui-même (défense en profondeur : il ne se fie pas à la gateway).

Même règle que la gateway : signature RS256 vérifiée avec les clés publiques du realm (JWKS, lues à l'adresse
INTERNE de Keycloak et mises en cache), issuer PUBLIC exigé (http://localhost:8180/realms/sahticonnect), audience
``sahticonnect-gateway``, expiration. Rôles lus dans ``realm_access.roles``, patient dans le claim ``patient_id``.

Le jeton vérifié est gardé (``Utilisateur.jeton``) pour rappeler la gateway avec CE MÊME jeton : l'assistant n'a
jamais plus de droits que l'utilisateur.
"""

from __future__ import annotations

import asyncio
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any

import jwt

from ..erreurs import ErreurApi

PATIENT, MEDECIN, ADMIN = "PATIENT", "MEDECIN", "ADMIN"
ROLES_CONNUS = (ADMIN, MEDECIN, PATIENT)  # du plus large au plus restreint


@dataclass(frozen=True)
class Utilisateur:
    sujet: str
    login: str
    roles: frozenset[str]
    patient_id: str | None = None
    nom: str = ""
    jeton: str = field(default="", repr=False)

    @property
    def role_principal(self) -> str:
        return next(r for r in ROLES_CONNUS if r in self.roles)

    @property
    def est_patient_seulement(self) -> bool:
        """Un PATIENT « pur » (sans rôle MEDECIN ni ADMIN) est limité à ses propres données."""
        return PATIENT in self.roles and MEDECIN not in self.roles and ADMIN not in self.roles


def non_authentifie(message: str) -> ErreurApi:
    return ErreurApi(401, "NON_AUTHENTIFIE", message, {"WWW-Authenticate": "Bearer"})


class VerificateurJetons:
    """``cle_pour`` : fonction jeton → clé publique (tests) ; par défaut, client JWKS avec cache des clés."""

    def __init__(self, issuer: str, audience: str, jwks_url: str | None = None,
                 cle_pour: Callable[[str], Any] | None = None) -> None:
        self._issuer = issuer
        self._audience = audience
        if cle_pour is None:
            client = jwt.PyJWKClient(jwks_url, cache_keys=True, lifespan=300, timeout=5)
            cle_pour = lambda jeton: client.get_signing_key_from_jwt(jeton).key  # noqa: E731
        self._cle_pour = cle_pour

    async def verifier(self, entete_authorization: str | None) -> Utilisateur:
        if not entete_authorization or not entete_authorization.lower().startswith("bearer "):
            raise non_authentifie("Jeton absent : en-tête Authorization: Bearer … obligatoire")
        jeton = entete_authorization[7:].strip()
        try:
            # lecture du JWKS (réseau, synchrone) hors de la boucle d'événements ; clés en cache ensuite
            cle = await asyncio.to_thread(self._cle_pour, jeton)
            claims = jwt.decode(jeton, cle, algorithms=["RS256"], audience=self._audience, issuer=self._issuer,
                                options={"require": ["exp", "iss", "sub"]}, leeway=5)
        except jwt.ExpiredSignatureError:
            raise non_authentifie("Jeton expiré") from None
        except (jwt.PyJWTError, ValueError) as e:
            raise non_authentifie(f"Jeton invalide : {type(e).__name__}") from None

        roles = frozenset(r for r in (claims.get("realm_access") or {}).get("roles", []) if r in ROLES_CONNUS)
        if not roles:
            raise ErreurApi(403, "ACCES_REFUSE", "Aucun rôle SahtiConnect (PATIENT, MEDECIN ou ADMIN) dans le jeton")
        utilisateur = Utilisateur(
            sujet=claims["sub"],
            login=claims.get("preferred_username") or claims["sub"],
            roles=roles,
            patient_id=claims.get("patient_id"),
            nom=claims.get("name") or claims.get("preferred_username") or "",
            jeton=jeton,
        )
        if utilisateur.est_patient_seulement and not utilisateur.patient_id:
            raise ErreurApi(403, "ACCES_REFUSE", "Jeton PATIENT sans patient_id : accès impossible aux données patient")
        return utilisateur
