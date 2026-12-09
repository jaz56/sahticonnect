"""Catalogue des outils : 6 PATIENT (REST), 4 MEDECIN (GraphQL), 6 ADMIN (REST + SOAP)."""

from . import admin, medecin, patient
from .base import ExecuteurOutils, Outil, ResultatOutil

TOUS: list[Outil] = [*patient.OUTILS, *medecin.OUTILS, *admin.OUTILS]

__all__ = ["TOUS", "ExecuteurOutils", "Outil", "ResultatOutil"]
