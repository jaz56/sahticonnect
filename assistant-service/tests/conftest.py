"""Fixtures : jetons signés par une clé RSA de test, horloge réglable, gateway simulée, client HTTP de l'application."""

from __future__ import annotations

import json
import time
import uuid
from datetime import datetime

import jwt
import pytest
import respx
from cryptography.hazmat.primitives.asymmetric import rsa
from fastapi.testclient import TestClient

from assistant.config import FUSEAU, Config
from assistant.main import creer_app
from assistant.securite.jetons import VerificateurJetons

from . import monde

ISSUER = "http://localhost:8180/realms/sahticonnect"
AUDIENCE = "sahticonnect-gateway"
_CLE = rsa.generate_private_key(public_exponent=65537, key_size=2048)
_AUTRE_CLE = rsa.generate_private_key(public_exponent=65537, key_size=2048)

COMPTES = {
    "ahmed": (["PATIENT"], "PAT-0001"),
    "leila": (["PATIENT"], "PAT-0002"),
    "dr.chaabane": (["MEDECIN"], None),
    "admin": (["ADMIN"], None),
}


def jeton(login: str, roles: list[str] | None = None, patient_id: str | None = None, *, expire_dans: int = 300,
          issuer: str = ISSUER, audience: str = AUDIENCE, cle=None) -> str:
    if roles is None:
        roles, patient_id = COMPTES[login]
    claims = {"sub": f"sub-{login}", "preferred_username": login, "iss": issuer, "aud": [audience, "account"],
              "exp": int(time.time()) + expire_dans, "iat": int(time.time()), "jti": str(uuid.uuid4()),
              "realm_access": {"roles": [*roles, "offline_access"]}}
    if patient_id:
        claims["patient_id"] = patient_id
    return jwt.encode(claims, cle or _CLE, algorithm="RS256")


def entetes(login: str, **kwargs) -> dict[str, str]:
    return {"Authorization": f"Bearer {jeton(login, **kwargs)}"}


class Horloge:
    """Horloge réglable : mercredi 09/12/2026 à 10:00 (Africa/Tunis)."""

    def __init__(self) -> None:
        self.maintenant = datetime(2026, 12, 9, 10, 0, tzinfo=FUSEAU)

    def __call__(self) -> datetime:
        return self.maintenant


def lire_sse(reponse) -> list[tuple[str, dict]]:
    evenements, nom = [], None
    for ligne in reponse.text.splitlines():
        if ligne.startswith("event: "):
            nom = ligne[7:]
        elif ligne.startswith("data: "):
            evenements.append((nom, json.loads(ligne[6:])))
    return evenements


def texte(evenements: list[tuple[str, dict]]) -> str:
    return "".join(d["texte"] for n, d in evenements if n == "texte")


def outils_appeles(evenements: list[tuple[str, dict]]) -> list[str]:
    return [d["outil"] for n, d in evenements if n == "outil_appele"]


def actions(evenements: list[tuple[str, dict]]) -> list[dict]:
    return [d for n, d in evenements if n == "action_proposee"]


@pytest.fixture
def horloge() -> Horloge:
    return Horloge()


@pytest.fixture
def config() -> Config:
    return Config(gateway_url=monde.GATEWAY, delai_morceaux_ms=0, limite_par_minute=1000)


@pytest.fixture
def verificateur() -> VerificateurJetons:
    publique = _CLE.public_key()
    return VerificateurJetons(ISSUER, AUDIENCE, cle_pour=lambda _jeton: publique)


@pytest.fixture
def gw():
    with respx.mock(base_url=monde.GATEWAY, assert_all_called=False, assert_all_mocked=True) as routeur:
        routeur.routes_monde = monde.installer(routeur)
        yield routeur


@pytest.fixture
def fabrique(config, verificateur, horloge, gw):
    """Construit un client de l'application (options : config, client_ia)."""
    clients = []

    def construire(**options) -> TestClient:
        app = creer_app(options.pop("config", config), verificateur=verificateur, horloge=horloge, **options)
        client = TestClient(app)
        client.__enter__()
        clients.append(client)
        return client

    yield construire
    for c in clients:
        c.__exit__(None, None, None)


@pytest.fixture
def client(fabrique) -> TestClient:
    return fabrique()


class Dialogue:
    """Envoie des messages dans une même conversation, pour un compte donné."""

    def __init__(self, client: TestClient, login: str) -> None:
        self.client, self.login, self.conversation = client, login, None

    def dire(self, message: str) -> list[tuple[str, dict]]:
        corps = {"message": message}
        if self.conversation:
            corps["conversationId"] = self.conversation
        reponse = self.client.post("/conversations/messages", json=corps, headers=entetes(self.login))
        assert reponse.status_code == 200, reponse.text
        evenements = lire_sse(reponse)
        self.conversation = evenements[0][1]["conversationId"]
        return evenements


@pytest.fixture
def dialogue(client):
    return lambda login: Dialogue(client, login)
