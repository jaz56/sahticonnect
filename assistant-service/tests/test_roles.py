"""Filtrage par rôle : un patient ne voit même pas les outils médecin ou admin (ni en mode règles, ni en mode IA)."""

from __future__ import annotations

import pytest

from assistant.securite.jetons import Utilisateur

from .conftest import entetes

PATIENT = {"mes_prochains_rdv", "creneaux_disponibles", "prendre_rdv", "annuler_rdv", "mes_ordonnances_actives",
           "suivi_ambulance"}
MEDECIN = {"resume_patient", "patients_a_risque", "alertes_non_resolues", "resoudre_alerte"}
ADMIN = {"workflows_en_echec", "detail_workflow", "relancer_workflow", "verifier_droits_cnam", "comparer_garanties",
         "historique_cnam"}


def _u(*roles: str, patient_id: str | None = None) -> Utilisateur:
    return Utilisateur(sujet="s", login="l", roles=frozenset(roles), patient_id=patient_id, jeton="j")


@pytest.mark.parametrize("roles, attendus", [
    (("PATIENT",), PATIENT), (("MEDECIN",), MEDECIN), (("ADMIN",), ADMIN), (("MEDECIN", "ADMIN"), MEDECIN | ADMIN),
])
def test_outils_visibles_selon_le_role(client, roles, attendus):
    executeur = client.app.state.executeur
    assert {o.nom for o in executeur.outils_pour(_u(*roles, patient_id="PAT-0001"))} == attendus


def test_protocoles_par_role(client):
    executeur = client.app.state.executeur
    assert {o.protocole for o in executeur.outils_pour(_u("PATIENT", patient_id="PAT-0001"))} == {"REST"}
    assert {o.protocole for o in executeur.outils_pour(_u("MEDECIN"))} == {"GraphQL"}
    assert {o.protocole for o in executeur.outils_pour(_u("ADMIN"))} == {"REST", "SOAP"}


async def test_un_patient_ne_peut_pas_appeler_un_outil_admin(client, gw):
    executeur = client.app.state.executeur
    r = await executeur.appeler(_u("PATIENT", patient_id="PAT-0001"), "relancer_workflow", {"workflowId": "WF-2026-000013"})
    assert not r.ok and r.erreur["code"] == "OUTIL_NON_AUTORISE"
    assert r.appel is None and not gw.calls


async def test_un_medecin_ne_peut_pas_appeler_un_outil_soap(client, gw):
    r = await client.app.state.executeur.appeler(_u("MEDECIN"), "historique_cnam", {"patientId": "PAT-0001"})
    assert r.erreur["code"] == "OUTIL_NON_AUTORISE" and not gw.calls


async def test_outil_inconnu_refuse(client, gw):
    r = await client.app.state.executeur.appeler(_u("ADMIN"), "supprimer_tout", {})
    assert r.erreur["code"] == "OUTIL_NON_AUTORISE" and not gw.calls


def test_definitions_ia_limitees_au_role(fabrique):
    from .test_ia import FauxClient
    client = fabrique(client_ia=FauxClient([]))
    ia = client.app.state.assistant._ia
    noms = {d["name"] for d in ia.definitions_outils(_u("PATIENT", patient_id="PAT-0001"))}
    assert noms == PATIENT
    assert all(d["input_schema"]["type"] == "object" for d in ia.definitions_outils(_u("ADMIN")))


@pytest.mark.parametrize("login, role, premiere", [
    ("ahmed", "PATIENT", "Quels sont mes prochains rendez-vous ?"),
    ("dr.chaabane", "MEDECIN", "Quels patients sont à risque ?"),
    ("admin", "ADMIN", "Quelles prises en charge sont en échec ?"),
])
def test_suggestions_selon_le_role(client, login, role, premiere):
    corps = client.get("/suggestions", headers=entetes(login)).json()
    assert corps["role"] == role and corps["mode"] == "REGLES"
    assert corps["suggestions"][0] == premiere


def test_le_mode_regles_d_un_patient_ignore_les_demandes_admin(dialogue, gw):
    evenements = dialogue("ahmed").dire("Relance le workflow WF-2026-000013")
    assert not [e for e in evenements if e[0] in ("outil_appele", "action_proposee")]
    assert not gw.routes_monde["relancer"].called and not gw.routes_monde["workflow"].called
