"""Journal d'audit des actions : une ligne JSON par événement (PROPOSEE, EXECUTEE, ECHEC, ANNULEE, REFUSEE…).

Logger dédié ``assistant.audit`` : la ligne porte l'identifiant de corrélation en tête (format commun), ce qui
permet de retrouver, dans les journaux de la gateway et du service appelé, la requête qui a modifié les données.
Le jeton n'est jamais écrit.
"""

from __future__ import annotations

import json
import logging

from .. import journal

_journal = logging.getLogger("assistant.audit")


def auditer(evenement: str, utilisateur, **champs) -> None:
    ligne = {
        "evenement": evenement,
        "utilisateur": utilisateur.login,
        "sujet": utilisateur.sujet,
        "roles": sorted(utilisateur.roles),
        "correlationId": journal.correlation.get(),
        **champs,
    }
    _journal.info("AUDIT %s", json.dumps(ligne, ensure_ascii=False, default=str))
