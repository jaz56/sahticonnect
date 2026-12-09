"""Mise en forme française des données des services (dates, montants, libellés)."""

from __future__ import annotations

from datetime import date, datetime

from .config import FUSEAU

JOURS = ["lundi", "mardi", "mercredi", "jeudi", "vendredi", "samedi", "dimanche"]

TYPES_CONSULTATION = {"PRESENTIEL": "au cabinet", "TELECONSULTATION": "en téléconsultation",
                      "DOMICILE": "à domicile", "URGENCE": "en urgence"}
CONSTANTES = {"FREQUENCE_CARDIAQUE": "Fréquence cardiaque", "SPO2": "SpO2", "TENSION_SYSTOLIQUE": "Tension systolique",
              "TENSION_DIASTOLIQUE": "Tension diastolique", "TEMPERATURE": "Température", "CHUTE": "Chute"}


def instant(valeur: str | datetime) -> datetime:
    dt = valeur if isinstance(valeur, datetime) else datetime.fromisoformat(str(valeur).replace("Z", "+00:00"))
    return (dt if dt.tzinfo else dt.replace(tzinfo=FUSEAU)).astimezone(FUSEAU)


def date_heure(valeur: str | datetime) -> str:
    """« jeudi 11/12/2026 à 09:00 »."""
    dt = instant(valeur)
    return f"{JOURS[dt.weekday()]} {dt:%d/%m/%Y} à {dt:%H:%M}"


def heure(valeur: str | datetime) -> str:
    return f"{instant(valeur):%H:%M}"


def jour(valeur: str | date) -> str:
    """« jeudi 11/12/2026 »."""
    d = valeur if isinstance(valeur, date) else date.fromisoformat(str(valeur)[:10])
    return f"{JOURS[d.weekday()]} {d:%d/%m/%Y}"


def date_courte(valeur: str | date | None) -> str:
    if not valeur:
        return "non précisée"
    d = valeur if isinstance(valeur, date) else date.fromisoformat(str(valeur)[:10])
    return f"{d:%d/%m/%Y}"


def montant(valeur: object) -> str:
    """Montant en DT, 3 décimales, virgule française : « 145,000 DT »."""
    try:
        return f"{float(valeur):.3f}".replace(".", ",") + " DT"
    except (TypeError, ValueError):
        return "montant inconnu"


def nombre(valeur: object) -> str:
    try:
        v = float(valeur)
    except (TypeError, ValueError):
        return str(valeur)
    return str(int(v)) if v.is_integer() else f"{v:g}".replace(".", ",")


def pluriel(n: int, singulier: str, pluriel_: str | None = None) -> str:
    """Nombre et mot(s) accordés : « 1 ordonnance active », « 2 ordonnances actives », « 0 workflow en échec ».

    En français, 0 et 1 sont au singulier. ``singulier`` peut contenir plusieurs mots : sans forme plurielle
    explicite, chaque mot reçoit un « s » (sauf ceux qui finissent déjà par s, x ou z).
    """
    if abs(n) >= 2:
        mots = pluriel_ if pluriel_ is not None else " ".join(
            m if m[-1:] in ("s", "x", "z") else m + "s" for m in singulier.split(" "))
    else:
        mots = singulier
    return f"{n} {mots}"
