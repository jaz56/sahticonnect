"""Socle des outils : un outil = un appel réel à un service via la gateway, réservé à certains rôles.

Deux sortes d'outils :
- lecture : exécuté immédiatement ;
- action (``action = True``) : JAMAIS exécuté directement. ``preparer`` vérifie les paramètres (lectures réelles
  au besoin) et construit le résumé affiché à l'utilisateur ; l'action est rangée dans le magasin et n'est exécutée
  que par ``POST /actions/{id}/confirmer``, avec les paramètres validés au moment de la proposition.

Les deux moteurs (IA et règles) passent par le même ``ExecuteurOutils`` : mêmes outils, mêmes contrôles de rôle,
mêmes confirmations.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any, ClassVar

from pydantic import BaseModel, ConfigDict, ValidationError

from .. import langage
from ..clients.gateway import ErreurService, Gateway, Mesures
from ..clients.graphql import ClientGraphQL
from ..clients.rest import ClientRest
from ..clients.soap import ClientSoap
from ..securite.actions import Action, MagasinActions
from ..securite.audit import auditer
from ..securite.injection import textes_suspects
from ..securite.jetons import Utilisateur

_journal = logging.getLogger("assistant.outils")


class AucunParametre(BaseModel):
    model_config = ConfigDict(extra="forbid")


class ErreurOutil(Exception):
    """Refus métier détecté par l'outil lui-même (ex. créneau déjà pris, workflow non relançable)."""

    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code
        self.message = message


@dataclass
class Contexte:
    """Contexte d'UN appel d'outil : utilisateur (et son jeton), clients de la gateway, mesures des appels."""
    utilisateur: Utilisateur
    gateway: Gateway
    maintenant: datetime
    mesures: Mesures = field(default_factory=Mesures)

    def portail(self) -> ClientRest:
        return ClientRest(self.gateway, "/api/portail", "portail-patient", self.utilisateur.jeton, self.mesures)

    def orchestrateur(self) -> ClientRest:
        return ClientRest(self.gateway, "/api/orchestrateur", "orchestrateur", self.utilisateur.jeton, self.mesures)

    def graphql(self) -> ClientGraphQL:
        return ClientGraphQL(self.gateway, self.utilisateur.jeton, self.mesures)

    def soap(self) -> ClientSoap:
        return ClientSoap(self.gateway, self.utilisateur.jeton, self.mesures)

    @property
    def patient_id(self) -> str:
        """Patient connecté : TOUJOURS le claim patient_id du jeton (jamais un identifiant tiré du message)."""
        if not self.utilisateur.patient_id:
            raise ErreurOutil("ACCES_REFUSE", "Aucun patient associé à ce compte")
        return self.utilisateur.patient_id


@dataclass
class Proposition:
    resume: str
    details: dict[str, str]
    #: paramètres exécutés à la confirmation (ceux du modèle, validés et complétés : medecinId, type…)
    parametres: dict[str, Any]


class Outil:
    nom: ClassVar[str]
    roles: ClassVar[frozenset[str]]
    service: ClassVar[str]
    protocole: ClassVar[str]
    description: ClassVar[str]
    Parametres: ClassVar[type[BaseModel]] = AucunParametre
    action: ClassVar[bool] = False

    async def executer(self, ctx: Contexte, p: BaseModel) -> dict:
        raise NotImplementedError

    def resumer(self, donnees: dict, p: BaseModel) -> str:
        """Texte de la réponse du mode règles, construit UNIQUEMENT à partir des données de l'outil."""
        raise NotImplementedError

    async def preparer(self, ctx: Contexte, p: BaseModel) -> Proposition:
        raise NotImplementedError

    def message_succes(self, donnees: dict, parametres: dict) -> str:
        raise NotImplementedError

    def schema(self) -> dict:
        """Schéma JSON des paramètres (tool use de l'API Claude)."""
        schema = self.Parametres.model_json_schema()
        schema.pop("title", None)
        return schema


@dataclass
class ResultatOutil:
    outil: str
    ok: bool
    donnees: dict | None = None
    erreur: dict | None = None
    #: donnée de l'événement outil_appele (None si aucun service n'a été appelé)
    appel: dict | None = None
    #: action proposée (outil d'action)
    action: Action | None = None
    parametres: BaseModel | None = None
    #: un texte des données ressemble à une consigne (injection de prompt) : signalé au modèle et audité
    suspect: bool = False


class ExecuteurOutils:
    def __init__(self, outils: list[Outil], gateway: Gateway, magasin: MagasinActions, horloge) -> None:
        self._outils = {o.nom: o for o in outils}
        self._gateway = gateway
        self.magasin = magasin
        self._horloge = horloge

    def outils_pour(self, utilisateur: Utilisateur) -> list[Outil]:
        """Outils VISIBLES pour cet utilisateur : un patient ne voit même pas les outils médecin ou admin."""
        return [o for o in self._outils.values() if o.roles & utilisateur.roles]

    def outil(self, utilisateur: Utilisateur, nom: str) -> Outil | None:
        outil = self._outils.get(nom)
        return outil if outil is not None and outil.roles & utilisateur.roles else None

    def _contexte(self, utilisateur: Utilisateur) -> Contexte:
        return Contexte(utilisateur, self._gateway, self._horloge())

    @staticmethod
    def _appel(outil: Outil, ctx: Contexte, succes: bool) -> dict | None:
        if ctx.mesures.appels == 0:
            return None
        appel = {"outil": outil.nom, "service": outil.service, "protocole": outil.protocole,
                 "duree_ms": ctx.mesures.duree_ms, "succes": succes}
        if not succes and ctx.mesures.codes:
            appel["code"] = ctx.mesures.codes[-1]
        return appel

    async def appeler(self, utilisateur: Utilisateur, nom: str, parametres: dict | None) -> ResultatOutil:
        outil = self.outil(utilisateur, nom)
        if outil is None:
            # défense en profondeur : un outil d'un autre rôle (ou inventé) n'est jamais exécuté
            auditer("OUTIL_REFUSE", utilisateur, outil=nom)
            return ResultatOutil(nom, False, erreur={"code": "OUTIL_NON_AUTORISE",
                                                     "message": f"L'outil {nom} n'est pas disponible pour ce rôle"})
        try:
            p = outil.Parametres.model_validate(parametres or {})
        except ValidationError as e:
            message = "; ".join(f"{'.'.join(map(str, err['loc'])) or 'paramètres'} : {err['msg']}" for err in e.errors())
            return ResultatOutil(nom, False, erreur={"code": "PARAMETRES_INVALIDES", "message": message})

        ctx = self._contexte(utilisateur)
        try:
            if outil.action:
                proposition = await outil.preparer(ctx, p)
                # carte d'action en langage clair (les paramètres, eux, restent exacts)
                proposition = Proposition(langage.clair(proposition.resume),
                                          {k: langage.clair(str(v)) for k, v in proposition.details.items()},
                                          proposition.parametres)
                action = self.magasin.proposer(utilisateur, outil.nom, proposition.parametres, proposition.resume,
                                               proposition.details)
                auditer("PROPOSEE", utilisateur, action=action.id, outil=outil.nom, parametres=action.parametres)
                return ResultatOutil(nom, True, appel=self._appel(outil, ctx, True), action=action, parametres=p,
                                     donnees={"statut": "PROPOSEE", "actionId": action.id, "resume": proposition.resume})
            donnees = await outil.executer(ctx, p)
            suspects = textes_suspects(donnees)
            if suspects:
                auditer("INJECTION_SUSPECTEE", utilisateur, outil=nom, textes=suspects[:3])
            return ResultatOutil(nom, True, donnees=donnees, appel=self._appel(outil, ctx, True), parametres=p,
                                 suspect=bool(suspects))
        except (ErreurService, ErreurOutil) as e:
            if isinstance(e, ErreurOutil) and not ctx.mesures.codes:
                ctx.mesures.codes.append(e.code)
            _journal.info("Outil %s : %s (%s)", nom, e.code, e.message)
            return ResultatOutil(nom, False, erreur={"code": e.code, "message": e.message},
                                 appel=self._appel(outil, ctx, False), parametres=p)

    async def executer_action(self, utilisateur: Utilisateur, action: Action) -> ResultatOutil:
        """Exécution après confirmation, avec le jeton de la requête de confirmation."""
        outil = self.outil(utilisateur, action.outil)
        if outil is None:
            return ResultatOutil(action.outil, False, erreur={"code": "OUTIL_NON_AUTORISE",
                                                              "message": "Cet outil n'est plus disponible pour ce rôle"})
        ctx = self._contexte(utilisateur)
        try:
            donnees = await outil.executer(ctx, outil.Parametres.model_validate(action.parametres))
            return ResultatOutil(outil.nom, True, donnees=donnees, appel=self._appel(outil, ctx, True))
        except (ErreurService, ErreurOutil) as e:
            if isinstance(e, ErreurOutil) and not ctx.mesures.codes:
                ctx.mesures.codes.append(e.code)
            return ResultatOutil(outil.nom, False, erreur={"code": e.code, "message": e.message},
                                 appel=self._appel(outil, ctx, False))

    def message_succes(self, action: Action, donnees: dict) -> str:
        return langage.clair(self._outils[action.outil].message_succes(donnees, action.parametres))
