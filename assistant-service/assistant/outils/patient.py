"""Outils du rôle PATIENT : REST, portail-patient-service (/api/portail via la gateway).

Aucun de ces outils ne prend d'identifiant patient en paramètre : le patient est TOUJOURS celui du jeton
(claim patient_id). La gateway ajoute de toute façon X-Patient-Id et le portail refuse (403) les données d'un autre.
"""

from __future__ import annotations

import re
from datetime import date as Date, datetime, timedelta
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from .. import formats as f
from ..securite.jetons import PATIENT
from .base import AucunParametre, Contexte, ErreurOutil, Outil, Proposition

ROLES = frozenset({PATIENT})
CRENEAU = re.compile(r"^CRN-(\d{8})-(\d{3})-(\d{2})(\d{2})$")


def _nom_medecin(m: dict | None) -> str:
    return f"Dr {m.get('prenom', '')} {m.get('nom', '')}".strip() if m else "médecin inconnu"


async def _medecins(ctx: Contexte) -> dict[str, dict]:
    return {m["id"]: m for m in await ctx.portail().get("/medecins") or []}


class _OutilPortail(Outil):
    roles = ROLES
    service = "portail-patient"
    protocole = "REST"


# ---------------------------------------------------------------- mes_prochains_rdv
class MesProchainsRdv(_OutilPortail):
    nom = "mes_prochains_rdv"
    description = "Liste les prochains rendez-vous confirmés du patient connecté (date, médecin, type, motif)."
    Parametres = AucunParametre

    async def executer(self, ctx: Contexte, p) -> dict:
        rdvs = await ctx.portail().get("/rendez-vous", {"patientId": ctx.patient_id, "statut": "CONFIRME"}) or []
        a_venir = sorted((r for r in rdvs if f.instant(r["debut"]) >= ctx.maintenant), key=lambda r: r["debut"])
        medecins = await _medecins(ctx) if a_venir else {}
        return {"rendezVous": [{"id": r["id"], "debut": r["debut"], "fin": r.get("fin"), "type": r["type"],
                                "medecinId": r["medecinId"], "medecin": _nom_medecin(medecins.get(r["medecinId"])),
                                "motif": r.get("motif")} for r in a_venir]}

    def resumer(self, donnees: dict, p) -> str:
        rdvs = donnees["rendezVous"]
        if not rdvs:
            return "Vous n'avez aucun rendez-vous à venir."
        lignes = [f"Vous avez {len(rdvs)} rendez-vous à venir :" if len(rdvs) > 1 else "Vous avez 1 rendez-vous à venir :"]
        for r in rdvs:
            motif = f" ({r['motif']})" if r.get("motif") else ""
            lignes.append(f"- {f.date_heure(r['debut'])}, {r['medecin']}, {f.TYPES_CONSULTATION.get(r['type'], r['type'])}"
                          f"{motif} [{r['id']}]")
        return "\n".join(lignes)


# ---------------------------------------------------------------- creneaux_disponibles
class ParamCreneaux(BaseModel):
    model_config = ConfigDict(extra="forbid")
    medecin: str | None = Field(None, max_length=60, description=(
        "Identifiant (MED-001) ou nom du médecin (ex. Chaabane). Absent : le médecin traitant du patient."))
    date: Date | None = Field(None, description="Jour recherché (AAAA-MM-JJ). Absent : demain.")
    type: Literal["PRESENTIEL", "TELECONSULTATION"] | None = Field(None, description="Type de consultation")
    heure: str | None = Field(None, pattern=r"^\d{2}:\d{2}$", description="Heure souhaitée (HH:MM), facultative")


class CreneauxDisponibles(_OutilPortail):
    nom = "creneaux_disponibles"
    description = ("Cherche les créneaux libres d'un médecin pour un jour donné (par défaut : le médecin traitant, "
                   "demain). Renvoie les identifiants CRN-… utilisables pour prendre_rdv.")
    Parametres = ParamCreneaux
    LIMITE = 8

    async def executer(self, ctx: Contexte, p: ParamCreneaux) -> dict:
        medecins = await _medecins(ctx)
        medecin = await self._medecin(ctx, p.medecin, medecins)
        jour = p.date or (ctx.maintenant.date() + timedelta(days=1))
        creneaux = await ctx.portail().get("/creneaux", {"medecinId": medecin["id"], "date": jour.isoformat(),
                                                         "type": p.type, "disponibles": "true"}) or []
        # les créneaux URGENCE sont réservés aux RDV d'urgence de l'orchestrateur
        libres = sorted((c for c in creneaux if c["type"] != "URGENCE" and c.get("disponible", True)),
                        key=lambda c: c["debut"])
        if p.heure:
            proches = [c for c in libres if f.heure(c["debut"]) >= p.heure]
            libres = proches or libres
        return {"medecin": {"id": medecin["id"], "nom": _nom_medecin(medecin)}, "date": jour.isoformat(),
                "total": len(libres),
                "creneaux": [{"id": c["id"], "debut": c["debut"], "type": c["type"]} for c in libres[: self.LIMITE]]}

    @staticmethod
    async def _medecin(ctx: Contexte, recherche: str | None, medecins: dict[str, dict]) -> dict:
        if not recherche:
            profil = await ctx.portail().get(f"/patients/{ctx.patient_id}")
            traitant = medecins.get(profil.get("medecinTraitantId"))
            if traitant is None:
                raise ErreurOutil("MEDECIN_INTROUVABLE", "Aucun médecin traitant : précisez le nom du médecin")
            return traitant
        cle = recherche.strip().upper()
        if cle in medecins:
            return medecins[cle]
        mots = [m for m in re.split(r"[\s.]+", recherche.lower()) if m not in {"dr", "docteur", "le", "la", ""}]
        for m in medecins.values():
            if any(mot in (m["nom"].lower(), m["prenom"].lower()) for mot in mots):
                return m
        noms = ", ".join(f"{_nom_medecin(m)} ({m['id']})" for m in medecins.values())
        raise ErreurOutil("MEDECIN_INTROUVABLE", f"Aucun médecin « {recherche} ». Médecins : {noms}")

    def resumer(self, donnees: dict, p) -> str:
        medecin, creneaux = donnees["medecin"]["nom"], donnees["creneaux"]
        if not creneaux:
            return f"Aucun créneau libre le {f.jour(donnees['date'])} avec {medecin}."
        lignes = [f"Créneaux libres le {f.jour(donnees['date'])} avec {medecin} ({donnees['total']} au total) :"]
        lignes += [f"- {f.heure(c['debut'])} {f.TYPES_CONSULTATION.get(c['type'], c['type'])} [{c['id']}]" for c in creneaux]
        return "\n".join(lignes)


# ---------------------------------------------------------------- prendre_rdv (action)
class ParamPrendreRdv(BaseModel):
    model_config = ConfigDict(extra="forbid")
    creneauId: str = Field(pattern=CRENEAU.pattern, description="Créneau libre (CRN-AAAAMMJJ-NNN-HHMM), via creneaux_disponibles")
    type: Literal["PRESENTIEL", "TELECONSULTATION"] | None = Field(None, description="Par défaut, le type du créneau")
    motif: str | None = Field(None, max_length=200, description="Motif de consultation, facultatif")
    medecinId: str | None = Field(None, pattern=r"^MED-\d{3}$", description="Déduit du créneau")


class PrendreRdv(_OutilPortail):
    nom = "prendre_rdv"
    action = True
    description = ("ACTION : propose la prise d'un rendez-vous sur un créneau libre. Rien n'est réservé tant que "
                   "l'utilisateur n'a pas cliqué sur « Confirmer ».")
    Parametres = ParamPrendreRdv

    async def preparer(self, ctx: Contexte, p: ParamPrendreRdv) -> Proposition:
        jour_txt, numero, _, _ = CRENEAU.match(p.creneauId).groups()
        jour = datetime.strptime(jour_txt, "%Y%m%d").date()
        medecin_id = f"MED-{numero}"
        medecins = await _medecins(ctx)
        libres = await ctx.portail().get("/creneaux", {"medecinId": medecin_id, "date": jour.isoformat(),
                                                       "disponibles": "true"}) or []
        creneau = next((c for c in libres if c["id"] == p.creneauId), None)
        if creneau is None or creneau["type"] == "URGENCE":
            raise ErreurOutil("CRENEAU_INDISPONIBLE", f"Le créneau {p.creneauId} n'est pas (ou plus) libre")
        type_ = p.type or creneau["type"]
        medecin = _nom_medecin(medecins.get(medecin_id))
        details = {"Date": f.date_heure(creneau["debut"]), "Médecin": f"{medecin} ({medecin_id})",
                   "Type": f.TYPES_CONSULTATION.get(type_, type_), "Créneau": p.creneauId}
        if p.motif:
            details["Motif"] = p.motif
        return Proposition(f"Prendre rendez-vous le {f.date_heure(creneau['debut'])} avec {medecin}", details,
                           {"creneauId": p.creneauId, "type": type_, "motif": p.motif, "medecinId": medecin_id})

    async def executer(self, ctx: Contexte, p: ParamPrendreRdv) -> dict:
        rdv = await ctx.portail().post("/rendez-vous", {
            "identifiantPatient": ctx.patient_id, "medecinId": p.medecinId, "creneauId": p.creneauId,
            "type": p.type, "motif": p.motif or "Rendez-vous pris avec l'assistant"})
        return {"rendezVous": rdv}

    def message_succes(self, donnees: dict, parametres: dict) -> str:
        rdv = donnees["rendezVous"]
        return f"Rendez-vous {rdv['id']} confirmé le {f.date_heure(rdv['debut'])}."


# ---------------------------------------------------------------- annuler_rdv (action)
class ParamAnnulerRdv(BaseModel):
    model_config = ConfigDict(extra="forbid")
    rendezVousId: str = Field(pattern=r"^RDV-\d{4}-\d{6}$", description="Rendez-vous à annuler (RDV-AAAA-NNNNNN)")


class AnnulerRdv(_OutilPortail):
    nom = "annuler_rdv"
    action = True
    description = ("ACTION : propose l'annulation d'un rendez-vous confirmé du patient. Rien n'est annulé tant que "
                   "l'utilisateur n'a pas cliqué sur « Confirmer ».")
    Parametres = ParamAnnulerRdv

    async def preparer(self, ctx: Contexte, p: ParamAnnulerRdv) -> Proposition:
        rdv = await ctx.portail().get(f"/rendez-vous/{p.rendezVousId}")
        if rdv["statut"] != "CONFIRME":
            raise ErreurOutil("RDV_NON_ANNULABLE", f"Le rendez-vous {p.rendezVousId} est au statut {rdv['statut']}")
        medecin = _nom_medecin((await _medecins(ctx)).get(rdv["medecinId"]))
        details = {"Rendez-vous": p.rendezVousId, "Date": f.date_heure(rdv["debut"]), "Médecin": medecin,
                   "Type": f.TYPES_CONSULTATION.get(rdv["type"], rdv["type"])}
        return Proposition(f"Annuler le rendez-vous du {f.date_heure(rdv['debut'])} avec {medecin}", details,
                           {"rendezVousId": p.rendezVousId})

    async def executer(self, ctx: Contexte, p: ParamAnnulerRdv) -> dict:
        await ctx.portail().delete(f"/rendez-vous/{p.rendezVousId}")
        return {"rendezVousId": p.rendezVousId, "statut": "ANNULE"}

    def message_succes(self, donnees: dict, parametres: dict) -> str:
        return f"Rendez-vous {donnees['rendezVousId']} annulé ; le créneau est de nouveau libre."


# ---------------------------------------------------------------- mes_ordonnances_actives
class MesOrdonnancesActives(_OutilPortail):
    nom = "mes_ordonnances_actives"
    description = "Liste les ordonnances encore valides du patient connecté (médicaments, posologie, fin de validité)."
    Parametres = AucunParametre

    async def executer(self, ctx: Contexte, p) -> dict:
        ordonnances = await ctx.portail().get(f"/patients/{ctx.patient_id}/ordonnances", {"actives": "true"}) or []
        return {"ordonnances": [{"id": o["id"], "medecin": o.get("medecinNom"), "dateEmission": o.get("dateEmission"),
                                 "dateFinValidite": o.get("dateFinValidite"), "renouvelable": o.get("renouvelable"),
                                 "lignes": o.get("lignes", []), "remarques": o.get("remarques")} for o in ordonnances]}

    def resumer(self, donnees: dict, p) -> str:
        ordonnances = donnees["ordonnances"]
        if not ordonnances:
            return "Vous n'avez aucune ordonnance active."
        lignes = [f"Vous avez {len(ordonnances)} ordonnance(s) active(s) :"]
        for o in ordonnances:
            lignes.append(f"- {o['id']}, {o.get('medecin') or 'médecin non précisé'}, "
                          f"valable jusqu'au {f.date_courte(o.get('dateFinValidite'))} :")
            lignes += [f"    {l['medicament']} : {l['posologie']}" for l in o["lignes"]]
        lignes.append("Pour toute question sur votre traitement, adressez-vous à votre médecin.")
        return "\n".join(lignes)


# ---------------------------------------------------------------- suivi_ambulance
class ParamAmbulance(BaseModel):
    model_config = ConfigDict(extra="forbid")
    missionId: str | None = Field(default=None, pattern=r"^AMB-\d{4}-\d{6}$",
                                  description="Mission d'ambulance (AMB-AAAA-NNNNNN) ; absent : la mission en cours "
                                              "du patient connecté")


STATUTS_MISSION = {"DEMANDEE": "demandée", "DEPECHEE": "en route", "SUR_PLACE": "sur place",
                   "TRANSPORT": "en transport vers l'établissement", "TERMINEE": "terminée", "ANNULEE": "annulée"}


class SuiviAmbulance(_OutilPortail):
    nom = "suivi_ambulance"
    description = ("Donne l'état de la mission d'ambulance du patient (statut, véhicule, délai estimé, destination) : "
                   "par défaut sa mission en cours, ou la mission AMB-… indiquée.")
    Parametres = ParamAmbulance

    async def executer(self, ctx: Contexte, p: ParamAmbulance) -> dict:
        if p.missionId:
            return {"mission": await ctx.portail().get(f"/urgences/ambulances/{p.missionId}")}
        # mission en cours du patient du jeton (un patient a au plus une mission en cours)
        missions = await ctx.portail().get("/urgences/ambulances",
                                           {"patientId": ctx.patient_id, "enCours": "true"}) or []
        return {"mission": missions[0] if missions else None}

    def resumer(self, donnees: dict, p) -> str:
        m = donnees["mission"]
        if m is None:
            return "Vous n'avez aucune mission d'ambulance en cours."
        texte = f"Mission {m['id']} : ambulance {STATUTS_MISSION.get(m['statut'], m['statut'])}"
        if m.get("vehicule"):
            texte += f", véhicule {m['vehicule']}"
        if m.get("delaiEstimeMinutes") is not None and m["statut"] in ("DEMANDEE", "DEPECHEE"):
            texte += f", arrivée estimée dans {m['delaiEstimeMinutes']} min"
        if m.get("etablissementDestination"):
            texte += f", destination {m['etablissementDestination']}"
        return texte + "."


OUTILS = [MesProchainsRdv(), CreneauxDisponibles(), PrendreRdv(), AnnulerRdv(), MesOrdonnancesActives(), SuiviAmbulance()]
