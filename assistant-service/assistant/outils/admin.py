"""Outils du rôle ADMIN : REST orchestrateur-service (/api/orchestrateur) et SOAP dossier-cnam-service (/api/cnam/ws)."""

from __future__ import annotations

from datetime import date as Date
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from .. import formats as f
from .. import langage as l
from ..clients import soap
from ..securite.jetons import ADMIN
from .base import AucunParametre, Contexte, ErreurOutil, Outil, Proposition

ROLES = frozenset({ADMIN})
WORKFLOW = r"^WF-\d{4}-\d{6}$"
PATIENT = r"^PAT-\d{4}$"
LettreCle = Literal["C", "CS", "V", "K", "B", "Z"]


class _OutilOrchestrateur(Outil):
    roles = ROLES
    service = "orchestrateur"
    protocole = "REST"


class _OutilCnam(Outil):
    roles = ROLES
    service = "dossier-cnam"
    protocole = "SOAP"


def _etape_echouee(wf: dict) -> dict | None:
    echecs = [e for e in wf.get("etapes", []) if e["statut"] == "ECHEC"]
    return echecs[-1] if echecs else None


# ---------------------------------------------------------------- workflows_en_echec
class WorkflowsEnEchec(_OutilOrchestrateur):
    nom = "workflows_en_echec"
    description = "Liste les prises en charge (workflows d'alerte) à l'état ECHEC (étape en échec et motif), le plus récent en premier."
    Parametres = AucunParametre

    async def executer(self, ctx: Contexte, p) -> dict:
        workflows = await ctx.orchestrateur().get("/workflows", {"etat": "ECHEC"}) or []
        return {"workflows": [{
            "id": wf["id"], "patientId": wf["patientId"], "niveau": wf["niveau"], "etapeEnEchec": wf.get("etapeEnEchec"),
            "enCours": wf.get("enCours", False), "dateCreation": wf["dateCreation"],
            "motif": (_etape_echouee(wf) or {}).get("message"),
            "typeIntervention": wf.get("typeIntervention")} for wf in workflows]}

    def resumer(self, donnees: dict, p) -> str:
        workflows = donnees["workflows"]
        if not workflows:
            return "Aucune prise en charge en échec."
        lignes = [f"{f.pluriel(len(workflows), 'prise en charge', 'prises en charge')} en échec :"]
        for wf in workflows:
            lignes.append(f"- {wf['id']} ({wf['patientId']}, alerte {l.CODES.get(wf['niveau'], wf['niveau'])}, "
                          f"{f.date_heure(wf['dateCreation'])}) : étape {l.etape(wf.get('etapeEnEchec'))}, "
                          f"{l.motif_echec(wf.get('etapeEnEchec'), wf)}")
        return "\n".join(lignes)


# ---------------------------------------------------------------- detail_workflow
class ParamWorkflow(BaseModel):
    model_config = ConfigDict(extra="forbid")
    workflowId: str = Field(pattern=WORKFLOW, description="Workflow (WF-AAAA-NNNNNN)")


class DetailWorkflow(_OutilOrchestrateur):
    nom = "detail_workflow"
    description = "Détail d'un workflow : état, couverture, intervention, facturation et toutes ses étapes."
    Parametres = ParamWorkflow

    async def executer(self, ctx: Contexte, p: ParamWorkflow) -> dict:
        return {"workflow": await ctx.orchestrateur().get(f"/workflows/{p.workflowId}")}

    def resumer(self, donnees: dict, p) -> str:
        wf = donnees["workflow"]
        etat = "en échec" if wf["etat"] == "ECHEC" else l.ETAPES.get(wf["etat"], wf["etat"]).lower()
        lignes = [f"Prise en charge {wf['id']} ({wf['patientId']}, alerte {l.CODES.get(wf['niveau'], wf['niveau'])} "
                  f"{wf['alerteId']}) : {etat}"
                  + (f" à l'étape {l.etape(wf['etapeEnEchec'])}" if wf.get("etapeEnEchec") else "")
                  + (" (en cours)" if wf.get("enCours") else "") + "."]
        if wf.get("typeIntervention"):
            lignes.append(f"Intervention : {l.CODES.get(wf['typeIntervention'], wf['typeIntervention'])}"
                          + (f" {wf['referenceExterne']}" if wf.get("referenceExterne") else "")
                          + (f", facturation {l.CODES.get(wf['statutFacturation'], wf['statutFacturation'])}"
                             if wf.get("statutFacturation") else "") + ".")
        if wf.get("montantTotal") is not None:
            lignes.append(f"Montant : {f.montant(wf['montantTotal'])} (CNAM {f.montant(wf.get('partCNAM'))}, "
                          f"patient {f.montant(wf.get('partPatient'))}).")
        lignes.append("Étapes :")
        for e in wf.get("etapes", []):
            type_ = " (annulation)" if e.get("type") == "COMPENSATION" else ""
            statut = l.STATUTS_ETAPE.get(e["statut"], e["statut"])
            detail = f", {l.motif_echec(e['nom'], wf)}" if e["statut"] == "ECHEC" and e.get("type") != "COMPENSATION" else ""
            tentatives = f" ({e['tentative']} tentatives)" if (e.get("tentative") or 1) > 1 else ""
            lignes.append(f"- {l.ETAPES.get(e['nom'], e['nom'])}{type_} : {statut}{tentatives}{detail}")
        return "\n".join(lignes)


# ---------------------------------------------------------------- relancer_workflow (action)
class RelancerWorkflow(_OutilOrchestrateur):
    nom = "relancer_workflow"
    action = True
    description = ("ACTION : propose la relance d'une prise en charge (workflow) en ECHEC (seules les étapes manquantes sont rejouées). "
                   "Rien n'est relancé tant que l'utilisateur n'a pas cliqué sur « Confirmer ».")
    Parametres = ParamWorkflow

    async def preparer(self, ctx: Contexte, p: ParamWorkflow) -> Proposition:
        wf = await ctx.orchestrateur().get(f"/workflows/{p.workflowId}")
        if wf["etat"] != "ECHEC" or wf.get("enCours"):
            raise ErreurOutil("WORKFLOW_NON_RELANCABLE", f"La prise en charge {p.workflowId} n'est pas en échec"
                              + (" (elle est en cours)" if wf.get("enCours") else "")
                              + " : seule une prise en charge en échec, à l'arrêt, peut être relancée")
        echec = _etape_echouee(wf) or {}
        details = {"Prise en charge": p.workflowId, "Patient": wf["patientId"],
                   "Alerte": f"{l.CODES.get(wf['niveau'], wf['niveau'])} ({wf['alerteId']})",
                   "Étape en échec": l.ETAPES.get(wf.get("etapeEnEchec") or "", "inconnue")}
        if echec:
            details["Motif"] = l.majuscule(l.motif_echec(wf.get("etapeEnEchec"), wf)) + "."
        return Proposition(f"Relancer la prise en charge {p.workflowId} ({wf['patientId']}) à partir de l'étape "
                           f"{l.etape(wf.get('etapeEnEchec'))}", details, {"workflowId": p.workflowId})

    async def executer(self, ctx: Contexte, p: ParamWorkflow) -> dict:
        return {"workflow": await ctx.orchestrateur().post(f"/workflows/{p.workflowId}/relancer")}

    def message_succes(self, donnees: dict, parametres: dict) -> str:
        wf = donnees["workflow"]
        return (f"Relance de la prise en charge {wf['id']} acceptée ; suivez sa progression dans "
                "« Prises en charge » ou demandez son détail.")


# ---------------------------------------------------------------- SOAP : utilitaires
async def _assure(ctx: Contexte, patient_id: str) -> dict:
    """consulterHistorique sans dates : identité et vignette de l'assuré (même démarche que l'orchestrateur)."""
    reponse = await ctx.soap().appeler("consulterHistorique", soap.element("identifiantPatient", patient_id))
    return reponse


class ParamPatientCnam(BaseModel):
    model_config = ConfigDict(extra="forbid")
    patientId: str = Field(pattern=PATIENT, description="Identifiant patient (PAT-0001)")


class ParamDroits(ParamPatientCnam):
    lettreCle: LettreCle = Field("C", description="Lettre-clé de l'acte (C, CS, V, K, B, Z) ; défaut C")
    coefficient: float = Field(1, gt=0, le=1000, description="Coefficient de l'acte ; défaut 1")


# ---------------------------------------------------------------- verifier_droits_cnam
class VerifierDroitsCnam(_OutilCnam):
    nom = "verifier_droits_cnam"
    description = ("Vérifie les droits CNAM d'un patient pour un acte (SOAP consulterHistorique pour la vignette, "
                   "puis verifierDroitsCNAM) : couverture, taux, montant estimé, parts CNAM et patient.")
    Parametres = ParamDroits

    async def executer(self, ctx: Contexte, p: ParamDroits) -> dict:
        assure = (await _assure(ctx, p.patientId))["assure"]
        reponse = await ctx.soap().appeler("verifierDroitsCNAM", soap.element("identifiantPatient", p.patientId)
                                           + soap.element("codeVignetteCNAM", assure["codeVignetteCNAM"])
                                           + soap.bloc("acte", soap.acte(p.lettreCle, p.coefficient)))
        return {"acte": f"{p.lettreCle} {f.nombre(p.coefficient)}", **reponse}

    def resumer(self, donnees: dict, p) -> str:
        a, c = donnees["assure"], donnees["couverture"]
        couvert = c["couvert"] == "true"
        texte = (f"{a['prenom']} {a['nom']} ({a['identifiantPatient']}), vignette {a['codeVignetteCNAM']} valable jusqu'au "
                 f"{f.date_courte(a['dateFinValidite'])}, filière {l.CODES.get(a['filiere'], a['filiere'])}"
                 + (", APCI" if a.get("apci") == "true" else "") + ".\n")
        texte += (f"Acte {donnees['acte']} : {'couvert' if couvert else 'NON couvert'}, taux {c['tauxRemboursement']} %"
                  + (f" ({c['motif']})" if c.get("motif") else "") + ".\n")
        texte += (f"Montant estimé {f.montant(donnees['montantEstime'])} : part CNAM {f.montant(donnees['partCNAMEstimee'])}, "
                  f"part patient {f.montant(donnees['partPatientEstimee'])}.")
        return texte


# ---------------------------------------------------------------- comparer_garanties
class ParamComparer(ParamPatientCnam):
    lettreCle: LettreCle = Field("CS", description="Lettre-clé de l'acte comparé ; défaut CS")
    coefficient: float = Field(1, gt=0, le=1000, description="Coefficient ; défaut 1")


class ComparerGaranties(_OutilCnam):
    nom = "comparer_garanties"
    description = ("Compare, pour un patient et un acte, la prise en charge en filière publique et en filière privée "
                   "(SOAP comparerGaranties) : parts CNAM et patient, différence, recommandation du service.")
    Parametres = ParamComparer

    async def executer(self, ctx: Contexte, p: ParamComparer) -> dict:
        acte = soap.bloc("actes", soap.acte(p.lettreCle, p.coefficient))
        prise_a = soap.element("libelle", "Filière publique") + soap.element("filiere", "PUBLIQUE") + acte
        prise_b = soap.element("libelle", "Filière privée") + soap.element("filiere", "PRIVEE") + acte
        reponse = await ctx.soap().appeler("comparerGaranties", soap.element("identifiantPatient", p.patientId)
                                           + soap.bloc("priseEnChargeA", prise_a) + soap.bloc("priseEnChargeB", prise_b))
        return {"patientId": p.patientId, "acte": f"{p.lettreCle} {f.nombre(p.coefficient)}", **reponse}

    def resumer(self, donnees: dict, p) -> str:
        lignes = [f"Comparaison pour {donnees['patientId']}, acte {donnees['acte']} :"]
        for cle in ("resultatA", "resultatB"):
            r = donnees[cle]
            lignes.append(f"- {r['libelle']} : total {f.montant(r['montantTotal'])}, taux {r['tauxApplique']} %, "
                          f"CNAM {f.montant(r['partCNAM'])}, patient {f.montant(r['partPatient'])}")
        lignes.append(f"Différence de part patient : {f.montant(donnees['differencePartPatient'])}. "
                      f"Recommandation de la CNAM : {donnees['recommandation']}.")
        return "\n".join(lignes)


# ---------------------------------------------------------------- historique_cnam
class ParamHistorique(ParamPatientCnam):
    dateDebut: Date | None = Field(None, description="Début de période (AAAA-MM-JJ), facultatif")
    dateFin: Date | None = Field(None, description="Fin de période (AAAA-MM-JJ), facultative")


class HistoriqueCnam(_OutilCnam):
    nom = "historique_cnam"
    description = "Historique des soins CNAM d'un patient (SOAP consulterHistorique), éventuellement sur une période."
    Parametres = ParamHistorique

    async def executer(self, ctx: Contexte, p: ParamHistorique) -> dict:
        if p.dateDebut and p.dateFin and p.dateDebut > p.dateFin:
            raise ErreurOutil("PERIODE_INVALIDE", "La date de début est après la date de fin")
        reponse = await ctx.soap().appeler("consulterHistorique", soap.element("identifiantPatient", p.patientId)
                                           + soap.element("dateDebut", p.dateDebut) + soap.element("dateFin", p.dateFin))
        entrees = sorted(reponse.get("entrees", []), key=lambda e: e["date"], reverse=True)
        return {"assure": reponse["assure"], "entrees": entrees}

    def resumer(self, donnees: dict, p) -> str:
        a, entrees = donnees["assure"], donnees["entrees"]
        if not entrees:
            return f"Aucun soin dans l'historique CNAM de {a['prenom']} {a['nom']} ({a['identifiantPatient']}) pour cette période."
        lignes = [f"Historique CNAM de {a['prenom']} {a['nom']} ({a['identifiantPatient']}), {f.pluriel(len(entrees), 'entrée')} :"]
        for e in entrees[:15]:
            actes = ", ".join(f"{x['lettreCle']} {f.nombre(x['coefficient'])}" for x in e.get("actes", []))
            feuille = f" [{e['numeroFeuilleSoins']}]" if e.get("numeroFeuilleSoins") else ""
            lignes.append(f"- {f.date_courte(e['date'])}, {e['etablissement']} : {e['diagnostic']} ({actes}){feuille}")
        return "\n".join(lignes)


OUTILS = [WorkflowsEnEchec(), DetailWorkflow(), RelancerWorkflow(), VerifierDroitsCnam(), ComparerGaranties(),
          HistoriqueCnam()]
