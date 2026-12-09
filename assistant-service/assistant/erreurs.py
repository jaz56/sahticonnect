"""Erreurs renvoyées au client au format ``Erreur`` du contrat (même schéma que le portail patient)."""

from __future__ import annotations

from datetime import datetime

from .config import FUSEAU


class ErreurApi(Exception):
    """Erreur HTTP métier : statut, code stable, message lisible, en-têtes éventuels (Retry-After, WWW-Authenticate)."""

    def __init__(self, statut: int, code: str, message: str, entetes: dict[str, str] | None = None,
                 details: list[dict[str, str]] | None = None) -> None:
        super().__init__(message)
        self.statut = statut
        self.code = code
        self.message = message
        self.entetes = entetes or {}
        self.details = details


def corps_erreur(statut: int, code: str, message: str, chemin: str,
                 details: list[dict[str, str]] | None = None) -> dict:
    corps = {
        "horodatage": datetime.now(FUSEAU).isoformat(timespec="seconds"),
        "statut": statut,
        "code": code,
        "message": message,
        "chemin": chemin,
    }
    if details:
        corps["details"] = details
    return corps
