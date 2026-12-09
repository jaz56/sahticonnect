"""Sécurité : jeton vérifié par l'assistant (signature, issuer, audience, expiration, rôles), relais du MÊME jeton
vers la gateway, identifiant de corrélation propagé, conversation liée à l'utilisateur, limite de débit."""

from __future__ import annotations

import pytest

from assistant.config import Config

from .conftest import _AUTRE_CLE, entetes, jeton, lire_sse

MESSAGE = {"message": "Quels sont mes prochains rendez-vous ?"}


def test_sante_publique_et_mode_regles(client):
    reponse = client.get("/health")
    assert reponse.status_code == 200
    assert reponse.json() == {"statut": "UP", "mode": "REGLES", "iaConfiguree": False}


@pytest.mark.parametrize("en_tete, raison", [
    (None, "absent"),
    ("Basic YWRtaW46ZGVtbw==", "pas Bearer"),
    ("Bearer pas-un-jwt", "illisible"),
    (f"Bearer {jeton('ahmed', expire_dans=-60)}", "expiré"),
    (f"Bearer {jeton('ahmed', issuer='http://keycloak:8080/realms/sahticonnect')}", "issuer interne"),
    (f"Bearer {jeton('ahmed', audience='autre-api')}", "mauvaise audience"),
    (f"Bearer {jeton('ahmed', cle=_AUTRE_CLE)}", "signé par une autre clé"),
])
def test_jeton_refuse_401(client, gw, en_tete, raison):
    reponse = client.post("/conversations/messages", json=MESSAGE,
                          headers={"Authorization": en_tete} if en_tete else {})
    assert reponse.status_code == 401, raison
    assert reponse.json()["code"] == "NON_AUTHENTIFIE"
    assert reponse.headers["WWW-Authenticate"] == "Bearer"
    assert not gw.calls, "aucun service ne doit être appelé sans jeton valide"


def test_sans_role_sahticonnect_403(client):
    reponse = client.get("/suggestions", headers=entetes("x", roles=["offline_access"]))
    assert reponse.status_code == 403
    assert reponse.json()["code"] == "ACCES_REFUSE"


def test_patient_sans_patient_id_403(client):
    reponse = client.get("/suggestions", headers=entetes("x", roles=["PATIENT"], patient_id=None))
    assert reponse.status_code == 403


def test_relais_du_meme_jeton_et_de_la_correlation(client, gw):
    jeton_ahmed = jeton("ahmed")
    reponse = client.post("/conversations/messages", json=MESSAGE,
                          headers={"Authorization": f"Bearer {jeton_ahmed}", "X-Correlation-Id": "demo-oral-42"})
    assert reponse.status_code == 200
    assert reponse.headers["X-Correlation-Id"] == "demo-oral-42"
    assert gw.calls, "l'outil doit appeler la gateway"
    for appel in gw.calls:
        assert appel.request.headers["Authorization"] == f"Bearer {jeton_ahmed}"   # CE MÊME jeton
        assert appel.request.headers["X-Correlation-Id"] == "demo-oral-42"
        assert appel.request.url.host == "gateway.test"                          # jamais un service en direct


def test_correlation_generee_si_absente_ou_invalide(client):
    reponse = client.get("/health", headers={"X-Correlation-Id": "invalide\r\nInjection: oui"})
    assert reponse.headers["X-Correlation-Id"] != "invalide\r\nInjection: oui"
    assert len(reponse.headers["X-Correlation-Id"]) == 36   # UUID


def test_le_patient_est_toujours_celui_du_jeton(dialogue, gw):
    # leila écrit l'identifiant d'ahmed : l'assistant interroge quand même SON dossier (PAT-0002)
    dialogue("leila").dire("Quels sont les prochains rendez-vous de PAT-0001 ?")
    appel = gw.routes_monde["rdv_liste"].calls.last.request
    assert appel.url.params["patientId"] == "PAT-0002"


def test_conversation_d_un_autre_utilisateur_404(client):
    premiere = lire_sse(client.post("/conversations/messages", json=MESSAGE, headers=entetes("ahmed")))
    conversation = premiere[0][1]["conversationId"]
    reponse = client.post("/conversations/messages", json={**MESSAGE, "conversationId": conversation},
                          headers=entetes("leila"))
    assert reponse.status_code == 404
    assert reponse.json()["code"] == "CONVERSATION_INTROUVABLE"


def test_requete_invalide_400_au_format_erreur(client):
    reponse = client.post("/conversations/messages", json={"message": "   "}, headers=entetes("ahmed"))
    assert reponse.status_code == 400
    corps = reponse.json()
    assert corps["code"] == "REQUETE_INVALIDE"
    assert corps["details"][0]["champ"] == "message"


def test_limite_de_debit_par_utilisateur(fabrique):
    client = fabrique(config=Config(gateway_url="http://gateway.test", delai_morceaux_ms=0, limite_par_minute=2))
    for _ in range(2):
        assert client.post("/conversations/messages", json={"message": "merci"}, headers=entetes("ahmed")).status_code == 200
    refus = client.post("/conversations/messages", json={"message": "merci"}, headers=entetes("ahmed"))
    assert refus.status_code == 429
    assert refus.json()["code"] == "TROP_DE_REQUETES"
    assert int(refus.headers["Retry-After"]) >= 1
    # la limite est PAR utilisateur : leila n'est pas bloquée
    assert client.post("/conversations/messages", json={"message": "merci"}, headers=entetes("leila")).status_code == 200


def test_la_cle_api_n_apparait_pas_dans_la_config():
    assert "sk-ant" not in repr(Config(cle_api="sk-ant-secret"))
