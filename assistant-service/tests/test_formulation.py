"""Formulation des réponses : accord du pluriel (jamais de « (s) ») et ligne technique « via … » toujours présente,
même quand le résultat est vide (aucun rendez-vous, aucune alerte…). Mode règles, à travers l'API."""

from __future__ import annotations

import httpx
import pytest

from assistant import formats as f

from . import monde
from .conftest import outils_appeles, texte


# ------------------------------------------------------------------ utilitaire
@pytest.mark.parametrize("n, attendu", [
    (0, "0 ordonnance active"), (1, "1 ordonnance active"), (2, "2 ordonnances actives"), (12, "12 ordonnances actives"),
])
def test_pluriel_accorde_chaque_mot(n, attendu):
    assert f.pluriel(n, "ordonnance active") == attendu


def test_pluriel_forme_explicite_et_mots_invariables():
    assert f.pluriel(2, "alerte non résolue", "alertes non résolues") == "2 alertes non résolues"
    assert f.pluriel(3, "rendez-vous à venir", "rendez-vous à venir") == "3 rendez-vous à venir"
    assert f.pluriel(2, "prix") == "2 prix"


# ------------------------------------------------------------------ accord dans les réponses
def _deux(element: dict, autre_id: str) -> list[dict]:
    return [element, {**element, "id": autre_id}]


def test_ordonnances_un_et_deux(gw, dialogue):
    un = texte(dialogue("ahmed").dire("Quelles sont mes ordonnances actives ?"))
    assert "Vous avez 1 ordonnance active :" in un
    gw.routes_monde["ordonnances"].mock(return_value=httpx.Response(200, json=_deux(monde.ORDONNANCE, "ORD-2026-000099")))
    deux = texte(dialogue("ahmed").dire("Quelles sont mes ordonnances actives ?"))
    assert "Vous avez 2 ordonnances actives :" in deux


def test_workflows_en_echec_un_et_deux(gw, dialogue):
    assert "1 prise en charge en échec :" in texte(dialogue("admin").dire("Quelles prises en charge sont en échec ?"))
    gw.routes_monde["workflows"].mock(return_value=httpx.Response(200, json=_deux(monde.WF_ECHEC, "WF-2026-000777")))
    assert "2 prises en charge en échec :" in texte(dialogue("admin").dire("Quelles prises en charge sont en échec ?"))


def test_medecin_patients_et_alertes_accordes(dialogue):
    d = dialogue("dr.chaabane")
    risque = texte(d.dire("Quels patients sont à risque ?"))
    alertes = texte(d.dire("Quelles alertes ne sont pas résolues ?"))
    for t in (risque, alertes):
        assert "(s)" not in t
    assert risque.startswith("2 patients à risque :")
    assert "Insuffisance cardiaque, 2 alertes nouvelles" in risque and "Hypertension, 1 alerte nouvelle" in risque
    assert "alertes non résolues :" in alertes


@pytest.mark.parametrize("login, question", [
    ("ahmed", "Quels sont mes prochains rendez-vous ?"),
    ("ahmed", "Quelles sont mes ordonnances actives ?"),
    ("dr.chaabane", "Quels patients sont à risque ?"),
    ("dr.chaabane", "Quelles alertes ne sont pas résolues ?"),
    ("admin", "Quels workflows sont en échec ?"),
    ("admin", "Historique CNAM de PAT-0001"),
])
def test_aucune_reponse_ne_contient_s_entre_parentheses(dialogue, login, question):
    assert "(s)" not in texte(dialogue(login).dire(question))


# ------------------------------------------------------------------ ligne « via … » sur résultat vide
VIDES = [
    # (compte, question, route à vider, corps vide, outil, texte attendu)
    ("leila", "Quels sont mes prochains rendez-vous ?", None, None, "mes_prochains_rdv", "aucun rendez-vous à venir"),
    ("leila", "Où est mon ambulance ?", None, None, "suivi_ambulance", "aucune mission d'ambulance en cours"),
    ("ahmed", "Quelles sont mes ordonnances actives ?", "ordonnances", [], "mes_ordonnances_actives", "aucune ordonnance active"),
    ("admin", "Quels workflows sont en échec ?", "workflows", [], "workflows_en_echec", "Aucune prise en charge en échec"),
    ("dr.chaabane", "Quels patients sont à risque ?", "graphql", {"data": {"patients": []}}, "patients_a_risque", "Aucun patient"),
    ("dr.chaabane", "Quelles alertes ne sont pas résolues ?", "graphql", {"data": {"patients": []}},
     "alertes_non_resolues", "Aucune alerte non résolue"),
]


@pytest.mark.parametrize("login, question, route, vide, outil, attendu", VIDES)
def test_resultat_vide_garde_la_ligne_technique(gw, dialogue, login, question, route, vide, outil, attendu):
    if route:
        gw.routes_monde[route].mock(side_effect=None, return_value=httpx.Response(200, json=vide))
    evenements = dialogue(login).dire(question)
    assert attendu in texte(evenements)
    assert outils_appeles(evenements) == [outil]
    appel = next(d for n, d in evenements if n == "outil_appele")
    assert appel["succes"] is True and appel["duree_ms"] >= 0 and appel["protocole"] and appel["service"]
    # l'événement technique précède le texte : l'interface l'affiche sous la réponse dès son arrivée
    noms = [n for n, _ in evenements]
    assert noms.index("outil_appele") < noms.index("texte")
