"""Choix du moteur et bascule IA → règles.

- Sans ANTHROPIC_API_KEY : mode règles.
- Avec la clé : mode IA ; si l'API échoue (réseau, clé refusée, surcharge, 5xx…), le MÊME message est traité par le
  mode règles (événement ``meta`` avec ``mode = REGLES`` et la raison), puis le mode IA est suspendu quelques
  instants (``pause_ia_s``) avant d'être réessayé : la démo continue sans réseau.
"""

from __future__ import annotations

import logging
from collections.abc import AsyncIterator, Callable
from datetime import datetime, timedelta

import anthropic

from ..securite.jetons import Utilisateur
from . import evenements as ev
from .conversations import Conversation
from .llm import MoteurIA
from .regles import MoteurRegles

_journal = logging.getLogger("assistant.moteur")


class Assistant:
    def __init__(self, regles: MoteurRegles, ia: MoteurIA | None, horloge: Callable[[], datetime],
                 pause_ia_s: int = 60) -> None:
        self._regles = regles
        self._ia = ia
        self._horloge = horloge
        self._pause = timedelta(seconds=pause_ia_s)
        self._ia_suspendue_jusqua: datetime | None = None
        self._raison: str | None = None

    @property
    def ia_configuree(self) -> bool:
        return self._ia is not None

    @property
    def modele(self) -> str | None:
        return self._ia.modele if self._ia else None

    def mode(self) -> tuple[str, str | None]:
        if self._ia is None:
            return ev.REGLES, None
        if self._ia_suspendue_jusqua and self._horloge() < self._ia_suspendue_jusqua:
            return ev.REGLES, self._raison
        return ev.IA, None

    def _suspendre(self, raison: str) -> None:
        self._raison = raison
        self._ia_suspendue_jusqua = self._horloge() + self._pause

    @staticmethod
    def _raison_erreur(e: Exception) -> str:
        if isinstance(e, anthropic.APIConnectionError):
            return "API Claude injoignable"
        if isinstance(e, anthropic.AuthenticationError):
            return "clé API refusée"
        if isinstance(e, anthropic.RateLimitError):
            return "limite de l'API Claude atteinte"
        if isinstance(e, anthropic.APIStatusError):
            return f"API Claude en erreur (HTTP {e.status_code})"
        return f"réponse de l'API Claude illisible ({type(e).__name__})"

    async def repondre(self, utilisateur: Utilisateur, conversation: Conversation, message: str) -> AsyncIterator[ev.Evenement]:
        mode, raison = self.mode()
        yield ev.meta(conversation.id, mode, raison)
        texte_emis = False
        if mode == ev.IA:
            try:
                async for e in self._ia.repondre(utilisateur, conversation, message):
                    texte_emis = texte_emis or e.nom == "texte"
                    yield e
                yield ev.fin(conversation.id)
                return
            except (anthropic.APIError, ValueError) as e:
                raison = self._raison_erreur(e)
                # jamais le message brut de l'exception : il pourrait citer des en-têtes de la requête
                _journal.warning("Mode IA indisponible (%s, %s) : bascule en mode règles", raison, type(e).__name__)
                self._suspendre(raison)
                yield ev.meta(conversation.id, ev.REGLES, raison)
                if texte_emis:
                    yield ev.texte("\n\n")

        reponse: list[str] = []
        async for e in self._regles.repondre(utilisateur, conversation, message):
            if e.nom == "texte":
                reponse.append(e.donnees["texte"])
            yield e
        if self._ia is not None:
            # garde l'historique du mode IA cohérent (le prochain message pourra repasser en mode IA)
            conversation.messages_ia.extend([{"role": "user", "content": message},
                                             {"role": "assistant", "content": "".join(reponse) or "(sans réponse)"}])
        yield ev.fin(conversation.id)
