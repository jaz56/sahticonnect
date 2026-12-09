"""Limite de débit simple par utilisateur : N requêtes par fenêtre glissante de 60 s (en mémoire)."""

from __future__ import annotations

import math
import time
from collections import defaultdict, deque
from collections.abc import Callable

from ..erreurs import ErreurApi


class LimiteDebit:
    def __init__(self, par_minute: int, horloge: Callable[[], float] = time.monotonic) -> None:
        self._par_minute = par_minute
        self._horloge = horloge
        self._appels: dict[str, deque[float]] = defaultdict(deque)

    def verifier(self, sujet: str) -> None:
        maintenant = self._horloge()
        appels = self._appels[sujet]
        while appels and appels[0] <= maintenant - 60:
            appels.popleft()
        if len(appels) >= self._par_minute:
            attente = max(1, math.ceil(appels[0] + 60 - maintenant))
            raise ErreurApi(429, "TROP_DE_REQUETES", f"Trop de requêtes, réessayez dans {attente} s",
                            {"Retry-After": str(attente)})
        appels.append(maintenant)
