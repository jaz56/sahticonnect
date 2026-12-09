"""Schémas Pydantic du contrat docs/openapi/assistant.yaml (mêmes noms, mêmes propriétés).

Les noms de champs suivent le contrat (camelCase comme les autres API, ``duree_ms`` comme demandé pour l'événement
``outil_appele``). Le test ``test_contrat.py`` vérifie que l'OpenAPI généré par FastAPI reste compatible.
"""

from __future__ import annotations

from datetime import datetime
from enum import Enum
from typing import Literal

from pydantic import BaseModel, Field, field_validator


class Mode(str, Enum):
    IA = "IA"
    REGLES = "REGLES"


class Protocole(str, Enum):
    REST = "REST"
    GraphQL = "GraphQL"
    SOAP = "SOAP"


class StatutAction(str, Enum):
    EXECUTEE = "EXECUTEE"
    ECHEC = "ECHEC"
    ANNULEE = "ANNULEE"


class MessageRequete(BaseModel):
    conversationId: str | None = Field(None, min_length=1, max_length=64,
                                       description="Absent pour commencer une nouvelle conversation")
    message: str = Field(min_length=1, max_length=2000)

    @field_validator("message")
    @classmethod
    def non_vide(cls, valeur: str) -> str:
        if not valeur.strip():
            raise ValueError("ne doit pas être vide")
        return valeur.strip()


class EvenementMeta(BaseModel):
    conversationId: str
    mode: Mode
    raison: str | None = None


class EvenementTexte(BaseModel):
    texte: str


class EvenementOutilAppele(BaseModel):
    outil: str
    service: str
    protocole: Protocole
    duree_ms: int = Field(ge=0)
    succes: bool
    code: str | None = None


class EvenementActionProposee(BaseModel):
    actionId: str
    outil: str
    resume: str
    details: dict[str, str]
    expireLe: datetime


class EvenementErreur(BaseModel):
    code: str
    message: str


class EvenementFin(BaseModel):
    conversationId: str


class AppelOutil(BaseModel):
    outil: str
    service: str
    protocole: Protocole
    duree_ms: int = Field(ge=0)
    succes: bool
    code: str | None = None


class ErreurAction(BaseModel):
    code: str
    message: str


class ResultatAction(BaseModel):
    actionId: str
    outil: str
    statut: StatutAction
    message: str
    appel: AppelOutil | None = None
    erreur: ErreurAction | None = None


class Suggestions(BaseModel):
    role: Literal["PATIENT", "MEDECIN", "ADMIN"]
    mode: Mode
    suggestions: list[str]


class Sante(BaseModel):
    statut: Literal["UP"]
    mode: Mode
    iaConfiguree: bool
    modele: str | None = None
    raison: str | None = None


class DetailErreur(BaseModel):
    champ: str
    message: str


class Erreur(BaseModel):
    horodatage: datetime
    statut: int
    code: str
    message: str
    chemin: str | None = None
    details: list[DetailErreur] | None = None


#: schémas des données des événements SSE : absents des réponses JSON, ajoutés aux composants de l'OpenAPI généré
EVENEMENTS = [EvenementMeta, EvenementTexte, EvenementOutilAppele, EvenementActionProposee, EvenementErreur, EvenementFin]
