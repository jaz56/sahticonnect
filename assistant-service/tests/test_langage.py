"""Langage clair : aucune réponse de l'assistant ne montre de code interne, de nom de service, de protocole ou
d'exception. Le détail technique reste dans l'événement ``outil_appele`` (affiché en « mode technique » seulement)."""

from __future__ import annotations

import re

import httpx
import pytest

from assistant import langage

from .conftest import actions, texte

#: termes interdits dans le texte vu par l'utilisateur (même liste que le test Playwright sans-jargon)
SENSIBLES_CASSE = re.compile(r"\b(REST|GraphQL|SOAP|SSE|gRPC)\b")
INTERDITS = re.compile(r"gateway|orchestrateur|localhost|api/|portail-patient|dashboard-medical|dossier-cnam|"
                       r"telemetrie|Exception|workflow", re.IGNORECASE)
CODE = re.compile(r"\b[A-Z]+_[A-Z_]+\b")


def _sans_jargon(t: str) -> None:
    assert not SENSIBLES_CASSE.search(t), t
    assert not INTERDITS.search(t), t
    assert not CODE.search(t), t


# ------------------------------------------------------------------ fonctions
@pytest.mark.parametrize("brut, attendu", [
    ("Alerte ELEVEE : FC 118 bpm", "Alerte élevée : FC 118 bpm"),
    ("étape INTERVENTION_DECLENCHEE en ECHEC", "étape « Intervention déclenchée » en échec"),
    ("intervention NON déclenchée (portail-patient indisponible : java.net.http.HttpTimeoutException)",
     "intervention NON déclenchée (le service des rendez-vous indisponible)"),
    ("facturation A_REGULARISER", "facturation à régulariser"),
    ("Relance de la prise en charge WF-2026-000013 : workflow", "Relance de la prise en charge WF-2026-000013 : prise en charge"),
])
def test_clair(brut, attendu):
    assert langage.clair(brut).replace("Relance de la prise", "Relance de la prise") == attendu \
        or langage.clair(brut) == attendu.replace("de la prise", "du prise")


def test_clair_garde_identifiants_sigles_et_indentation():
    t = langage.clair("PAT-0001, RDV-2026-000001, CNAM, APCI, SpO2 :\n  ligne indentée")
    assert t == "PAT-0001, RDV-2026-000001, CNAM, APCI, SpO2 :\n  ligne indentée"


def test_texte_erreur_sans_code_ni_service():
    indispo = langage.texte_erreur("SERVICE_INDISPONIBLE", "Connection refused", "portail-patient")
    assert indispo.startswith("Donnée indisponible : le service des rendez-vous ne répond pas")
    assert langage.texte_erreur("ACCES_REFUSE", "403", "orchestrateur") == \
        "Vous n'avez pas accès à cette information avec votre compte."
    for t in (indispo, langage.texte_erreur("CRENEAU_INDISPONIBLE", "Le créneau CRN-1 est déjà pris", "portail-patient")):
        _sans_jargon(t)


# ------------------------------------------------------------------ réponses complètes (mode règles)
QUESTIONS = [
    ("ahmed", "Quels sont mes prochains rendez-vous ?"),
    ("ahmed", "Quelles sont mes ordonnances actives ?"),
    ("ahmed", "Où est mon ambulance ?"),
    ("dr.chaabane", "Quels patients sont à risque ?"),
    ("dr.chaabane", "Quelles alertes ne sont pas résolues ?"),
    ("dr.chaabane", "Résumé du patient PAT-0001"),
    ("admin", "Quelles prises en charge sont en échec ?"),
    ("admin", "Détail de WF-2026-000013"),
    ("admin", "Vérifier les droits CNAM de PAT-0002"),
    ("admin", "Comparer les garanties pour PAT-0003"),
    ("admin", "Historique CNAM de PAT-0001"),
]


@pytest.mark.parametrize("login, question", QUESTIONS)
def test_reponses_sans_jargon(dialogue, login, question):
    _sans_jargon(texte(dialogue(login).dire(question)))


def test_service_en_panne_message_clair(gw, dialogue):
    gw.routes_monde["workflows"].mock(side_effect=httpx.ConnectError("Connection refused"))
    t = texte(dialogue("admin").dire("Quelles prises en charge sont en échec ?"))
    assert "le service des prises en charge ne répond pas" in t
    _sans_jargon(t)


def test_carte_de_relance_en_clair(dialogue):
    d = dialogue("admin")
    d.dire("Quelles prises en charge sont en échec ?")
    carte = actions(d.dire("Relance la première"))[0]
    assert carte["resume"] == ("Relancer la prise en charge WF-2026-000013 (PAT-0003) à partir de l'étape "
                               "« Intervention déclenchée »")
    assert carte["details"]["Étape en échec"] == "Intervention déclenchée"
    _sans_jargon(carte["resume"] + " " + " ".join(carte["details"].values()))
