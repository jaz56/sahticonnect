"""Gateway simulée (respx) : réponses des services conformes à leurs contrats (portail, orchestrateur, GraphQL, SOAP).

Chaque route enregistre les requêtes reçues ; les tests vérifient les appels réels (chemin, paramètres, jeton,
identifiant de corrélation) et surtout l'ABSENCE d'appel de modification tant qu'une action n'est pas confirmée.
"""

from __future__ import annotations

import json
import re
from datetime import date, datetime, timedelta

import httpx
import respx

GATEWAY = "http://gateway.test"
TZ = "+01:00"

MEDECINS = [
    {"id": "MED-001", "nom": "Chaabane", "prenom": "Mohamed", "specialite": "Cardiologie", "teleconsultation": True},
    {"id": "MED-002", "nom": "Haddad", "prenom": "Ines", "specialite": "Médecine générale", "teleconsultation": True},
    {"id": "MED-003", "nom": "Kallel", "prenom": "Sami", "specialite": "Pneumologie", "teleconsultation": False},
]
TRAITANTS = {"PAT-0001": "MED-001", "PAT-0002": "MED-002", "PAT-0003": "MED-003", "PAT-0004": "MED-002", "PAT-0005": "MED-002"}

RDV_AHMED = {"id": "RDV-2026-000042", "identifiantPatient": "PAT-0001", "medecinId": "MED-001",
             "creneauId": "CRN-20261211-001-0900", "debut": f"2026-12-11T09:00:00{TZ}", "fin": f"2026-12-11T09:30:00{TZ}",
             "type": "PRESENTIEL", "statut": "CONFIRME", "motif": "Contrôle trimestriel"}
RDV_PASSE = {**RDV_AHMED, "id": "RDV-2026-000007", "debut": f"2026-11-02T09:00:00{TZ}", "fin": f"2026-11-02T09:30:00{TZ}"}

ORDONNANCE = {"id": "ORD-2026-000014", "identifiantPatient": "PAT-0001", "medecinId": "MED-001",
              "medecinNom": "Dr Mohamed Chaabane", "dateEmission": "2026-11-02", "dateFinValidite": "2027-02-02",
              "renouvelable": True, "lignes": [{"medicament": "Furosémide 40 mg", "posologie": "1 comprimé le matin"},
                                               {"medicament": "Bisoprolol 5 mg", "posologie": "1 comprimé par jour"}]}
MISSION = {"id": "AMB-2026-000007", "identifiantPatient": "PAT-0001", "statut": "DEPECHEE", "vehicule": "SAMU-TN-01",
           "etablissementDestination": "Hôpital Charles Nicolle", "delaiEstimeMinutes": 12,
           "dateDemande": f"2026-12-09T09:48:00{TZ}"}

WF_ECHEC = {"id": "WF-2026-000013", "alerteId": "ALR-2026-000319", "patientId": "PAT-0003", "niveau": "ELEVEE",
            "etat": "ECHEC", "etapeEnEchec": "INTERVENTION_DECLENCHEE", "enCours": False,
            "dateCreation": f"2026-12-09T09:02:11{TZ}", "etapes": [
                {"nom": "ALERTE_RECUE", "statut": "OK", "horodatage": f"2026-12-09T09:02:11{TZ}", "dureeMs": 70, "tentative": 1},
                {"nom": "INTERVENTION_DECLENCHEE", "statut": "ECHEC", "horodatage": f"2026-12-09T09:02:14{TZ}",
                 "dureeMs": 3020, "tentative": 1, "message": "Service portail-patient indisponible : Connection refused"}]}
WF_FACTURE = {**WF_ECHEC, "id": "WF-2026-000012", "etat": "FACTUREE", "etapeEnEchec": None}


def alerte(id_: str, patient: str, niveau: str, statut: str, heure: str = "09:00") -> dict:
    return {"id": id_, "patientId": patient, "niveau": niveau, "statut": statut, "typeConstante": "FREQUENCE_CARDIAQUE",
            "valeur": 142 if niveau == "CRITIQUE" else 118, "seuilFranchi": "FC > 130" if niveau == "CRITIQUE" else "FC ≥ 110",
            "message": None, "horodatage": f"2026-12-09T{heure}:00{TZ}"}


PATIENTS_GQL = [
    {"id": "PAT-0001", "nom": "Ben Salah", "prenom": "Ahmed", "age": 68, "pathologie": "Insuffisance cardiaque",
     "service": "Cardiologie", "niveauRisque": "CRITIQUE", "medecinReferent": "Dr Mohamed Chaabane",
     "couvert": True, "tauxRemboursement": 100,
     "constantes": [{"type": "FREQUENCE_CARDIAQUE", "valeur": 142, "unite": "bpm", "horodatage": f"2026-12-09T09:00:00{TZ}", "niveau": "CRITIQUE"},
                    {"type": "SPO2", "valeur": 97, "unite": "%", "horodatage": f"2026-12-09T09:00:00{TZ}", "niveau": None},
                    {"type": "FREQUENCE_CARDIAQUE", "valeur": 80, "unite": "bpm", "horodatage": f"2026-12-09T08:00:00{TZ}", "niveau": None}],
     "alertes": [alerte("ALR-2026-000318", "PAT-0001", "CRITIQUE", "NOUVELLE"),
                 alerte("ALR-2026-000300", "PAT-0001", "ELEVEE", "RESOLUE", "08:00")],
     "traitements": [{"medicament": "Furosémide 40 mg", "posologie": "1 comprimé le matin", "dateDebut": "2026-11-02",
                      "dateFin": None, "prescripteur": "Dr Mohamed Chaabane"}]},
    {"id": "PAT-0002", "nom": "Trabelsi", "prenom": "Leila", "age": 61, "pathologie": "Hypertension",
     "service": "Cardiologie", "niveauRisque": "ELEVE", "medecinReferent": "Dr Ines Haddad",
     "couvert": False, "tauxRemboursement": 0, "constantes": [],
     "alertes": [alerte("ALR-2026-000317", "PAT-0002", "ELEVEE", "PRISE_EN_CHARGE", "08:30")], "traitements": []},
    {"id": "PAT-0003", "nom": "Jaziri", "prenom": "Karim", "age": 74, "pathologie": "BPCO", "service": "Pneumologie",
     "niveauRisque": "FAIBLE", "medecinReferent": "Dr Sami Kallel", "couvert": True, "tauxRemboursement": 80,
     "constantes": [], "alertes": [], "traitements": []},
]

ASSURES = {
    "PAT-0001": ("Ben Salah", "Ahmed", "VG-2026-000001", "PUBLIQUE", "2026-12-31", "true"),
    "PAT-0002": ("Trabelsi", "Leila", "VG-2026-000002", "PRIVEE", "2026-06-30", "false"),
    "PAT-0003": ("Jaziri", "Karim", "VG-2026-000003", "PUBLIQUE", "2026-12-31", "false"),
}


def _erreur(statut: int, code: str, message: str, chemin: str = "/") -> httpx.Response:
    return httpx.Response(statut, json={"horodatage": f"2026-12-09T10:00:00{TZ}", "statut": statut, "code": code,
                                        "message": message, "chemin": chemin})


def creneaux_du_jour(medecin: str, jour: date) -> list[dict]:
    numero = medecin[-3:]
    heures = [] if jour.weekday() == 6 else ["09:00", "09:30", "10:00", "10:30", "11:00"]
    resultat = []
    for h in heures:
        tele = h.endswith(":30") and medecin != "MED-003"
        resultat.append({"id": f"CRN-{jour:%Y%m%d}-{numero}-{h.replace(':', '')}", "medecinId": medecin,
                         "debut": f"{jour.isoformat()}T{h}:00{TZ}", "fin": f"{jour.isoformat()}T{h}:30{TZ}",
                         "type": "TELECONSULTATION" if tele else "PRESENTIEL", "disponible": True})
    resultat.append({"id": f"CRN-{jour:%Y%m%d}-{numero}-0015", "medecinId": medecin, "debut": f"{jour.isoformat()}T00:15:00{TZ}",
                     "fin": f"{jour.isoformat()}T00:45:00{TZ}", "type": "URGENCE", "disponible": True})
    return resultat


# ------------------------------------------------------------------ SOAP
def _soap(contenu: str) -> httpx.Response:
    return httpx.Response(200, headers={"Content-Type": "text/xml;charset=utf-8"}, content=(
        '<SOAP-ENV:Envelope xmlns:SOAP-ENV="http://schemas.xmlsoap.org/soap/envelope/"><SOAP-ENV:Header/>'
        f'<SOAP-ENV:Body>{contenu}</SOAP-ENV:Body></SOAP-ENV:Envelope>').encode("utf-8"))


def fault(code: str, message: str, statut: int = 500, faultcode: str = "Client") -> httpx.Response:
    return httpx.Response(statut, headers={"Content-Type": "text/xml;charset=utf-8"}, content=(
        '<SOAP-ENV:Envelope xmlns:SOAP-ENV="http://schemas.xmlsoap.org/soap/envelope/"><SOAP-ENV:Body><SOAP-ENV:Fault>'
        f'<faultcode>SOAP-ENV:{faultcode}</faultcode><faultstring xml:lang="fr">{message}</faultstring><detail>'
        f'<ns2:erreur xmlns:ns2="http://sahticonnect.tn/cnam"><ns2:code>{code}</ns2:code><ns2:message>{message}</ns2:message>'
        '</ns2:erreur></detail></SOAP-ENV:Fault></SOAP-ENV:Body></SOAP-ENV:Envelope>').encode("utf-8"))


def _assure_xml(pid: str) -> str:
    nom, prenom, vignette, filiere, fin, apci = ASSURES[pid]
    return (f"<ns2:assure><ns2:identifiantPatient>{pid}</ns2:identifiantPatient><ns2:nom>{nom}</ns2:nom>"
            f"<ns2:prenom>{prenom}</ns2:prenom><ns2:dateNaissance>1958-03-14</ns2:dateNaissance>"
            f"<ns2:matriculeCNAM>12345678</ns2:matriculeCNAM><ns2:codeVignetteCNAM>{vignette}</ns2:codeVignetteCNAM>"
            f"<ns2:filiere>{filiere}</ns2:filiere><ns2:dateFinValidite>{fin}</ns2:dateFinValidite><ns2:apci>{apci}</ns2:apci>"
            "</ns2:assure>")


def reponse_soap(corps: str) -> httpx.Response:
    ns = 'xmlns:ns2="http://sahticonnect.tn/cnam"'
    pid = re.search(r"<cnam:identifiantPatient>(PAT-\d{4})<", corps)
    pid = pid.group(1) if pid else None
    if pid and pid not in ASSURES:
        return fault("PATIENT_INCONNU", f"Aucun assuré {pid}")
    if "consulterHistoriqueRequest" in corps:
        entrees = ("<ns2:entrees><ns2:date>2026-11-02</ns2:date><ns2:etablissement>Hôpital Charles Nicolle</ns2:etablissement>"
                   "<ns2:diagnostic>Insuffisance cardiaque</ns2:diagnostic><ns2:actes><ns2:lettreCle>CS</ns2:lettreCle>"
                   "<ns2:coefficient>1</ns2:coefficient></ns2:actes><ns2:numeroFeuilleSoins>FS-2026-000003</ns2:numeroFeuilleSoins>"
                   "</ns2:entrees>"
                   "<ns2:entrees><ns2:date>2026-12-01</ns2:date><ns2:etablissement>SahtiConnect</ns2:etablissement>"
                   "<ns2:diagnostic>Intervention à domicile</ns2:diagnostic><ns2:actes><ns2:lettreCle>V</ns2:lettreCle>"
                   "<ns2:coefficient>1</ns2:coefficient></ns2:actes><ns2:actes><ns2:lettreCle>K</ns2:lettreCle>"
                   "<ns2:coefficient>30</ns2:coefficient></ns2:actes></ns2:entrees>")
        return _soap(f"<ns2:consulterHistoriqueResponse {ns}>{_assure_xml(pid)}{entrees}</ns2:consulterHistoriqueResponse>")
    if "verifierDroitsCNAMRequest" in corps:
        couvert, taux, motif = {"PAT-0001": ("true", 100, "APCI 100 %"), "PAT-0002": ("false", 0, "Vignette expirée"),
                                "PAT-0003": ("true", 80, "Filière publique 80 %")}[pid]
        part_cnam = 45 * taux / 100
        return _soap(f"<ns2:verifierDroitsCNAMResponse {ns}>{_assure_xml(pid)}<ns2:couverture><ns2:couvert>{couvert}"
                     f"</ns2:couvert><ns2:tauxRemboursement>{taux}</ns2:tauxRemboursement><ns2:motif>{motif}</ns2:motif>"
                     f"</ns2:couverture><ns2:montantEstime>45.000</ns2:montantEstime><ns2:partCNAMEstimee>{part_cnam:.3f}"
                     f"</ns2:partCNAMEstimee><ns2:partPatientEstimee>{45 - part_cnam:.3f}</ns2:partPatientEstimee>"
                     "</ns2:verifierDroitsCNAMResponse>")
    if "comparerGarantiesRequest" in corps:
        return _soap(f"<ns2:comparerGarantiesResponse {ns}><ns2:resultatA><ns2:libelle>Filière publique</ns2:libelle>"
                     "<ns2:montantTotal>60.000</ns2:montantTotal><ns2:tauxApplique>80</ns2:tauxApplique>"
                     "<ns2:partCNAM>48.000</ns2:partCNAM><ns2:partPatient>12.000</ns2:partPatient></ns2:resultatA>"
                     "<ns2:resultatB><ns2:libelle>Filière privée</ns2:libelle><ns2:montantTotal>60.000</ns2:montantTotal>"
                     "<ns2:tauxApplique>50</ns2:tauxApplique><ns2:partCNAM>30.000</ns2:partCNAM>"
                     "<ns2:partPatient>30.000</ns2:partPatient></ns2:resultatB><ns2:differencePartPatient>18.000"
                     "</ns2:differencePartPatient><ns2:recommandation>Filière publique</ns2:recommandation>"
                     "</ns2:comparerGarantiesResponse>")
    return fault("OPERATION_INCONNUE", "Opération inconnue")


# ------------------------------------------------------------------ GraphQL
def reponse_graphql(corps: dict) -> httpx.Response:
    requete, variables = corps["query"], corps.get("variables") or {}

    def avec_alias(pt: dict) -> dict:
        return {**pt, "nouvelles": [a for a in pt["alertes"] if a["statut"] == "NOUVELLE"],
                "prises": [a for a in pt["alertes"] if a["statut"] == "PRISE_EN_CHARGE"]}

    if "resoudreAlerte" in requete:
        a = next((a for pt in PATIENTS_GQL for a in pt["alertes"] if a["id"] == variables["id"]), None)
        if a is None:
            return httpx.Response(200, json={"data": None, "errors": [{"message": "Alerte inconnue",
                                                                       "extensions": {"classification": "NOT_FOUND"}}]})
        return httpx.Response(200, json={"data": {"resoudreAlerte": {"id": a["id"], "statut": "RESOLUE",
                                                                      "patientId": a["patientId"]}}})
    if "patient(id" in requete:
        pt = next((p for p in PATIENTS_GQL if p["id"] == variables["id"]), None)
        return httpx.Response(200, json={"data": {"patient": avec_alias(pt) if pt else None}})
    if "patients" in requete:
        return httpx.Response(200, json={"data": {"patients": [avec_alias(p) for p in PATIENTS_GQL]}})
    return httpx.Response(200, json={"data": None, "errors": [{"message": "Requête inconnue"}]})


# ------------------------------------------------------------------ installation
def installer(gw: respx.MockRouter) -> dict[str, respx.Route]:
    """Routes par défaut ; renvoie les routes nommées (pour vérifier les appels)."""
    routes: dict[str, respx.Route] = {}

    def rdv_liste(request: httpx.Request) -> httpx.Response:
        patient = request.url.params.get("patientId")
        return httpx.Response(200, json=[RDV_PASSE, RDV_AHMED] if patient == "PAT-0001" else [])

    def creneaux(request: httpx.Request) -> httpx.Response:
        medecin = request.url.params["medecinId"]
        if medecin not in {m["id"] for m in MEDECINS}:
            return _erreur(404, "MEDECIN_INTROUVABLE", f"Aucun médecin {medecin}", "/creneaux")
        liste = creneaux_du_jour(medecin, date.fromisoformat(request.url.params["date"]))
        type_ = request.url.params.get("type")
        return httpx.Response(200, json=[c for c in liste if not type_ or c["type"] == type_])

    def creer_rdv(request: httpx.Request) -> httpx.Response:
        corps = json.loads(request.content)
        jour = datetime.strptime(corps["creneauId"][4:12], "%Y%m%d").date()
        h = corps["creneauId"][-4:]
        return httpx.Response(201, json={"id": "RDV-2026-000099", "identifiantPatient": corps["identifiantPatient"],
                                         "medecinId": corps["medecinId"], "creneauId": corps["creneauId"],
                                         "debut": f"{jour.isoformat()}T{h[:2]}:{h[2:]}:00{TZ}",
                                         "fin": f"{jour.isoformat()}T{h[:2]}:{h[2:]}:00{TZ}", "type": corps["type"],
                                         "statut": "CONFIRME", "motif": corps.get("motif")})

    def rdv_un(request: httpx.Request) -> httpx.Response:
        id_ = request.url.path.rsplit("/", 1)[-1]
        if id_ == RDV_AHMED["id"]:
            return httpx.Response(200, json=RDV_AHMED)
        return _erreur(404, "RDV_INTROUVABLE", f"Aucun rendez-vous {id_}")

    def workflow(request: httpx.Request) -> httpx.Response:
        id_ = request.url.path.rsplit("/", 1)[-1]
        wf = {WF_ECHEC["id"]: WF_ECHEC, WF_FACTURE["id"]: WF_FACTURE}.get(id_)
        return httpx.Response(200, json=wf) if wf else _erreur(404, "WORKFLOW_INTROUVABLE", f"Aucun workflow {id_}")

    p = "/api/portail"
    routes["medecins"] = gw.get(f"{p}/medecins").mock(return_value=httpx.Response(200, json=MEDECINS))
    routes["profil"] = gw.get(url__regex=rf"{p}/patients/PAT-\d{{4}}$").mock(side_effect=lambda r: httpx.Response(
        200, json={"id": r.url.path[-8:], "nom": "X", "prenom": "Y", "dateNaissance": "1958-03-14",
                   "medecinTraitantId": TRAITANTS[r.url.path[-8:]]}))
    routes["creneaux"] = gw.get(f"{p}/creneaux").mock(side_effect=creneaux)
    routes["rdv_liste"] = gw.get(f"{p}/rendez-vous").mock(side_effect=rdv_liste)
    routes["rdv_creer"] = gw.post(f"{p}/rendez-vous").mock(side_effect=creer_rdv)
    routes["rdv_un"] = gw.get(url__regex=rf"{p}/rendez-vous/RDV-").mock(side_effect=rdv_un)
    routes["rdv_annuler"] = gw.delete(url__regex=rf"{p}/rendez-vous/RDV-").mock(return_value=httpx.Response(204))
    routes["ordonnances"] = gw.get(url__regex=rf"{p}/patients/PAT-\d{{4}}/ordonnances").mock(
        return_value=httpx.Response(200, json=[ORDONNANCE]))
    routes["ambulance"] = gw.get(url__regex=rf"{p}/urgences/ambulances/AMB-").mock(
        side_effect=lambda r: httpx.Response(200, json=MISSION) if r.url.path.endswith(MISSION["id"])
        else _erreur(404, "MISSION_INTROUVABLE", "Mission inconnue"))
    routes["ambulances"] = gw.get(f"{p}/urgences/ambulances").mock(
        side_effect=lambda r: httpx.Response(200, json=[MISSION] if r.url.params.get("patientId") == "PAT-0001" else []))
    o = "/api/orchestrateur"
    routes["workflows"] = gw.get(f"{o}/workflows").mock(return_value=httpx.Response(200, json=[WF_ECHEC]))
    routes["relancer"] = gw.post(url__regex=rf"{o}/workflows/WF-\d{{4}}-\d{{6}}/relancer").mock(
        return_value=httpx.Response(202, json={**WF_ECHEC, "enCours": True}))
    routes["workflow"] = gw.get(url__regex=rf"{o}/workflows/WF-\d{{4}}-\d{{6}}$").mock(side_effect=workflow)
    routes["graphql"] = gw.post("/api/graphql").mock(side_effect=lambda r: reponse_graphql(json.loads(r.content)))
    routes["soap"] = gw.post("/api/cnam/ws").mock(side_effect=lambda r: reponse_soap(r.content.decode("utf-8")))
    return routes


def requetes_modifiantes(gw: respx.MockRouter) -> list[str]:
    """Requêtes qui modifient des données : POST/PUT/DELETE REST, mutation GraphQL, SOAP d'émission/annulation."""
    resultat = []
    for appel in gw.calls:
        r = appel.request
        corps = r.content.decode("utf-8", "replace")
        if r.method in ("PUT", "DELETE") or (r.method == "POST" and r.url.path.startswith(("/api/portail", "/api/orchestrateur"))):
            resultat.append(f"{r.method} {r.url.path}")
        elif r.url.path == "/api/graphql" and "mutation" in corps:
            resultat.append("mutation GraphQL")
        elif r.url.path == "/api/cnam/ws" and ("emettreFeuilleDeSoins" in corps or "annulerFeuilleDeSoins" in corps):
            resultat.append("SOAP modifiant")
    return resultat


def avancer(d: datetime, **delta) -> datetime:
    return d + timedelta(**delta)
