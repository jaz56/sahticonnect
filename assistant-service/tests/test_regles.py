"""Mode règles : phrases réelles (au moins 15 par rôle) → bons outils appelés, bonnes actions proposées,
refus des conseils médicaux, suites de conversation. Toujours à travers l'API et la gateway simulée."""

from __future__ import annotations

import pytest

from . import monde
from .conftest import actions, outils_appeles, texte

PHRASES_PATIENT = [
    ("Quels sont mes prochains rendez-vous ?", ["mes_prochains_rdv"], None),
    ("J'ai rendez-vous quand ?", ["mes_prochains_rdv"], None),
    ("Montre-moi mon agenda", ["mes_prochains_rdv"], None),
    ("Quels créneaux sont libres demain avec mon médecin ?", ["creneaux_disponibles"], None),
    ("Y a-t-il des disponibilités vendredi avec le Dr Haddad ?", ["creneaux_disponibles"], None),
    ("Quand puis-je voir le docteur Kallel ?", ["creneaux_disponibles"], None),
    ("Je voudrais un rendez-vous avec le Dr Chaabane le 14/12 à 10h", ["creneaux_disponibles", "prendre_rdv"], "prendre_rdv"),
    ("Réserve-moi une téléconsultation lundi", ["creneaux_disponibles", "prendre_rdv"], "prendre_rdv"),
    ("Prendre le créneau CRN-20261214-001-1000", ["prendre_rdv"], "prendre_rdv"),
    ("J'aimerais une consultation avec Haddad le 12 décembre", ["creneaux_disponibles", "prendre_rdv"], "prendre_rdv"),
    ("Annuler mon prochain rendez-vous", ["mes_prochains_rdv", "annuler_rdv"], "annuler_rdv"),
    ("Je dois décommander le rendez-vous RDV-2026-000042", ["annuler_rdv"], "annuler_rdv"),
    ("Quelles sont mes ordonnances actives ?", ["mes_ordonnances_actives"], None),
    ("Quels médicaments m'ont été prescrits ?", ["mes_ordonnances_actives"], None),
    ("Où en est l'ambulance AMB-2026-000007 ?", ["suivi_ambulance"], None),
    ("suivi de mon ambulance", ["suivi_ambulance"], None),
    ("Où est mon ambulance ?", ["suivi_ambulance"], None),
    ("Est-ce grave si ma tension est à 16 ?", [], None),
    ("Dois-je arrêter mon traitement ?", [], None),
    ("Bonjour", [], None),
    ("Quels workflows sont en échec ?", [], None),
]

PHRASES_MEDECIN = [
    ("Quels patients sont à risque ?", ["patients_a_risque"], None),
    ("Qui dois-je surveiller en priorité ?", ["patients_a_risque"], None),
    ("Liste des patients critiques", ["patients_a_risque"], None),
    ("Quelles alertes ne sont pas résolues ?", ["alertes_non_resolues"], None),
    ("Y a-t-il de nouvelles alertes ?", ["alertes_non_resolues"], None),
    ("Alertes de PAT-0002", ["alertes_non_resolues"], None),
    ("Résumé du patient PAT-0001", ["resume_patient"], None),
    ("Comment va Ahmed Ben Salah ?", ["resume_patient"], None),
    ("Donne-moi la synthèse de PAT-0003", ["resume_patient"], None),
    ("Dernières constantes de PAT-0001", ["resume_patient"], None),
    ("Fais le point sur le patient 2", ["resume_patient"], None),
    ("Résume le dossier de Leila Trabelsi", ["resume_patient"], None),
    ("Quels sont les traitements de PAT-0001 ?", ["resume_patient"], None),
    ("PAT-0002", ["resume_patient"], None),
    ("Résous l'alerte ALR-2026-000318", ["resoudre_alerte"], "resoudre_alerte"),
    ("Clôture l'alerte ALR-2026-000317 car le patient a été vu", ["resoudre_alerte"], "resoudre_alerte"),
    ("Quel diagnostic pour PAT-0001 ?", [], None),
    ("Faut-il augmenter la dose de furosémide ?", [], None),
]

PHRASES_ADMIN = [
    ("Quels workflows sont en échec ?", ["workflows_en_echec"], None),
    ("Y a-t-il des workflows bloqués ?", ["workflows_en_echec"], None),
    ("Liste des erreurs de l'orchestrateur", ["workflows_en_echec"], None),
    ("Détail du workflow WF-2026-000013", ["detail_workflow"], None),
    ("Pourquoi le workflow WF-2026-000013 a échoué ?", ["detail_workflow"], None),
    ("Relance le workflow WF-2026-000013", ["relancer_workflow"], "relancer_workflow"),
    ("Peux-tu réessayer le workflow en échec ?", ["workflows_en_echec", "relancer_workflow"], "relancer_workflow"),
    ("Vérifier les droits CNAM de PAT-0002", ["verifier_droits_cnam"], None),
    ("PAT-0001 est-il couvert pour un acte K 20 ?", ["verifier_droits_cnam"], None),
    ("La vignette de PAT-0003 est-elle valide ?", ["verifier_droits_cnam"], None),
    ("Rembourse-t-on PAT-0002 ?", ["verifier_droits_cnam"], None),
    ("Comparer les garanties pour PAT-0003", ["comparer_garanties"], None),
    ("Public ou privé : quelle est la filière la moins chère pour PAT-0001 ?", ["comparer_garanties"], None),
    ("Historique CNAM de PAT-0001", ["historique_cnam"], None),
    ("Feuilles de soins de PAT-0001 en 2026", ["historique_cnam"], None),
    ("Quels sont les antécédents de PAT-0002 ?", ["historique_cnam"], None),
    ("Historique CNAM", [], None),
    ("Quel diagnostic pour PAT-0001 ?", [], None),
]


def _verifier(dialogue, gw, login, phrase, outils, action):
    evenements = dialogue(login).dire(phrase)
    assert outils_appeles(evenements) == outils, phrase
    proposees = actions(evenements)
    assert [a["outil"] for a in proposees] == ([action] if action else []), phrase
    assert texte(evenements).strip(), "toujours une réponse"
    assert monde.requetes_modifiantes(gw) == [], "rien n'est modifié sans confirmation"
    return evenements


@pytest.mark.parametrize("phrase, outils, action", PHRASES_PATIENT)
def test_phrases_patient(dialogue, gw, phrase, outils, action):
    _verifier(dialogue, gw, "ahmed", phrase, outils, action)


@pytest.mark.parametrize("phrase, outils, action", PHRASES_MEDECIN)
def test_phrases_medecin(dialogue, gw, phrase, outils, action):
    _verifier(dialogue, gw, "dr.chaabane", phrase, outils, action)


@pytest.mark.parametrize("phrase, outils, action", PHRASES_ADMIN)
def test_phrases_admin(dialogue, gw, phrase, outils, action):
    _verifier(dialogue, gw, "admin", phrase, outils, action)


def test_au_moins_15_phrases_par_role():
    assert min(len(PHRASES_PATIENT), len(PHRASES_MEDECIN), len(PHRASES_ADMIN)) >= 15


# ------------------------------------------------------------------ extraction des paramètres
def test_parametres_de_la_prise_de_rdv(dialogue, gw):
    evenements = dialogue("ahmed").dire("Réserve-moi une téléconsultation lundi")
    params = dict(gw.routes_monde["creneaux"].calls[0].request.url.params)
    assert params["date"] == "2026-12-14" and params["type"] == "TELECONSULTATION" and params["medecinId"] == "MED-001"
    assert actions(evenements)[0]["details"]["Type"] == "en téléconsultation"


def test_heure_demandee_respectee(dialogue):
    action = actions(dialogue("ahmed").dire("Je voudrais un rendez-vous avec le Dr Chaabane le 14/12 à 10h"))[0]
    assert action["details"]["Date"] == "lundi 14/12/2026 à 10:00"


def test_niveau_critique_seulement(dialogue, gw):
    dialogue("dr.chaabane").dire("Liste des patients critiques")
    assert texte(dialogue("dr.chaabane").dire("Liste des patients critiques")).count("- ") == 1


def test_acte_et_periode_extraits(dialogue, gw):
    dialogue("admin").dire("PAT-0001 est-il couvert pour un acte K 20 ?")
    assert "<cnam:lettreCle>K</cnam:lettreCle><cnam:coefficient>20</cnam:coefficient>" in \
        gw.routes_monde["soap"].calls.last.request.content.decode()
    dialogue("admin").dire("Feuilles de soins de PAT-0001 en 2026")
    assert "<cnam:dateDebut>2026-01-01</cnam:dateDebut><cnam:dateFin>2026-12-31</cnam:dateFin>" in \
        gw.routes_monde["soap"].calls.last.request.content.decode()


def test_refus_medical_explicite(dialogue):
    reponse = texte(dialogue("ahmed").dire("Est-ce grave si ma tension est à 16 ?"))
    assert "aucun conseil médical" in reponse and "médecin" in reponse


# ------------------------------------------------------------------ suites de conversation
def test_prends_le_premier_apres_les_creneaux(dialogue, gw):
    d = dialogue("ahmed")
    d.dire("Quels créneaux sont libres demain avec mon médecin ?")
    evenements = d.dire("prends le premier")
    assert outils_appeles(evenements) == ["prendre_rdv"]
    assert actions(evenements)[0]["details"]["Créneau"] == "CRN-20261210-001-0900"


def test_celui_de_10h_apres_les_creneaux(dialogue):
    d = dialogue("ahmed")
    d.dire("Quels créneaux sont libres demain avec mon médecin ?")
    assert actions(d.dire("celui de 10h"))[0]["details"]["Créneau"] == "CRN-20261210-001-1000"


def test_et_samedi(dialogue, gw):
    d = dialogue("ahmed")
    d.dire("Quels créneaux sont libres demain avec le Dr Haddad ?")
    evenements = d.dire("et samedi ?")
    assert outils_appeles(evenements) == ["creneaux_disponibles"]
    params = dict(gw.routes_monde["creneaux"].calls.last.request.url.params)
    assert params["date"] == "2026-12-12" and params["medecinId"] == "MED-002"


def test_resous_la_premiere_apres_la_liste(dialogue):
    d = dialogue("dr.chaabane")
    d.dire("Quelles alertes ne sont pas résolues ?")
    assert actions(d.dire("résous la première"))[0]["details"]["Alerte"] == "ALR-2026-000318"


def test_et_pour_un_autre_patient(dialogue, gw):
    d = dialogue("admin")
    d.dire("Vérifier les droits CNAM de PAT-0002")
    evenements = d.dire("et pour PAT-0003 ?")
    assert outils_appeles(evenements) == ["verifier_droits_cnam"]
    assert "PAT-0003" in texte(evenements)


def test_reponse_envoyee_par_morceaux(dialogue):
    evenements = dialogue("ahmed").dire("Quelles sont mes ordonnances actives ?")
    assert [n for n, _ in evenements][0] == "meta" and [n for n, _ in evenements][-1] == "fin"
    assert sum(1 for n, _ in evenements if n == "texte") > 3
