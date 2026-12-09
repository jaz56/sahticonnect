"""Événements du flux SSE (contrat : meta, texte, outil_appele, action_proposee, erreur, fin)."""

from __future__ import annotations

import json
from dataclasses import dataclass

from ..securite.actions import Action

IA, REGLES = "IA", "REGLES"


@dataclass(frozen=True)
class Evenement:
    nom: str
    donnees: dict

    def sse(self) -> str:
        return f"event: {self.nom}\ndata: {json.dumps(self.donnees, ensure_ascii=False)}\n\n"


def meta(conversation_id: str, mode: str, raison: str | None = None) -> Evenement:
    donnees = {"conversationId": conversation_id, "mode": mode}
    if raison:
        donnees["raison"] = raison
    return Evenement("meta", donnees)


def texte(contenu: str) -> Evenement:
    return Evenement("texte", {"texte": contenu})


def outil_appele(appel: dict) -> Evenement:
    return Evenement("outil_appele", appel)


def action_proposee(action: Action) -> Evenement:
    return Evenement("action_proposee", {"actionId": action.id, "outil": action.outil, "resume": action.resume,
                                         "details": action.details,
                                         "expireLe": action.expire_le.isoformat(timespec="seconds")})


def erreur(code: str, message: str) -> Evenement:
    return Evenement("erreur", {"code": code, "message": message})


def fin(conversation_id: str) -> Evenement:
    return Evenement("fin", {"conversationId": conversation_id})
