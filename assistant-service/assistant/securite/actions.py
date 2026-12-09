"""Actions proposées en attente de confirmation explicite.

Règles :
- identifiant aléatoire (UUID 4) : impossible à deviner ;
- liée à l'utilisateur qui l'a reçue (claim ``sub``) : un autre utilisateur obtient 403 ACCES_REFUSE ;
- expire 5 minutes après la proposition (410 ACTION_EXPIREE) ;
- usage unique : confirmée OU annulée une seule fois (409 ACTION_DEJA_TRAITEE ensuite).

La vérification et le marquage se font sans ``await`` entre les deux : sur la boucle d'événements (un seul thread),
deux confirmations simultanées ne peuvent pas exécuter deux fois la même action.
Les paramètres exécutés sont ceux VALIDÉS au moment de la proposition, jamais un texte libre du modèle.
"""

from __future__ import annotations

import uuid
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import datetime, timedelta

from ..config import FUSEAU
from ..erreurs import ErreurApi

EN_ATTENTE, CONFIRMEE, ANNULEE = "EN_ATTENTE", "CONFIRMEE", "ANNULEE"


@dataclass
class Action:
    id: str
    sujet: str
    login: str
    outil: str
    parametres: dict
    resume: str
    details: dict[str, str]
    cree_le: datetime
    expire_le: datetime
    etat: str = EN_ATTENTE
    contexte: dict = field(default_factory=dict)


class MagasinActions:
    def __init__(self, duree_s: int = 300, horloge: Callable[[], datetime] = lambda: datetime.now(FUSEAU)) -> None:
        self._duree = timedelta(seconds=duree_s)
        self._horloge = horloge
        self._actions: dict[str, Action] = {}

    def proposer(self, utilisateur, outil: str, parametres: dict, resume: str, details: dict[str, str],
                 contexte: dict | None = None) -> Action:
        self._purger()
        maintenant = self._horloge()
        action = Action(str(uuid.uuid4()), utilisateur.sujet, utilisateur.login, outil, parametres, resume, details,
                        maintenant, maintenant + self._duree, contexte=contexte or {})
        self._actions[action.id] = action
        return action

    def prendre(self, action_id: str, utilisateur, nouvel_etat: str) -> Action:
        """Vérifie que l'action peut être traitée par cet utilisateur, puis la marque (usage unique)."""
        action = self._actions.get(action_id)
        if action is None:
            raise ErreurApi(404, "ACTION_INTROUVABLE", f"Aucune action {action_id}")
        if action.sujet != utilisateur.sujet:
            raise ErreurApi(403, "ACCES_REFUSE", "Cette action a été proposée à un autre utilisateur")
        if action.etat != EN_ATTENTE:
            verbe = "confirmée" if action.etat == CONFIRMEE else "annulée"
            raise ErreurApi(409, "ACTION_DEJA_TRAITEE", f"L'action {action_id} a déjà été {verbe}")
        if self._horloge() >= action.expire_le:
            raise ErreurApi(410, "ACTION_EXPIREE", "L'action a expiré (5 minutes) ; redemandez-la à l'assistant")
        action.etat = nouvel_etat
        return action

    def _purger(self) -> None:
        """Oublie les actions expirées ou traitées depuis plus d'une heure (mémoire bornée)."""
        limite = self._horloge() - timedelta(hours=1)
        for cle in [c for c, a in self._actions.items() if a.expire_le < limite]:
            del self._actions[cle]
