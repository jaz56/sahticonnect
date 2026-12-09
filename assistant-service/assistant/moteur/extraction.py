"""Extraction simple dans une phrase en français : identifiants (PAT-, WF-, ALR-, RDV-, AMB-, CRN-, MED-), dates,
heures, type de consultation, médecin, acte coté, rang (« le premier »)."""

from __future__ import annotations

import re
import unicodedata
from datetime import date, timedelta

MOIS = ["janvier", "fevrier", "mars", "avril", "mai", "juin", "juillet", "aout", "septembre", "octobre", "novembre",
        "decembre"]
JOURS = ["lundi", "mardi", "mercredi", "jeudi", "vendredi", "samedi", "dimanche"]
RANGS = {"premier": 0, "premiere": 0, "1er": 0, "1ere": 0, "deuxieme": 1, "second": 1, "seconde": 1, "2e": 1,
         "2eme": 1, "troisieme": 2, "3e": 2, "3eme": 2, "quatrieme": 3, "4e": 3, "dernier": -1, "derniere": -1}


def normaliser(texte: str) -> str:
    """Minuscules, sans accents, apostrophes droites, espaces simples."""
    t = unicodedata.normalize("NFD", texte.lower().replace("’", "'"))
    t = "".join(c for c in t if unicodedata.category(c) != "Mn")
    return re.sub(r"\s+", " ", t).strip()


def _ids(texte: str, motif: str) -> list[str]:
    return list(dict.fromkeys(m.upper() for m in re.findall(motif, texte, flags=re.IGNORECASE)))


def patients(texte: str) -> list[str]:
    """PAT-0001, « pat 1 », « patient 3 » → PAT-0003."""
    trouves = [f"PAT-{int(n):04d}" for n in re.findall(r"\bpat(?:ient)?(?:\s+n°?|[-\s]?)(\d{1,4})\b", texte, re.I)]
    return list(dict.fromkeys(trouves))


def workflows(texte: str) -> list[str]:
    return _ids(texte, r"\bWF-\d{4}-\d{6}\b")


def alertes(texte: str) -> list[str]:
    return _ids(texte, r"\bALR-\d{4}-\d{6}\b")


def rendez_vous(texte: str) -> list[str]:
    return _ids(texte, r"\bRDV-\d{4}-\d{6}\b")


def missions(texte: str) -> list[str]:
    return _ids(texte, r"\bAMB-\d{4}-\d{6}\b")


def creneaux(texte: str) -> list[str]:
    return _ids(texte, r"\bCRN-\d{8}-\d{3}-\d{4}\b")


def medecin(texte_original: str) -> str | None:
    """MED-001, « Dr Chaabane », « docteur Haddad », « avec Kallel » (résolu ensuite par l'outil)."""
    t = normaliser(texte_original)
    m = re.search(r"\bmed-?(\d{1,3})\b", t)
    if m:
        return f"MED-{int(m.group(1)):03d}"
    m = re.search(r"\b(?:dr|docteur|docteure)\.?\s+([a-z][a-z\-]{2,})", t)
    if m:
        return m.group(1)
    m = re.search(r"\b(?:avec|chez)\s+(?:le\s+|la\s+)?([a-z][a-z\-]{2,})", t)
    if m and m.group(1) not in {"mon", "ma", "mes", "un", "une", "le", "la", "les", "lui", "elle", "moi", "medecin"}:
        return m.group(1)
    return None


def _annee_pour(jour: int, mois: int, annee: int | None, aujourdhui: date) -> date | None:
    try:
        d = date(annee or aujourdhui.year, mois, jour)
    except ValueError:
        return None
    if annee is None and d < aujourdhui:
        d = date(d.year + 1, mois, jour)
    return d


def dates(texte: str, aujourdhui: date) -> list[date]:
    """Toutes les dates, dans l'ordre : ISO, JJ/MM(/AAAA), « 15 décembre », jours relatifs et jours de la semaine."""
    t = normaliser(texte)
    trouvees: list[tuple[int, date]] = []
    for m in re.finditer(r"\b(\d{4})-(\d{2})-(\d{2})\b", t):
        try:
            trouvees.append((m.start(), date(int(m.group(1)), int(m.group(2)), int(m.group(3)))))
        except ValueError:
            pass
    for m in re.finditer(r"\b(\d{1,2})[/.](\d{1,2})(?:[/.](\d{4}|\d{2}))?\b", t):
        annee = int(m.group(3)) if m.group(3) else None
        if annee is not None and annee < 100:
            annee += 2000
        d = _annee_pour(int(m.group(1)), int(m.group(2)), annee, aujourdhui)
        if d:
            trouvees.append((m.start(), d))
    for m in re.finditer(r"\b(1er|\d{1,2})\s+(" + "|".join(MOIS) + r")(?:\s+(\d{4}))?\b", t):
        jour = 1 if m.group(1) == "1er" else int(m.group(1))
        d = _annee_pour(jour, MOIS.index(m.group(2)) + 1, int(m.group(3)) if m.group(3) else None, aujourdhui)
        if d:
            trouvees.append((m.start(), d))
    relatifs = {"apres-demain": 2, "apres demain": 2, "demain": 1, "aujourd'hui": 0, "aujourd hui": 0, "ce jour": 0}
    occupe: set[int] = set()
    for mot, decalage in relatifs.items():
        for m in re.finditer(r"\b" + re.escape(mot) + r"\b", t):
            if not occupe & set(range(m.start(), m.end())):
                occupe |= set(range(m.start(), m.end()))
                trouvees.append((m.start(), aujourdhui + timedelta(days=decalage)))
    for m in re.finditer(r"\b(" + "|".join(JOURS) + r")\b", t):
        if re.match(r"\s+\d", t[m.end():]):  # « jeudi 11/12 » : la date explicite suffit
            continue
        ecart = (JOURS.index(m.group(1)) - aujourdhui.weekday()) % 7 or 7
        trouvees.append((m.start(), aujourdhui + timedelta(days=ecart)))
    return [d for _, d in sorted(trouvees, key=lambda x: x[0])]


def periode(texte: str, aujourdhui: date) -> tuple[date | None, date | None]:
    """« en 2026 », « depuis 2025 », « du 01/01/2026 au 31/03/2026 »."""
    t = normaliser(texte)
    m = re.search(r"\ben (20\d{2})\b", t)
    if m:
        annee = int(m.group(1))
        return date(annee, 1, 1), date(annee, 12, 31)
    m = re.search(r"\bdepuis (?:le debut de |l'annee )?(20\d{2})\b", t)
    if m:
        return date(int(m.group(1)), 1, 1), None
    trouvees = dates(texte, aujourdhui)
    if len(trouvees) >= 2:
        return trouvees[0], trouvees[1]
    if len(trouvees) == 1 and re.search(r"\bdepuis\b", t):
        return trouvees[0], None
    return None, None


def heure(texte: str) -> str | None:
    """« 9h », « 14h30 », « 10:00 » → « 09:00 » ; ignore les identifiants (CRN-…-0900)."""
    t = normaliser(texte)
    m = re.search(r"(?<![\d-])([01]?\d|2[0-3])\s*(?:h|:)\s*([0-5]\d)?(?![\d])", t)
    if not m:
        return None
    return f"{int(m.group(1)):02d}:{m.group(2) or '00'}"


def type_consultation(texte: str) -> str | None:
    t = normaliser(texte)
    if re.search(r"tele-?consultation|a distance|en ligne|en video|visio", t):
        return "TELECONSULTATION"
    if re.search(r"presentiel|au cabinet|sur place|en personne", t):
        return "PRESENTIEL"
    return None


def rang(texte: str) -> int | None:
    t = normaliser(texte)
    for mot, valeur in RANGS.items():
        if re.search(r"\b" + re.escape(mot) + r"\b", t):
            return valeur
    return None


def acte(texte_original: str) -> tuple[str, float] | None:
    """Acte coté écrit en majuscules : « CS 1 », « K 20 », « V1 »."""
    m = re.search(r"\b(CS|C|V|K|B|Z)\s?(\d+(?:[.,]\d+)?)\b", texte_original)
    if not m:
        return None
    return m.group(1), float(m.group(2).replace(",", "."))


def commentaire(texte_original: str) -> str | None:
    m = re.search(r"\b(?:commentaire|motif|car|parce que)\b\s*:?\s*(.+)$", texte_original, re.IGNORECASE)
    return m.group(1).strip().strip("\"'«» ")[:300] if m else None


def noms_propres(texte_original: str) -> str | None:
    """Suite de mots à majuscule après le premier mot : « Résumé de Ahmed Ben Salah » → « Ahmed Ben Salah »."""
    mots = texte_original.replace("?", " ").replace(",", " ").split()
    noms = [m for m in mots[1:] if m[:1].isupper() and m.isalpha() and len(m) > 1
            and not re.fullmatch(r"(PAT|WF|ALR|RDV|CNAM|SOAP|REST|Dr|Docteur|CS|C|V|K|B|Z|SpO2)", m)]
    return " ".join(noms) if noms else None
