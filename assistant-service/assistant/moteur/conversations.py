"""Conversations en mémoire, liées à l'utilisateur (claim sub), expirées après 30 min d'inactivité."""

from __future__ import annotations

import uuid
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import datetime, timedelta

from ..config import FUSEAU
from ..erreurs import ErreurApi


@dataclass
class Conversation:
    id: str
    sujet: str
    derniere_activite: datetime
    #: historique de l'API Messages (mode IA), en ajout seulement (jamais réécrit)
    messages_ia: list = field(default_factory=list)
    #: mémoire courte du mode règles : dernière intention, derniers créneaux / RDV / workflows listés, patient courant
    contexte: dict = field(default_factory=dict)


class MagasinConversations:
    MAX_MESSAGES_IA = 60

    def __init__(self, duree_s: int = 1800, horloge: Callable[[], datetime] = lambda: datetime.now(FUSEAU)) -> None:
        self._duree = timedelta(seconds=duree_s)
        self._horloge = horloge
        self._conversations: dict[str, Conversation] = {}

    def obtenir(self, conversation_id: str | None, utilisateur) -> Conversation:
        maintenant = self._horloge()
        for cle in [c for c, v in self._conversations.items() if v.derniere_activite + self._duree < maintenant]:
            del self._conversations[cle]
        if conversation_id is None:
            conversation = Conversation(str(uuid.uuid4()), utilisateur.sujet, maintenant)
            self._conversations[conversation.id] = conversation
            return conversation
        conversation = self._conversations.get(conversation_id)
        # même réponse pour « inconnue » et « d'un autre utilisateur » : on ne révèle pas son existence
        if conversation is None or conversation.sujet != utilisateur.sujet:
            raise ErreurApi(404, "CONVERSATION_INTROUVABLE", "Conversation inconnue ou expirée")
        conversation.derniere_activite = maintenant
        if len(conversation.messages_ia) > self.MAX_MESSAGES_IA:
            # conversation trop longue pour le mode IA : on repart d'un historique vide (le mode règles garde son contexte)
            conversation.messages_ia = []
        return conversation
