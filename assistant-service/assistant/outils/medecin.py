"""Outils du rôle MEDECIN : GraphQL, dashboard-medical-service (/api/graphql via la gateway).

Le niveau de chaque mesure (ConstanteVitale.niveau) et le niveau de risque viennent des services (telemetrie est la
seule source des seuils) : l'assistant les rapporte tels quels et ne recalcule jamais rien.
"""

from __future__ import annotations

import re

from pydantic import BaseModel, ConfigDict, Field

from .. import formats as f
from ..securite.jetons import MEDECIN
from .base import Contexte, ErreurOutil, Outil, Proposition

ROLES = frozenset({MEDECIN})
NIVEAUX_RISQUE = ["CRITIQUE", "ELEVE", "MODERE", "FAIBLE"]
CHAMPS_ALERTE = "id patientId niveau statut typeConstante valeur seuilFranchi message horodatage"


class _OutilDashboard(Outil):
    roles = ROLES
    service = "dashboard-medical"
    protocole = "GraphQL"


def _nom(p: dict) -> str:
    return f"{p.get('prenom', '')} {p.get('nom', '')}".strip()


def _indisponibles(indisponibles: list[str]) -> str:
    return (f"\nDonnées indisponibles : service {', '.join(indisponibles)} injoignable, ces informations ne sont pas "
            "affichées.") if indisponibles else ""


async def _patient_id(ctx: Contexte, recherche: str) -> str:
    """PAT-0001 tel quel ; sinon recherche par nom ou prénom dans la liste des patients suivis."""
    cle = recherche.strip().upper()
    if re.fullmatch(r"PAT-\d{4}", cle):
        return cle
    donnees, _ = await ctx.graphql().executer("query { patients { id nom prenom } }")
    mots = [m for m in recherche.lower().split() if len(m) > 2]
    trouves = [p for p in donnees["patients"] if any(m in _nom(p).lower() for m in mots)]
    if len(trouves) != 1:
        raise ErreurOutil("PATIENT_INTROUVABLE", f"Patient « {recherche} » introuvable ou ambigu : précisez PAT-…")
    return trouves[0]["id"]


# ---------------------------------------------------------------- resume_patient
class ParamPatient(BaseModel):
    model_config = ConfigDict(extra="forbid")
    patient: str = Field(min_length=3, max_length=60, description="Identifiant (PAT-0001) ou nom du patient")


class ResumePatient(_OutilDashboard):
    nom = "resume_patient"
    description = ("Vue consolidée d'un patient : profil, niveau de risque, couverture CNAM, dernières constantes "
                   "(avec le niveau détecté par la télémétrie), alertes et traitements en cours.")
    Parametres = ParamPatient
    REQUETE = """query ResumePatient($id: ID!) {
  patient(id: $id) {
    id nom prenom age pathologie service niveauRisque medecinReferent couvert tauxRemboursement
    constantes(limite: 30) { type valeur unite horodatage niveau }
    alertes { %s }
    traitements(actifs: true) { medicament posologie dateDebut dateFin prescripteur }
  }
}""" % CHAMPS_ALERTE

    async def executer(self, ctx: Contexte, p: ParamPatient) -> dict:
        patient_id = await _patient_id(ctx, p.patient)
        donnees, indisponibles = await ctx.graphql().executer(self.REQUETE, {"id": patient_id})
        patient = donnees.get("patient")
        if patient is None:
            raise ErreurOutil("PATIENT_INTROUVABLE", f"Aucun patient {patient_id}")
        constantes = patient.get("constantes")
        if constantes is not None:
            # dernière mesure de chaque type (la plus récente en premier dans la réponse)
            dernieres: dict[str, dict] = {}
            for c in constantes:
                dernieres.setdefault(c["type"], c)
            patient["constantes"] = list(dernieres.values())
        # alertes non résolues : nombre exact, puis les 10 plus récentes
        ouvertes = sorted((a for a in patient.pop("alertes") if a["statut"] != "RESOLUE"),
                          key=lambda a: a["horodatage"], reverse=True)
        patient["nombreAlertesNonResolues"] = len(ouvertes)
        patient["alertesNonResolues"] = ouvertes[:10]
        return {"patient": patient, "indisponibles": indisponibles}

    def resumer(self, donnees: dict, p) -> str:
        pt = donnees["patient"]
        lignes = [f"{_nom(pt)} ({pt['id']}), {pt.get('age', '?')} ans, {pt['pathologie']}, service {pt['service']}.",
                  f"Niveau de risque : {pt['niveauRisque']}. Médecin référent : {pt.get('medecinReferent') or 'non renseigné'}."]
        if pt.get("couvert") is not None:
            lignes.append(f"Couverture CNAM : {'ouverte' if pt['couvert'] else 'non couvert'}"
                          f"{', ' + str(pt['tauxRemboursement']) + ' %' if pt['couvert'] else ''}.")
        constantes = pt.get("constantes")
        if constantes:
            lignes.append("Dernières constantes :")
            for c in constantes:
                niveau = f" (niveau {c['niveau']})" if c.get("niveau") else ""
                lignes.append(f"- {f.CONSTANTES.get(c['type'], c['type'])} : {f.nombre(c['valeur'])} {c['unite']}"
                              f"{niveau}, {f.date_heure(c['horodatage'])}")
        elif constantes is not None:
            lignes.append("Aucune constante récente.")
        nombre = pt["nombreAlertesNonResolues"]
        lignes.append(f"Alertes non résolues : {nombre} (les plus récentes ci-dessous)." if nombre > 5 else
                      f"Alertes non résolues : {nombre}." if nombre else "Aucune alerte non résolue.")
        for a in pt["alertesNonResolues"][:5]:
            lignes.append(f"- {a['id']} {a['niveau']} {a['statut']} : {a['seuilFranchi']}, {f.date_heure(a['horodatage'])}")
        traitements = pt["traitements"]
        if traitements:
            lignes.append("Traitements en cours : " + "; ".join(f"{t['medicament']} ({t['posologie']})" for t in traitements) + ".")
        return "\n".join(lignes) + _indisponibles(donnees["indisponibles"])


# ---------------------------------------------------------------- patients_a_risque
class ParamRisque(BaseModel):
    model_config = ConfigDict(extra="forbid")
    niveauMinimum: str = Field("ELEVE", pattern=r"^(CRITIQUE|ELEVE|MODERE)$",
                               description="CRITIQUE, ELEVE (défaut : CRITIQUE et ELEVE) ou MODERE")


class PatientsARisque(_OutilDashboard):
    nom = "patients_a_risque"
    description = "Liste les patients dont le niveau de risque (calculé par le dashboard) atteint le niveau demandé."
    Parametres = ParamRisque
    REQUETE = "query { patients { id nom prenom age pathologie service niveauRisque alertes(statut: NOUVELLE) { id } } }"

    async def executer(self, ctx: Contexte, p: ParamRisque) -> dict:
        donnees, _ = await ctx.graphql().executer(self.REQUETE)
        seuil = NIVEAUX_RISQUE.index(p.niveauMinimum)
        retenus = [pt for pt in donnees["patients"] if NIVEAUX_RISQUE.index(pt["niveauRisque"]) <= seuil]
        retenus.sort(key=lambda pt: (NIVEAUX_RISQUE.index(pt["niveauRisque"]), pt["id"]))
        return {"niveauMinimum": p.niveauMinimum, "patients": [
            {**{k: pt[k] for k in ("id", "nom", "prenom", "age", "pathologie", "service", "niveauRisque")},
             "alertesNouvelles": len(pt["alertes"])} for pt in retenus]}

    def resumer(self, donnees: dict, p) -> str:
        patients = donnees["patients"]
        if not patients:
            return "Aucun patient à risque ELEVE ou CRITIQUE actuellement." if donnees["niveauMinimum"] == "ELEVE" \
                else f"Aucun patient au niveau {donnees['niveauMinimum']} ou au-dessus."
        lignes = [f"{f.pluriel(len(patients), 'patient')} à risque :"]
        for pt in patients:
            nouvelles = f", {f.pluriel(pt['alertesNouvelles'], 'alerte nouvelle')}" if pt["alertesNouvelles"] else ""
            lignes.append(f"- {pt['niveauRisque']} : {_nom(pt)} ({pt['id']}), {pt['pathologie']}{nouvelles}")
        return "\n".join(lignes)


# ---------------------------------------------------------------- alertes_non_resolues
class ParamAlertes(BaseModel):
    model_config = ConfigDict(extra="forbid")
    patient: str | None = Field(None, max_length=60, description="Identifiant ou nom du patient ; absent : tous les patients")


class AlertesNonResolues(_OutilDashboard):
    nom = "alertes_non_resolues"
    description = "Liste les alertes NOUVELLE ou PRISE_EN_CHARGE (non résolues), la plus récente en premier."
    Parametres = ParamAlertes
    CHAMPS = f"id nom prenom nouvelles: alertes(statut: NOUVELLE) {{ {CHAMPS_ALERTE} }} " \
             f"prises: alertes(statut: PRISE_EN_CHARGE) {{ {CHAMPS_ALERTE} }}"

    async def executer(self, ctx: Contexte, p: ParamAlertes) -> dict:
        if p.patient:
            patient_id = await _patient_id(ctx, p.patient)
            donnees, _ = await ctx.graphql().executer(f"query A($id: ID!) {{ patient(id: $id) {{ {self.CHAMPS} }} }}",
                                                      {"id": patient_id})
            patients = [donnees["patient"]] if donnees.get("patient") else []
        else:
            donnees, _ = await ctx.graphql().executer(f"query {{ patients {{ {self.CHAMPS} }} }}")
            patients = donnees["patients"]
        alertes = [{**a, "patient": _nom(pt)} for pt in patients for a in pt["nouvelles"] + pt["prises"]]
        alertes.sort(key=lambda a: a["horodatage"], reverse=True)
        return {"alertes": alertes[:20], "total": len(alertes)}

    def resumer(self, donnees: dict, p) -> str:
        alertes = donnees["alertes"]
        if not alertes:
            return "Aucune alerte non résolue."
        lignes = [f"{f.pluriel(donnees['total'], 'alerte non résolue', 'alertes non résolues')} :"]
        for a in alertes:
            lignes.append(f"- {a['id']} {a['niveau']} ({a['statut']}) : {a['patient']} ({a['patientId']}), "
                          f"{f.CONSTANTES.get(a['typeConstante'], a['typeConstante'])} {f.nombre(a['valeur'])}, "
                          f"{a['seuilFranchi']}, {f.date_heure(a['horodatage'])}")
        return "\n".join(lignes)


# ---------------------------------------------------------------- resoudre_alerte (action)
class ParamResoudre(BaseModel):
    model_config = ConfigDict(extra="forbid")
    alerteId: str = Field(pattern=r"^ALR-\d{4}-\d{6}$", description="Alerte à résoudre (ALR-AAAA-NNNNNN)")
    commentaire: str | None = Field(None, max_length=300, description="Commentaire de résolution, facultatif")


class ResoudreAlerte(_OutilDashboard):
    nom = "resoudre_alerte"
    action = True
    description = ("ACTION : propose de passer une alerte au statut RESOLUE. Rien n'est modifié tant que "
                   "l'utilisateur n'a pas cliqué sur « Confirmer ».")
    Parametres = ParamResoudre

    async def preparer(self, ctx: Contexte, p: ParamResoudre) -> Proposition:
        donnees, _ = await ctx.graphql().executer(f"query {{ patients {{ id nom prenom alertes {{ {CHAMPS_ALERTE} }} }} }}")
        trouvee = next(((pt, a) for pt in donnees["patients"] for a in pt["alertes"] if a["id"] == p.alerteId), None)
        if trouvee is None:
            raise ErreurOutil("ALERTE_INTROUVABLE", f"Aucune alerte {p.alerteId}")
        patient, alerte = trouvee
        if alerte["statut"] == "RESOLUE":
            raise ErreurOutil("ALERTE_DEJA_RESOLUE", f"L'alerte {p.alerteId} est déjà résolue")
        details = {"Alerte": p.alerteId, "Patient": f"{_nom(patient)} ({patient['id']})",
                   "Niveau": alerte["niveau"], "Statut actuel": alerte["statut"],
                   "Seuil franchi": alerte["seuilFranchi"], "Date": f.date_heure(alerte["horodatage"])}
        if p.commentaire:
            details["Commentaire"] = p.commentaire
        return Proposition(f"Résoudre l'alerte {alerte['niveau']} {p.alerteId} de {_nom(patient)}", details,
                           {"alerteId": p.alerteId, "commentaire": p.commentaire})

    async def executer(self, ctx: Contexte, p: ParamResoudre) -> dict:
        donnees, _ = await ctx.graphql().executer(
            "mutation R($id: ID!, $c: String) { resoudreAlerte(id: $id, commentaire: $c) { id statut patientId } }",
            {"id": p.alerteId, "c": p.commentaire or "Résolue avec l'assistant"})
        return {"alerte": donnees["resoudreAlerte"]}

    def message_succes(self, donnees: dict, parametres: dict) -> str:
        a = donnees["alerte"]
        return f"Alerte {a['id']} de {a['patientId']} passée au statut {a['statut']} ; le niveau de risque est recalculé."


OUTILS = [ResumePatient(), PatientsARisque(), AlertesNonResolues(), ResoudreAlerte()]
