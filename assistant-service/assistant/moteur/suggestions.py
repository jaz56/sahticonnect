"""Questions suggérées et présentation de l'assistant, selon le rôle principal."""

from __future__ import annotations

from ..securite.jetons import ADMIN, MEDECIN, PATIENT

SUGGESTIONS = {
    PATIENT: [
        "Quels sont mes prochains rendez-vous ?",
        "Quels créneaux sont libres demain avec mon médecin ?",
        "Je voudrais un rendez-vous avec le Dr Chaabane",
        "Quelles sont mes ordonnances actives ?",
        "Où est mon ambulance ?",
        "Annuler mon prochain rendez-vous",
    ],
    MEDECIN: [
        "Quels patients sont à risque ?",
        "Quelles alertes ne sont pas résolues ?",
        "Résumé du patient PAT-0001",
        "Alertes de PAT-0002",
    ],
    ADMIN: [
        "Quelles prises en charge sont en échec ?",
        "Vérifier les droits CNAM de PAT-0002",
        "Comparer les garanties pour PAT-0003",
        "Historique CNAM de PAT-0001",
    ],
}

CAPACITES = {
    PATIENT: ("vos prochains rendez-vous, les créneaux libres, la prise ou l'annulation d'un rendez-vous (avec votre "
              "confirmation), vos ordonnances actives et le suivi de votre ambulance"),
    MEDECIN: ("le résumé d'un patient (profil, constantes, alertes, traitements), les patients à risque, les alertes "
              "non résolues et leur résolution (avec votre confirmation)"),
    ADMIN: ("les prises en charge en échec, leur détail et leur relance (avec votre confirmation), les droits CNAM, "
            "la comparaison des garanties et l'historique de soins CNAM"),
}


def presentation(role: str) -> str:
    return (f"Je suis l'assistant SahtiConnect. Je peux vous aider pour : {CAPACITES[role]}. "
            "Je ne donne aucun conseil médical. Par exemple :\n"
            + "\n".join(f"- {s}" for s in SUGGESTIONS[role]))
