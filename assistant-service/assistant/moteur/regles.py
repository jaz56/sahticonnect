"""Mode règles : reconnaissance d'intentions en français par mots-clés, sans modèle de langage (démo hors ligne).

Mêmes outils, mêmes contrôles de rôle et mêmes confirmations que le mode IA (``ExecuteurOutils``). Les réponses
sont construites uniquement à partir des résultats des outils (``Outil.resumer``). Une petite mémoire de
conversation permet les suites naturelles : « et demain ? », « prends le premier », « relance-le ».
Le mode règles ne cherche JAMAIS d'intention dans un résultat d'outil (seulement dans le message de l'utilisateur).
"""

from __future__ import annotations

import asyncio
import re
from collections.abc import AsyncIterator, Callable
from datetime import datetime

from ..securite.jetons import ADMIN, MEDECIN, PATIENT, Utilisateur
from .. import langage
from ..formats import heure as heure_de
from ..outils.base import ExecuteurOutils, ResultatOutil
from . import evenements as ev
from . import extraction as x
from .conversations import Conversation
from .suggestions import presentation

SANTE = (r"(medicament|traitement|dose|posologie|comprime|symptome|douleur|\bmal (a|au|aux|de)\b|fievre|tension|"
         r"diabete|glycemie|insuline|essouffl|palpitation|vertige|malaise|sante|maladie|toux)")
CONSEIL = (r"(dois-je|devrais-je|faut-il|puis-je|je peux|peut-on|est-ce (que c'est )?grave|c'est grave|est-ce normal|"
           r"c'est normal|conseill|recommand|que faire|quoi faire|que prendre|quoi prendre|augmenter|diminuer|"
           r"arreter|doubler|remplacer|interpret)")
REFUS_MEDICAL = ("Je ne donne aucun conseil médical, aucun diagnostic ni aucune interprétation clinique. "
                 "{suite}")
SUITE_REFUS = {PATIENT: "Pour toute question sur votre santé ou votre traitement, contactez votre médecin "
                        "(ou le 190 en cas d'urgence). Je peux en revanche vous aider à prendre un rendez-vous.",
               MEDECIN: "La décision clinique vous appartient ; je peux vous présenter les données du patient "
                        "(constantes, alertes, traitements) telles que les services les fournissent.",
               ADMIN: "Je peux vous aider sur les prises en charge et le dossier CNAM."}


def _a(motif: str, t: str) -> bool:
    return re.search(motif, t) is not None


class MoteurRegles:
    def __init__(self, executeur: ExecuteurOutils, horloge: Callable[[], datetime], delai_morceaux_ms: int = 0) -> None:
        self._executeur = executeur
        self._horloge = horloge
        self._delai = delai_morceaux_ms / 1000

    # ------------------------------------------------------------------ point d'entrée
    async def repondre(self, utilisateur: Utilisateur, conversation: Conversation, message: str) -> AsyncIterator[ev.Evenement]:
        evenements = await self._traiter(utilisateur, conversation, message)
        for e in evenements:
            if e.nom == "texte":
                # réponse envoyée par morceaux (une ligne à la fois), comme un flux de modèle
                for morceau in re.findall(r"[^\n]*\n|[^\n]+$", e.donnees["texte"]):
                    yield ev.texte(morceau)
                    if self._delai:
                        await asyncio.sleep(self._delai)
            else:
                yield e

    async def _traiter(self, u: Utilisateur, conv: Conversation, message: str) -> list[ev.Evenement]:
        t = x.normaliser(message)
        role = u.role_principal
        if re.fullmatch(r"(oui|ok|okay|d'accord|vas-y|go|confirme|je confirme|valide|je valide|c'est bon)[ !.]*", t):
            return [ev.texte("Pour votre sécurité, une action n'est exécutée qu'avec le bouton « Confirmer » de sa carte, "
                             "jamais par un message.")]
        if _a(r"diagnosti", t) or (_a(SANTE, t) and _a(CONSEIL, t)):
            return [ev.texte(REFUS_MEDICAL.format(suite=SUITE_REFUS[role]))]
        if re.fullmatch(r"(merci|merci beaucoup|parfait|super|tres bien)[ !.]*", t):
            return [ev.texte("Avec plaisir.")]
        intention = self._intention(role, t, message, conv)
        if intention is None:
            if re.match(r"(bonjour|bonsoir|salut|hello|aide|help\b|que (sais|peux)-tu faire|qu'est-ce que tu (sais|peux) faire)", t):
                return [ev.texte(presentation(role))]
            return [ev.texte("Je n'ai pas compris votre demande. " + presentation(role))]
        conv.contexte["intention"] = intention
        return await getattr(self, f"_{intention}")(u, conv, message, t)

    # ------------------------------------------------------------------ intentions
    def _intention(self, role: str, t: str, message: str, conv: Conversation) -> str | None:
        if role == PATIENT:
            if _a(r"\b(annul|decommand|supprim|desist)", t):
                return "annuler_rdv"
            if x.creneaux(message) or _a(r"\b(prend|prenez|reserv|fixer|programm|planifi|book)", t) or (
                    _a(r"\b(je veux|je voudrais|j'aimerais|il me faut|besoin d'un|souhaite)", t)
                    and _a(r"\b(rdv|rendez|consultation|creneau|voir (le|un|une) (dr|docteur|medecin))", t)):
                return "prendre_rdv"
            if _a(r"\b(creneau|creneaux|disponib|dispo|libre|de la place)", t) or _a(r"quand (puis-je|peut-on|pourrais-je)", t):
                return "creneaux"
            if _a(r"\b(ambulance|samu|amb-|mission|secours)", t):
                return "ambulance"
            if _a(r"\b(ordonnance|medicament|prescri|traitement)", t):
                return "ordonnances"
            if _a(r"\b(rdv|rendez|consultation|agenda|planning)", t):
                return "prochains_rdv"
        elif role == MEDECIN:
            if _a(r"\b(resou|clotur|ferm|acquitt|marqu\w* (comme )?resolu|classer)", t):
                return "resoudre_alerte"
            if _a(r"\balerte", t):
                return "alertes"
            if _a(r"\b(risque|critique|surveill|prioritair|instable|danger|urgen|eleve|en premier)", t):
                return "risque"
            if _a(r"\b(resume|synthese|dossier|fiche|constante|etat|point sur|nouvelles|comment va|vue|profil|"
                  r"traitement|patient)", t) or x.patients(message):
                return "resume"
        elif role == ADMIN:
            if _a(r"\b(relanc|rejou|reessa|redemarr|reprend|retry)", t):
                return "relancer"
            if _a(r"\b(compar|garantie|moins cher|meilleure filiere)", t) or _a(r"public.*priv|priv.*public", t):
                return "comparer"
            if _a(r"\b(historique|antecedent|soins passes|feuilles? de soins)", t):
                return "historique"
            # « prises en charge » au pluriel, ou avec « échec » / une référence WF- : le suivi des alertes,
            # pas la couverture CNAM (« prise en charge » au sens des droits)
            if x.workflows(message):
                return "detail"
            if _a(r"\bprises en charge\b", t) or (_a(r"\bprises? en charge\b", t)
                                                 and _a(r"\b(echec|echoue|erreur|bloque|panne)", t)):
                return "echecs"
            if _a(r"\b(droit|couvert|couverture|eligib|vignette|prise? en charge|assure|rembourse)", t):
                return "droits"
            if x.workflows(message) or _a(r"\b(detail|etapes?|pourquoi)\b", t):
                return "detail"
            if _a(r"\b(echec|echoue|erreur|bloque|plante|rate|panne|failed|workflow)", t):
                return "echecs"
        # suite de la conversation : « et demain ? », « et pour PAT-0003 ? », « le deuxième »
        precedente = conv.contexte.get("intention")
        aujourdhui = self._horloge().date()
        if (role == PATIENT and precedente == "creneaux" and conv.contexte.get("creneaux")
                and (x.rang(message) is not None or x.heure(message)) and not x.dates(message, aujourdhui)):
            return "prendre_rdv"           # « celui de 10h », « le deuxième » après une liste de créneaux
        if precedente and (x.dates(message, self._horloge().date()) or x.heure(message) or x.patients(message)
                           or x.rang(message) is not None or x.workflows(message) or x.alertes(message)):
            return precedente
        return None

    # ------------------------------------------------------------------ outils
    async def _outil(self, u: Utilisateur, nom: str, parametres: dict, evenements: list[ev.Evenement],
                     texte: bool = True) -> ResultatOutil:
        """Appelle l'outil, ajoute outil_appele, le texte (résumé ou erreur) et action_proposee."""
        r = await self._executeur.appeler(u, nom, parametres)
        if r.appel:
            evenements.append(ev.outil_appele(r.appel))
        if not r.ok:
            evenements.append(ev.texte(self._texte_erreur(r)))
        elif r.action is not None:
            evenements.append(ev.texte(f"Je vous propose : {r.action.resume}.\nRien n'est modifié tant que vous "
                                       "n'avez pas cliqué sur « Confirmer » (valable 5 minutes)."))
            evenements.append(ev.action_proposee(r.action))
        elif texte:
            outil = self._executeur.outil(u, nom)
            evenements.append(ev.texte(langage.clair(outil.resumer(r.donnees, r.parametres))))
        return r

    @staticmethod
    def _texte_erreur(r: ResultatOutil) -> str:
        """Erreur en langage clair (le code et le service restent dans outil_appele, pour le mode technique)."""
        return langage.texte_erreur(r.erreur["code"], r.erreur["message"], r.appel["service"] if r.appel else None)

    @staticmethod
    def _choisir(liste: list, message: str, defaut_premier: bool = False):
        rang = x.rang(message)
        if rang is not None and liste and -len(liste) <= rang < len(liste):
            return liste[rang]
        if defaut_premier and liste:
            return liste[0]
        if len(liste) == 1 and re.search(r"\b(le|la|celui|celle|ce|cet|cette|l')\b", x.normaliser(message)):
            return liste[0]
        return None

    # ------------------------------------------------------------------ PATIENT
    async def _prochains_rdv(self, u, conv, message, t):
        evenements: list[ev.Evenement] = []
        r = await self._outil(u, "mes_prochains_rdv", {}, evenements)
        if r.ok:
            conv.contexte["rdv"] = [rdv["id"] for rdv in r.donnees["rendezVous"]]
        return evenements

    def _parametres_creneaux(self, conv, message) -> dict:
        jours = x.dates(message, self._horloge().date())
        # suite de conversation (« et samedi ? ») : même médecin que la recherche précédente
        medecin = x.medecin(message) or (conv.contexte.get("medecin") if conv.contexte.get("intention") in
                                         ("creneaux", "prendre_rdv") else None)
        parametres = {"medecin": medecin, "date": jours[0].isoformat() if jours else None,
                      "type": x.type_consultation(message), "heure": x.heure(message)}
        return {k: v for k, v in parametres.items() if v is not None}

    async def _creneaux(self, u, conv, message, t):
        evenements: list[ev.Evenement] = []
        r = await self._outil(u, "creneaux_disponibles", self._parametres_creneaux(conv, message), evenements)
        if r.ok:
            conv.contexte.update(creneaux=r.donnees["creneaux"], medecin=r.donnees["medecin"]["id"])
            if r.donnees["creneaux"]:
                evenements.append(ev.texte("\nPour réserver, dites par exemple « prends le premier » ou "
                                           "« celui de " + heure_de(r.donnees["creneaux"][0]["debut"]) + " »."))
        return evenements

    async def _prendre_rdv(self, u, conv, message, t):
        evenements: list[ev.Evenement] = []
        motif = x.commentaire(message)
        type_ = x.type_consultation(message)
        ids = x.creneaux(message)
        creneau = ids[0] if ids else None
        nouveaux_criteres = x.dates(message, self._horloge().date()) or x.medecin(message)
        if creneau is None and not nouveaux_criteres and conv.contexte.get("creneaux"):
            listes = conv.contexte["creneaux"]
            h = x.heure(message)
            choisi = next((c for c in listes if heure_de(c["debut"]) == h), None) if h else self._choisir(listes, message)
            creneau = choisi["id"] if choisi else None
        if creneau is None:
            # recherche d'abord le créneau : premier libre (ou à l'heure demandée) chez le médecin, à la date demandée
            r = await self._outil(u, "creneaux_disponibles", self._parametres_creneaux(conv, message), evenements,
                                  texte=False)
            if not r.ok:
                return evenements
            conv.contexte.update(creneaux=r.donnees["creneaux"], medecin=r.donnees["medecin"]["id"])
            libres = r.donnees["creneaux"]
            if not libres:
                outil = self._executeur.outil(u, "creneaux_disponibles")
                evenements.append(ev.texte(langage.clair(outil.resumer(r.donnees, r.parametres))
                                           + " Essayez une autre date (ex. « et lundi ? »)."))
                return evenements
            h = x.heure(message)
            choisi = next((c for c in libres if heure_de(c["debut"]) == h), libres[0])
            creneau = choisi["id"]
            if len(libres) > 1 and (h is None or heure_de(choisi["debut"]) != h):
                autres = ", ".join(heure_de(c["debut"]) for c in libres[1:6])
                evenements.append(ev.texte(f"Premier créneau libre : {heure_de(choisi['debut'])} "
                                           f"(autres horaires : {autres}).\n"))
        parametres = {"creneauId": creneau}
        if type_:
            parametres["type"] = type_
        if motif:
            parametres["motif"] = motif
        await self._outil(u, "prendre_rdv", parametres, evenements)
        return evenements

    async def _annuler_rdv(self, u, conv, message, t):
        evenements: list[ev.Evenement] = []
        ids = x.rendez_vous(message)
        cible = ids[0] if ids else None
        if cible is None:
            r = await self._outil(u, "mes_prochains_rdv", {}, evenements, texte=False)
            if not r.ok:
                return evenements
            rdvs = [rdv["id"] for rdv in r.donnees["rendezVous"]]
            conv.contexte["rdv"] = rdvs
            if not rdvs:
                evenements.append(ev.texte("Vous n'avez aucun rendez-vous à venir à annuler."))
                return evenements
            cible = self._choisir(rdvs, message, defaut_premier=len(rdvs) == 1 or _a(r"\bprochain", t))
            if cible is None:
                outil = self._executeur.outil(u, "mes_prochains_rdv")
                evenements.append(ev.texte(langage.clair(outil.resumer(r.donnees, r.parametres))
                                           + "\nLequel voulez-vous annuler (ex. « annule le premier ») ?"))
                return evenements
        await self._outil(u, "annuler_rdv", {"rendezVousId": cible}, evenements)
        return evenements

    async def _ordonnances(self, u, conv, message, t):
        evenements: list[ev.Evenement] = []
        await self._outil(u, "mes_ordonnances_actives", {}, evenements)
        return evenements

    async def _ambulance(self, u, conv, message, t):
        # mission citée (AMB-…), sinon la mission en cours du patient connecté
        ids = x.missions(message)
        evenements: list[ev.Evenement] = []
        await self._outil(u, "suivi_ambulance", {"missionId": ids[0]} if ids else {}, evenements)
        return evenements

    # ------------------------------------------------------------------ MEDECIN
    def _patient_cite(self, conv, message, memoriser: bool = True) -> str | None:
        ids = x.patients(message)
        patient = ids[0] if ids else x.noms_propres(message)
        if patient and memoriser:
            conv.contexte["patient"] = patient
        return patient

    async def _risque(self, u, conv, message, t):
        niveau = "CRITIQUE" if _a(r"critique", t) and not _a(r"elev", t) else "MODERE" if _a(r"modere", t) else "ELEVE"
        evenements: list[ev.Evenement] = []
        await self._outil(u, "patients_a_risque", {"niveauMinimum": niveau}, evenements)
        return evenements

    async def _alertes(self, u, conv, message, t):
        evenements: list[ev.Evenement] = []
        patient = self._patient_cite(conv, message)
        r = await self._outil(u, "alertes_non_resolues", {"patient": patient} if patient else {}, evenements)
        if r.ok:
            conv.contexte["alertes"] = [a["id"] for a in r.donnees["alertes"]]
        return evenements

    async def _resoudre_alerte(self, u, conv, message, t):
        ids = x.alertes(message)
        cible = ids[0] if ids else self._choisir(conv.contexte.get("alertes", []), message)
        if cible is None:
            evenements = await self._alertes(u, conv, "", t)
            evenements.append(ev.texte("\nPrécisez l'alerte à résoudre, par exemple « résous l'alerte ALR-2026-000318 »."))
            return evenements
        evenements: list[ev.Evenement] = []
        parametres = {"alerteId": cible}
        commentaire = x.commentaire(message)
        if commentaire:
            parametres["commentaire"] = commentaire
        await self._outil(u, "resoudre_alerte", parametres, evenements)
        return evenements

    async def _resume(self, u, conv, message, t):
        patient = self._patient_cite(conv, message) or conv.contexte.get("patient")
        if not patient:
            return [ev.texte("De quel patient s'agit-il ? Indiquez son identifiant (PAT-0001) ou son nom.")]
        evenements: list[ev.Evenement] = []
        await self._outil(u, "resume_patient", {"patient": patient}, evenements)
        return evenements

    # ------------------------------------------------------------------ ADMIN
    async def _echecs(self, u, conv, message, t):
        evenements: list[ev.Evenement] = []
        r = await self._outil(u, "workflows_en_echec", {}, evenements)
        if r.ok:
            conv.contexte["workflows"] = [wf["id"] for wf in r.donnees["workflows"]]
            if r.donnees["workflows"]:
                evenements.append(ev.texte("\nPour relancer : « relance la prise en charge WF-… » ou « relance la première »."))
        return evenements

    def _workflow_cite(self, conv, message) -> str | None:
        ids = x.workflows(message)
        return ids[0] if ids else self._choisir(conv.contexte.get("workflows", []), message)

    async def _detail(self, u, conv, message, t):
        cible = self._workflow_cite(conv, message)
        if cible is None:
            return await self._echecs(u, conv, message, t)
        evenements: list[ev.Evenement] = []
        await self._outil(u, "detail_workflow", {"workflowId": cible}, evenements)
        return evenements

    async def _relancer(self, u, conv, message, t):
        cible = self._workflow_cite(conv, message)
        evenements: list[ev.Evenement] = []
        if cible is None:
            r = await self._outil(u, "workflows_en_echec", {}, evenements, texte=False)
            if not r.ok:
                return evenements
            ids = [wf["id"] for wf in r.donnees["workflows"]]
            conv.contexte["workflows"] = ids
            if len(ids) != 1:
                outil = self._executeur.outil(u, "workflows_en_echec")
                evenements.append(ev.texte(langage.clair(outil.resumer(r.donnees, r.parametres))
                                           + ("\nLequel voulez-vous relancer (ex. « relance le premier ») ?" if ids else "")))
                return evenements
            cible = ids[0]
        await self._outil(u, "relancer_workflow", {"workflowId": cible}, evenements)
        return evenements

    def _patient_cnam(self, conv, message) -> str | None:
        ids = x.patients(message)
        if ids:
            conv.contexte["patient"] = ids[0]
            return ids[0]
        patient = conv.contexte.get("patient")
        return patient if patient and re.fullmatch(r"PAT-\d{4}", patient) else None

    async def _cnam(self, u, conv, message, outil: str, parametres: dict):
        patient = self._patient_cnam(conv, message)
        if patient is None:
            return [ev.texte("Pour quel patient ? Indiquez son identifiant (PAT-0001 à PAT-0005).")]
        evenements: list[ev.Evenement] = []
        await self._outil(u, outil, {"patientId": patient, **parametres}, evenements)
        return evenements

    async def _droits(self, u, conv, message, t):
        acte = x.acte(message)
        return await self._cnam(u, conv, message, "verifier_droits_cnam",
                                {"lettreCle": acte[0], "coefficient": acte[1]} if acte else {})

    async def _comparer(self, u, conv, message, t):
        acte = x.acte(message)
        return await self._cnam(u, conv, message, "comparer_garanties",
                                {"lettreCle": acte[0], "coefficient": acte[1]} if acte else {})

    async def _historique(self, u, conv, message, t):
        debut, fin = x.periode(message, self._horloge().date())
        parametres = {k: v.isoformat() for k, v in (("dateDebut", debut), ("dateFin", fin)) if v}
        return await self._cnam(u, conv, message, "historique_cnam", parametres)
