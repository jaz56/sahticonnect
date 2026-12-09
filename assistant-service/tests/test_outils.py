"""Chaque outil fait un appel réel à la gateway (simulée avec respx) : chemin, paramètres, protocole, résumé."""

from __future__ import annotations

import json

import httpx
import pytest

from assistant.securite.jetons import Utilisateur

from . import monde

AHMED = Utilisateur("sub-ahmed", "ahmed", frozenset({"PATIENT"}), "PAT-0001", jeton="jeton-ahmed")
MEDECIN = Utilisateur("sub-dr", "dr.chaabane", frozenset({"MEDECIN"}), jeton="jeton-dr")
ADMIN = Utilisateur("sub-admin", "admin", frozenset({"ADMIN"}), jeton="jeton-admin")


@pytest.fixture
def executeur(client):
    return client.app.state.executeur


async def appeler(executeur, utilisateur, nom, parametres=None):
    r = await executeur.appeler(utilisateur, nom, parametres or {})
    return r, (executeur.outil(utilisateur, nom).resumer(r.donnees, r.parametres) if r.ok and r.action is None else None)


def _soap_envoye(gw, rang=-1) -> str:
    return gw.routes_monde["soap"].calls[rang].request.content.decode("utf-8")


# ------------------------------------------------------------------ PATIENT (REST)
async def test_mes_prochains_rdv(executeur, gw):
    r, texte = await appeler(executeur, AHMED, "mes_prochains_rdv")
    assert r.appel == {"outil": "mes_prochains_rdv", "service": "portail-patient", "protocole": "REST",
                       "duree_ms": r.appel["duree_ms"], "succes": True}
    requete = gw.routes_monde["rdv_liste"].calls.last.request
    assert dict(requete.url.params) == {"patientId": "PAT-0001", "statut": "CONFIRME"}
    assert requete.headers["Authorization"] == "Bearer jeton-ahmed"
    assert [x["id"] for x in r.donnees["rendezVous"]] == ["RDV-2026-000042"]   # le RDV passé est écarté
    assert "vendredi 11/12/2026 à 09:00, Dr Mohamed Chaabane" in texte


async def test_creneaux_du_medecin_traitant_demain(executeur, gw):
    r, texte = await appeler(executeur, AHMED, "creneaux_disponibles")
    params = dict(gw.routes_monde["creneaux"].calls.last.request.url.params)
    assert params == {"medecinId": "MED-001", "date": "2026-12-10", "disponibles": "true"}
    assert all(c["type"] != "URGENCE" for c in r.donnees["creneaux"])
    assert "jeudi 10/12/2026 avec Dr Mohamed Chaabane" in texte and "[CRN-20261210-001-0900]" in texte


async def test_creneaux_par_nom_de_medecin_et_type(executeur, gw):
    r, _ = await appeler(executeur, AHMED, "creneaux_disponibles",
                         {"medecin": "Haddad", "date": "2026-12-12", "type": "TELECONSULTATION"})
    params = dict(gw.routes_monde["creneaux"].calls.last.request.url.params)
    assert params["medecinId"] == "MED-002" and params["type"] == "TELECONSULTATION"
    assert {c["type"] for c in r.donnees["creneaux"]} == {"TELECONSULTATION"}


async def test_creneaux_medecin_inconnu(executeur):
    r, _ = await appeler(executeur, AHMED, "creneaux_disponibles", {"medecin": "Dupont"})
    assert r.erreur["code"] == "MEDECIN_INTROUVABLE" and "Chaabane" in r.erreur["message"]


async def test_prendre_rdv_verifie_le_creneau(executeur, gw):
    r, _ = await appeler(executeur, AHMED, "prendre_rdv", {"creneauId": "CRN-20261214-001-1000"})
    assert r.action is not None and r.action.parametres["medecinId"] == "MED-001"
    assert r.action.parametres["type"] == "PRESENTIEL"
    assert not gw.routes_monde["rdv_creer"].called


async def test_prendre_rdv_creneau_urgence_refuse(executeur, gw):
    r, _ = await appeler(executeur, AHMED, "prendre_rdv", {"creneauId": "CRN-20261214-001-0015"})
    assert r.erreur["code"] == "CRENEAU_INDISPONIBLE" and r.action is None


async def test_prendre_rdv_identifiant_mal_forme(executeur, gw):
    r, _ = await appeler(executeur, AHMED, "prendre_rdv", {"creneauId": "CRN-demain"})
    assert r.erreur["code"] == "PARAMETRES_INVALIDES" and not gw.calls


async def test_annuler_rdv_lit_le_rendez_vous(executeur, gw):
    r, _ = await appeler(executeur, AHMED, "annuler_rdv", {"rendezVousId": "RDV-2026-000042"})
    assert r.action.details["Date"] == "vendredi 11/12/2026 à 09:00"
    assert not gw.routes_monde["rdv_annuler"].called


async def test_annuler_rdv_d_un_autre_patient_refuse_par_le_portail(executeur, gw):
    gw.routes_monde["rdv_un"].mock(return_value=httpx.Response(403, json={
        "horodatage": "2026-12-09T10:00:00+01:00", "statut": 403, "code": "ACCES_REFUSE",
        "message": "Le patient PAT-0001 n'a pas accès aux données de PAT-0002"}))
    r, _ = await appeler(executeur, AHMED, "annuler_rdv", {"rendezVousId": "RDV-2026-000050"})
    assert r.erreur["code"] == "ACCES_REFUSE" and r.action is None
    assert r.appel["succes"] is False and r.appel["code"] == "ACCES_REFUSE"


async def test_mes_ordonnances_actives(executeur, gw):
    r, texte = await appeler(executeur, AHMED, "mes_ordonnances_actives")
    requete = gw.routes_monde["ordonnances"].calls.last.request
    assert requete.url.path == "/api/portail/patients/PAT-0001/ordonnances" and requete.url.params["actives"] == "true"
    assert "Furosémide 40 mg : 1 comprimé le matin" in texte and "02/02/2027" in texte


async def test_suivi_ambulance(executeur):
    r, texte = await appeler(executeur, AHMED, "suivi_ambulance", {"missionId": "AMB-2026-000007"})
    assert texte == ("Mission AMB-2026-000007 : ambulance en route, véhicule SAMU-TN-01, arrivée estimée dans 12 min, "
                     "destination Hôpital Charles Nicolle.")


async def test_suivi_ambulance_missionEnCoursParDefaut(executeur, gw):
    r, texte = await appeler(executeur, AHMED, "suivi_ambulance")
    requete = gw.routes_monde["ambulances"].calls.last.request
    assert requete.url.path == "/api/portail/urgences/ambulances"
    assert requete.url.params["patientId"] == "PAT-0001" and requete.url.params["enCours"] == "true"
    assert texte.startswith("Mission AMB-2026-000007 : ambulance en route")


async def test_suivi_ambulance_aucuneMissionEnCours(executeur, gw):
    gw.routes_monde["ambulances"].mock(return_value=httpx.Response(200, json=[]))
    r, texte = await appeler(executeur, AHMED, "suivi_ambulance", {})
    assert texte == "Vous n'avez aucune mission d'ambulance en cours."


async def test_service_indisponible_signale(executeur, gw):
    gw.routes_monde["ordonnances"].mock(return_value=httpx.Response(503, json={
        "horodatage": "2026-12-09T10:00:00+01:00", "statut": 503, "code": "SERVICE_INDISPONIBLE",
        "message": "Service portail-patient indisponible : aucune réponse", "service": "portail-patient"}))
    r, _ = await appeler(executeur, AHMED, "mes_ordonnances_actives")
    assert r.erreur["code"] == "SERVICE_INDISPONIBLE" and r.appel["succes"] is False


async def test_gateway_injoignable(executeur, gw):
    gw.routes_monde["rdv_liste"].mock(side_effect=httpx.ConnectError("refusé"))
    r, _ = await appeler(executeur, AHMED, "mes_prochains_rdv")
    assert r.erreur["code"] == "SERVICE_INDISPONIBLE"


# ------------------------------------------------------------------ MEDECIN (GraphQL)
async def test_resume_patient(executeur, gw):
    r, texte = await appeler(executeur, MEDECIN, "resume_patient", {"patient": "PAT-0001"})
    corps = json.loads(gw.routes_monde["graphql"].calls.last.request.content)
    assert corps["variables"] == {"id": "PAT-0001"} and "constantes(limite: 30)" in corps["query"]
    assert r.appel["protocole"] == "GraphQL" and r.appel["service"] == "dashboard-medical"
    assert len(r.donnees["patient"]["constantes"]) == 2      # dernière mesure de chaque type
    assert "Fréquence cardiaque : 142 bpm (niveau CRITIQUE)" in texte   # niveau de la télémétrie, tel quel
    assert "Alertes non résolues : 1." in texte and "ALR-2026-000318" in texte
    assert "Couverture CNAM : ouverte, 100 %." in texte


async def test_resume_patient_par_nom(executeur, gw):
    r, _ = await appeler(executeur, MEDECIN, "resume_patient", {"patient": "Leila Trabelsi"})
    assert r.donnees["patient"]["id"] == "PAT-0002"


async def test_resume_patient_reponse_partielle(executeur, gw):
    patient = {**monde.PATIENTS_GQL[0], "constantes": None, "couvert": None, "tauxRemboursement": None}
    gw.routes_monde["graphql"].mock(return_value=httpx.Response(200, json={
        "data": {"patient": patient}, "errors": [
            {"message": "telemetrie indisponible", "extensions": {"code": "SERVICE_INDISPONIBLE", "service": "telemetrie"}},
            {"message": "cnam indisponible", "extensions": {"code": "SERVICE_INDISPONIBLE", "service": "dossier-cnam"}}]}))
    r, texte = await appeler(executeur, MEDECIN, "resume_patient", {"patient": "PAT-0001"})
    assert r.ok and r.donnees["indisponibles"] == ["dossier-cnam", "telemetrie"]
    assert "Données indisponibles : service dossier-cnam, telemetrie injoignable" in texte
    assert "Couverture CNAM" not in texte and "Dernières constantes" not in texte   # rien d'inventé


async def test_resume_patient_inconnu(executeur):
    r, _ = await appeler(executeur, MEDECIN, "resume_patient", {"patient": "PAT-0099"})
    assert r.erreur["code"] == "PATIENT_INTROUVABLE"


async def test_patients_a_risque(executeur):
    r, texte = await appeler(executeur, MEDECIN, "patients_a_risque")
    assert [p["id"] for p in r.donnees["patients"]] == ["PAT-0001", "PAT-0002"]
    assert texte.splitlines()[1].startswith("- CRITIQUE : Ahmed Ben Salah (PAT-0001)")
    r, _ = await appeler(executeur, MEDECIN, "patients_a_risque", {"niveauMinimum": "CRITIQUE"})
    assert [p["id"] for p in r.donnees["patients"]] == ["PAT-0001"]


async def test_alertes_non_resolues(executeur, gw):
    r, texte = await appeler(executeur, MEDECIN, "alertes_non_resolues")
    assert [a["id"] for a in r.donnees["alertes"]] == ["ALR-2026-000318", "ALR-2026-000317"]
    assert "nouvelles: alertes(statut: NOUVELLE)" in json.loads(gw.routes_monde["graphql"].calls.last.request.content)["query"]
    r, _ = await appeler(executeur, MEDECIN, "alertes_non_resolues", {"patient": "PAT-0002"})
    assert [a["id"] for a in r.donnees["alertes"]] == ["ALR-2026-000317"]


async def test_resoudre_alerte_deja_resolue(executeur):
    r, _ = await appeler(executeur, MEDECIN, "resoudre_alerte", {"alerteId": "ALR-2026-000300"})
    assert r.erreur["code"] == "ALERTE_DEJA_RESOLUE" and r.action is None


async def test_graphql_acces_refuse_par_la_gateway(executeur, gw):
    gw.routes_monde["graphql"].mock(return_value=httpx.Response(403, json={
        "horodatage": "2026-12-09T10:00:00+01:00", "statut": 403, "code": "ACCES_REFUSE", "message": "Accès refusé"}))
    r, _ = await appeler(executeur, MEDECIN, "patients_a_risque")
    assert r.erreur["code"] == "ACCES_REFUSE"


# ------------------------------------------------------------------ ADMIN (REST + SOAP)
async def test_workflows_en_echec(executeur, gw):
    r, texte = await appeler(executeur, ADMIN, "workflows_en_echec")
    assert gw.routes_monde["workflows"].calls.last.request.url.params["etat"] == "ECHEC"
    assert r.appel["service"] == "orchestrateur" and r.appel["protocole"] == "REST"
    # langage clair : niveau et étape en libellés, motif reformulé (ni exception ni nom de service)
    assert "WF-2026-000013 (PAT-0003, alerte élevée" in texte and "« Intervention déclenchée »" in texte
    assert "le service des rendez-vous est momentanément indisponible" in texte
    assert "Connection refused" not in texte and "portail" not in texte


async def test_detail_workflow(executeur):
    r, texte = await appeler(executeur, ADMIN, "detail_workflow", {"workflowId": "WF-2026-000013"})
    assert "en échec à l'étape « Intervention déclenchée »" in texte
    assert "- Intervention déclenchée : en échec, le service des rendez-vous est momentanément indisponible" in texte
    assert "INTERVENTION_DECLENCHEE" not in texte and " ms" not in texte


async def test_relancer_workflow_non_relancable(executeur, gw):
    r, _ = await appeler(executeur, ADMIN, "relancer_workflow", {"workflowId": "WF-2026-000012"})
    assert r.erreur["code"] == "WORKFLOW_NON_RELANCABLE" and not gw.routes_monde["relancer"].called


async def test_verifier_droits_cnam_deux_appels_soap(executeur, gw):
    r, texte = await appeler(executeur, ADMIN, "verifier_droits_cnam", {"patientId": "PAT-0002"})
    assert gw.routes_monde["soap"].call_count == 2 and r.appel["protocole"] == "SOAP"
    premiere, seconde = _soap_envoye(gw, 0), _soap_envoye(gw, 1)
    assert "<cnam:consulterHistoriqueRequest><cnam:identifiantPatient>PAT-0002" in premiere
    assert "<cnam:codeVignetteCNAM>VG-2026-000002</cnam:codeVignetteCNAM>" in seconde   # vignette lue d'abord
    assert "<cnam:acte><cnam:lettreCle>C</cnam:lettreCle><cnam:coefficient>1</cnam:coefficient></cnam:acte>" in seconde
    assert gw.routes_monde["soap"].calls.last.request.headers["Content-Type"] == "text/xml; charset=utf-8"
    assert "NON couvert, taux 0 % (Vignette expirée)" in texte and "part patient 45,000 DT" in texte


async def test_comparer_garanties(executeur, gw):
    r, texte = await appeler(executeur, ADMIN, "comparer_garanties", {"patientId": "PAT-0003", "lettreCle": "K",
                                                                       "coefficient": 20})
    envoye = _soap_envoye(gw)
    assert "<cnam:priseEnChargeA><cnam:libelle>Filière publique</cnam:libelle><cnam:filiere>PUBLIQUE" in envoye
    assert "<cnam:filiere>PRIVEE</cnam:filiere><cnam:actes><cnam:lettreCle>K</cnam:lettreCle><cnam:coefficient>20" in envoye
    assert "Différence de part patient : 18,000 DT" in texte


async def test_historique_cnam_periode(executeur, gw):
    r, texte = await appeler(executeur, ADMIN, "historique_cnam", {"patientId": "PAT-0001", "dateDebut": "2026-01-01",
                                                                    "dateFin": "2026-12-31"})
    envoye = _soap_envoye(gw)
    assert "<cnam:dateDebut>2026-01-01</cnam:dateDebut><cnam:dateFin>2026-12-31</cnam:dateFin>" in envoye
    assert [e["date"] for e in r.donnees["entrees"]] == ["2026-12-01", "2026-11-02"]
    assert "(V 1, K 30)" in texte and "[FS-2026-000003]" in texte


async def test_soap_fault_metier(executeur):
    r, _ = await appeler(executeur, ADMIN, "historique_cnam", {"patientId": "PAT-0009"})
    assert r.erreur == {"code": "PATIENT_INCONNU", "message": "Aucun assuré PAT-0009"}


async def test_soap_fault_de_la_gateway(executeur, gw):
    gw.routes_monde["soap"].mock(return_value=monde.fault("SERVICE_INDISPONIBLE", "Service dossier-cnam indisponible",
                                                         faultcode="Server"))
    r, _ = await appeler(executeur, ADMIN, "comparer_garanties", {"patientId": "PAT-0003"})
    assert r.erreur["code"] == "SERVICE_INDISPONIBLE"


async def test_valeurs_echappees_dans_l_enveloppe():
    from assistant.clients import soap
    assert soap.element("libelle", "A & B <C>") == "<cnam:libelle>A &amp; B &lt;C&gt;</cnam:libelle>"
