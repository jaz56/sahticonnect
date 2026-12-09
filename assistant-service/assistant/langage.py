"""Langage clair : les réponses de l'assistant ne montrent ni code interne, ni nom de service, ni exception.

Même règle que le client web (``core/langage-clair.ts``) : les codes des contrats (INTERVENTION_DECLENCHEE,
ELEVEE, A_REGULARISER…) deviennent des libellés, les noms des services des noms compréhensibles, les noms
d'exceptions Java disparaissent. Les identifiants (PAT-0001, WF-2026-000001, ALR-…) sont conservés : ce sont
des références que l'utilisateur peut citer. Le détail technique reste disponible dans l'événement
``outil_appele`` (affiché seulement en « mode technique » dans le client).
"""

from __future__ import annotations

import re

SERVICES = {
    "portail-patient": "le service des rendez-vous",
    "dashboard-medical": "le dossier médical",
    "dossier-cnam": "le service de la CNAM",
    "telemetrie": "le suivi des capteurs",
    "orchestrateur": "le service des prises en charge",
    "api-gateway": "le point d'accès de la plateforme",
    "gateway": "le point d'accès de la plateforme",
}

#: étapes d'une prise en charge (orchestrateur), mêmes libellés que le client web
ETAPES = {
    "ALERTE_RECUE": "Alerte reçue", "DROITS_VERIFIES": "Droits vérifiés", "ESCALADE": "Aggravation prise en compte",
    "INTERVENTION_DECLENCHEE": "Intervention déclenchée", "FICHE_PUBLIEE": "Médecin informé", "FACTUREE": "Facturée",
    "COMPENSE": "Compensée", "ECHEC": "Échec",
}

#: codes employés comme adjectifs ou noms communs : remplacés en minuscules dans le texte
CODES = {
    # niveaux
    "CRITIQUE": "critique", "ELEVEE": "élevée", "ELEVE": "élevé", "MODERE": "modéré", "FAIBLE": "faible",
    "NORMAL": "normal",
    # statuts d'alerte, d'étape, de rendez-vous, de mission, de facturation
    "NOUVELLE": "nouvelle", "PRISE_EN_CHARGE": "prise en charge", "RESOLUE": "résolue",
    "SUCCES": "réussie", "IGNOREE": "sans objet", "EN_COURS": "en cours",
    "CONFIRME": "confirmé", "ANNULE": "annulé", "ANNULEE": "annulée", "TERMINE": "terminé", "TERMINEE": "terminée",
    "DEMANDEE": "demandée", "DEPECHEE": "dépêchée", "SUR_PLACE": "sur place", "TRANSPORT": "en transport",
    "EN_ATTENTE": "en attente", "A_REGULARISER": "à régulariser", "EMISE": "émise", "CERTIFIEE": "certifiée",
    "PROGRAMMEE": "programmée", "REALISEE": "réalisée",
    # interventions, filières, consultations
    "AMBULANCE": "ambulance", "RDV_URGENCE": "rendez-vous d'urgence", "VISITE_DOMICILE": "visite à domicile",
    "TELECONSULTATION": "téléconsultation", "PUBLIQUE": "publique", "PRIVEE": "privée",
    # constantes
    "FREQUENCE_CARDIAQUE": "fréquence cardiaque", "SPO2": "SpO2", "TENSION_SYSTOLIQUE": "tension systolique",
    "TENSION_DIASTOLIQUE": "tension diastolique", "TEMPERATURE": "température", "CHUTE": "chute",
    # types d'étape
    "EXECUTION": "exécution", "COMPENSATION": "annulation",
}

#: nom d'exception Java (java.net.http.HttpTimeoutException), avec le « : » qui l'introduit ou le suit
_EXCEPTION = re.compile(r"\s*(?::\s*)?\b(?:[a-z]\w*\.)*[A-Z]\w*(?:Exception|Error)\b(?:\s*:)?")
_SERVICE = re.compile(r"\b(?:le service |du service |service )?(" + "|".join(map(re.escape, SERVICES)) + r")\b")
_PROTOCOLE = re.compile(r"\s*\((?:REST|GraphQL|SOAP|gRPC|SSE)\)|\b(?:via (?:REST|GraphQL|SOAP|gRPC|SSE)|SOAP Fault)\b")
_CODE = re.compile(r"\b[A-Z][A-Z0-9]*(?:_[A-Z0-9]+)*\b")


def service(nom: str | None) -> str:
    """Nom d'un service en langage courant (« le service des rendez-vous »)."""
    return SERVICES.get(nom or "", "un service de la plateforme")


def etape(code: str | None) -> str:
    """Libellé d'une étape entre guillemets : « Intervention déclenchée »."""
    return f"« {ETAPES.get(code or '', 'inconnue')} »"


def majuscule(texte: str) -> str:
    return texte[:1].upper() + texte[1:]


def clair(texte: str | None) -> str:
    """Texte libre (résumé, message d'un service, motif d'échec) → langage clair."""
    if not texte:
        return ""
    t = _EXCEPTION.sub(" ", texte)
    t = _PROTOCOLE.sub("", t)
    t = _SERVICE.sub(lambda m: SERVICES[m.group(1)], t)
    t = re.sub(r"\bworkflows\b", "prises en charge", t)
    t = re.sub(r"\bworkflow\b", "prise en charge", t)
    t = re.sub(r"\bWorkflows\b", "Prises en charge", t)
    t = re.sub(r"\bWorkflow\b", "Prise en charge", t)

    def code(m: re.Match) -> str:
        c = m.group(0)
        if c in ETAPES and c not in ("ECHEC", "FACTUREE", "COMPENSE"):
            return f"« {ETAPES[c]} »"
        if c == "ECHEC":
            return "en échec"
        if c in ("FACTUREE", "COMPENSE"):
            return ETAPES[c].lower()
        if c in CODES:
            return CODES[c]
        if "_" in c:                        # code inconnu (ACCES_REFUSE…) : retiré, avec ses parenthèses éventuelles
            return ""
        return c                            # sigle ordinaire (CNAM, APCI, DT, RDV, SpO2…) : conservé
    t = _CODE.sub(code, t)
    t = re.sub(r"\(\s*\)", "", t)
    t = re.sub(r"(?<=\S)[ \t]{2,}", " ", t)            # espaces doublés (l'indentation des listes est gardée)
    t = re.sub(r"(?<=\S) +([,.)])", r"\1", t)          # pas d'espace avant , . ) (avant : et ; oui, en français)
    t = t.replace(" : :", " :").replace(" :.", ".")
    t = t.replace("en échec en échec", "en échec").replace("en en échec", "en échec").replace("état en échec", "en échec")
    return t.strip()


def texte_erreur(code: str, message: str, nom_service: str | None) -> str:
    """Erreur d'un outil, pour l'utilisateur : sans code, sans nom technique de service."""
    if code == "SERVICE_INDISPONIBLE":
        return (f"Donnée indisponible : {service(nom_service)} ne répond pas pour le moment. "
                "Réessayez dans quelques instants.")
    if code in ("ACCES_REFUSE", "NON_AUTHENTIFIE", "OUTIL_NON_AUTORISE"):
        return "Vous n'avez pas accès à cette information avec votre compte."
    return f"Je n'ai pas pu aboutir : {clair(message).rstrip('.')}."


def motif_echec(nom: str | None, wf: dict) -> str:
    """Motif d'une étape en échec, en langage clair (même texte que la frise du client web)."""
    ambulance = wf.get("typeIntervention") == "AMBULANCE" or (not wf.get("typeIntervention") and wf.get("niveau") == "CRITIQUE")
    if nom == "ALERTE_RECUE":
        return "l'alerte n'a pas pu être enregistrée dans le dossier médical pour le moment"
    if nom == "DROITS_VERIFIES":
        return "le service de la CNAM est momentanément indisponible, la couverture sera vérifiée plus tard"
    if nom == "INTERVENTION_DECLENCHEE":
        return (f"le service {'des ambulances' if ambulance else 'des rendez-vous'} est momentanément indisponible, "
                "l'intervention n'a pas été déclenchée")
    if nom == "FICHE_PUBLIEE":
        return "le médecin n'a pas pu être informé pour le moment"
    if nom == "FACTUREE":
        return "la feuille de soins n'a pas pu être émise pour le moment"
    return "cette étape n'a pas abouti"


STATUTS_ETAPE = {"OK": "réussie", "ECHEC": "en échec", "IGNOREE": "sans objet", "EN_COURS": "en cours"}
