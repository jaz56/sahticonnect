"""Confirmation obligatoire : une action n'est exécutée qu'après POST /actions/{id}/confirmer, par le même
utilisateur, dans les 5 minutes, une seule fois. Journal d'audit avec l'identifiant de corrélation."""

from __future__ import annotations

import json
import logging
from datetime import timedelta

import httpx

from . import monde
from .conftest import actions, entetes, outils_appeles, texte


def _proposer_rdv(dialogue) -> dict:
    evenements = dialogue("ahmed").dire("Je voudrais un rendez-vous avec le Dr Chaabane le 14/12 à 10h")
    proposees = actions(evenements)
    assert len(proposees) == 1
    return proposees[0]


def test_la_proposition_ne_modifie_rien(dialogue, gw):
    action = _proposer_rdv(dialogue)
    assert action["outil"] == "prendre_rdv"
    assert action["details"]["Créneau"] == "CRN-20261214-001-1000"
    assert action["details"]["Médecin"] == "Dr Mohamed Chaabane (MED-001)"
    assert action["expireLe"] == "2026-12-09T10:05:00+01:00"
    assert monde.requetes_modifiantes(gw) == []          # aucun POST /rendez-vous avant la confirmation


def test_confirmer_execute_une_seule_fois(client, dialogue, gw):
    action = _proposer_rdv(dialogue)
    reponse = client.post(f"/actions/{action['actionId']}/confirmer", headers=entetes("ahmed"))
    assert reponse.status_code == 200
    corps = reponse.json()
    assert corps["statut"] == "EXECUTEE"
    assert "RDV-2026-000099" in corps["message"]
    assert corps["appel"]["protocole"] == "REST" and corps["appel"]["service"] == "portail-patient"
    envoye = json.loads(gw.routes_monde["rdv_creer"].calls.last.request.content)
    assert envoye == {"identifiantPatient": "PAT-0001", "medecinId": "MED-001", "creneauId": "CRN-20261214-001-1000",
                      "type": "PRESENTIEL", "motif": "Rendez-vous pris avec l'assistant"}
    # usage unique
    encore = client.post(f"/actions/{action['actionId']}/confirmer", headers=entetes("ahmed"))
    assert encore.status_code == 409 and encore.json()["code"] == "ACTION_DEJA_TRAITEE"
    assert gw.routes_monde["rdv_creer"].call_count == 1


def test_action_d_un_autre_utilisateur_403(client, dialogue, gw):
    action = _proposer_rdv(dialogue)
    reponse = client.post(f"/actions/{action['actionId']}/confirmer", headers=entetes("leila"))
    assert reponse.status_code == 403 and reponse.json()["code"] == "ACCES_REFUSE"
    assert not gw.routes_monde["rdv_creer"].called
    # l'action reste utilisable par son propriétaire
    assert client.post(f"/actions/{action['actionId']}/confirmer", headers=entetes("ahmed")).json()["statut"] == "EXECUTEE"


def test_action_expiree_410(client, dialogue, gw, horloge):
    action = _proposer_rdv(dialogue)
    horloge.maintenant += timedelta(minutes=5, seconds=1)
    reponse = client.post(f"/actions/{action['actionId']}/confirmer", headers=entetes("ahmed"))
    assert reponse.status_code == 410 and reponse.json()["code"] == "ACTION_EXPIREE"
    assert not gw.routes_monde["rdv_creer"].called


def test_action_inconnue_404(client):
    reponse = client.post("/actions/00000000-0000-0000-0000-000000000000/confirmer", headers=entetes("ahmed"))
    assert reponse.status_code == 404 and reponse.json()["code"] == "ACTION_INTROUVABLE"


def test_annuler_n_appelle_aucun_service(client, dialogue, gw):
    action = _proposer_rdv(dialogue)
    appels_avant = len(gw.calls)
    reponse = client.post(f"/actions/{action['actionId']}/annuler", headers=entetes("ahmed"))
    assert reponse.json()["statut"] == "ANNULEE"
    assert len(gw.calls) == appels_avant
    apres = client.post(f"/actions/{action['actionId']}/confirmer", headers=entetes("ahmed"))
    assert apres.status_code == 409


def test_refus_du_service_donne_echec_et_consomme_l_action(client, dialogue, gw):
    action = _proposer_rdv(dialogue)
    gw.routes_monde["rdv_creer"].mock(return_value=httpx.Response(409, json={
        "horodatage": "2026-12-09T10:00:00+01:00", "statut": 409, "code": "CRENEAU_DEJA_RESERVE",
        "message": "Le créneau CRN-20261214-001-1000 n'est plus disponible"}))
    corps = client.post(f"/actions/{action['actionId']}/confirmer", headers=entetes("ahmed")).json()
    assert corps["statut"] == "ECHEC"
    assert corps["erreur"]["code"] == "CRENEAU_DEJA_RESERVE"
    assert corps["appel"]["succes"] is False and corps["appel"]["code"] == "CRENEAU_DEJA_RESERVE"


def test_un_oui_tape_n_execute_rien(dialogue, gw):
    d = dialogue("ahmed")
    d.dire("Je voudrais un rendez-vous avec le Dr Chaabane le 14/12 à 10h")
    evenements = d.dire("oui")
    assert "bouton « Confirmer »" in texte(evenements)
    assert monde.requetes_modifiantes(gw) == []


def test_journal_d_audit_avec_correlation(client, dialogue, caplog):
    caplog.set_level(logging.INFO, logger="assistant.audit")
    action = _proposer_rdv(dialogue)
    client.post(f"/actions/{action['actionId']}/confirmer", headers={**entetes("ahmed"), "X-Correlation-Id": "audit-1"})
    lignes = [json.loads(r.getMessage().removeprefix("AUDIT ")) for r in caplog.records if r.name == "assistant.audit"]
    proposee = next(l for l in lignes if l["evenement"] == "PROPOSEE")
    executee = next(l for l in lignes if l["evenement"] == "EXECUTEE")
    assert proposee["action"] == executee["action"] == action["actionId"]
    assert executee["correlationId"] == "audit-1"
    assert executee["utilisateur"] == "ahmed" and executee["outil"] == "prendre_rdv"
    assert all("jeton" not in json.dumps(l) and "Bearer" not in json.dumps(l) for l in lignes)


def test_relance_workflow_confirmee(client, dialogue, gw):
    d = dialogue("admin")
    assert outils_appeles(d.dire("Quels workflows sont en échec ?")) == ["workflows_en_echec"]
    action = actions(d.dire("Relance le premier"))[0]
    assert action["outil"] == "relancer_workflow" and action["details"]["Prise en charge"] == "WF-2026-000013"
    assert not gw.routes_monde["relancer"].called
    corps = client.post(f"/actions/{action['actionId']}/confirmer", headers=entetes("admin")).json()
    assert corps["statut"] == "EXECUTEE"
    assert gw.routes_monde["relancer"].calls.last.request.url.path == "/api/orchestrateur/workflows/WF-2026-000013/relancer"


def test_resolution_alerte_confirmee(client, dialogue, gw):
    action = actions(dialogue("dr.chaabane").dire("Résous l'alerte ALR-2026-000318, commentaire : patient rappelé"))[0]
    assert action["details"]["Commentaire"] == "patient rappelé"
    assert monde.requetes_modifiantes(gw) == []
    corps = client.post(f"/actions/{action['actionId']}/confirmer", headers=entetes("dr.chaabane")).json()
    assert corps["statut"] == "EXECUTEE" and corps["appel"]["protocole"] == "GraphQL"
    mutation = json.loads(gw.routes_monde["graphql"].calls.last.request.content)
    assert "resoudreAlerte" in mutation["query"]
    assert mutation["variables"] == {"id": "ALR-2026-000318", "c": "patient rappelé"}
