"""Client GraphQL du dashboard médical (POST /api/graphql via la gateway).

Réponses partielles (contrat) : quand telemetrie ou dossier-cnam est en panne, le champ concerné vaut null et une
erreur ``SERVICE_INDISPONIBLE`` (extensions.service) est ajoutée ; le reste est utilisable. Le client renvoie donc
les données ET la liste des services indisponibles, que l'assistant signale au lieu d'inventer une valeur.
"""

from __future__ import annotations

from .gateway import ErreurService, Gateway, Mesures, erreur_depuis_reponse


class ClientGraphQL:
    service = "dashboard-medical"

    def __init__(self, gateway: Gateway, jeton: str, mesures: Mesures) -> None:
        self._gateway = gateway
        self._jeton = jeton
        self._mesures = mesures

    async def executer(self, requete: str, variables: dict | None = None) -> tuple[dict, list[str]]:
        reponse = await self._gateway.envoyer("POST", "/api/graphql", self._jeton, self._mesures,
                                              json={"query": requete, "variables": variables or {}},
                                              entetes={"Accept": "application/json"})
        if reponse.status_code >= 400:
            erreur = erreur_depuis_reponse(reponse, self.service)
            self._mesures.codes.append(erreur.code)
            raise erreur
        corps = reponse.json()
        erreurs = corps.get("errors") or []
        donnees = corps.get("data")
        if donnees is None:
            premiere = erreurs[0] if erreurs else {}
            extensions = premiere.get("extensions") or {}
            code = extensions.get("code") or extensions.get("classification") or "ERREUR_GRAPHQL"
            self._mesures.codes.append(code)
            raise ErreurService(200, code, premiere.get("message", "Réponse GraphQL sans données"))
        indisponibles = sorted({(e.get("extensions") or {}).get("service", "inconnu") for e in erreurs
                                if (e.get("extensions") or {}).get("code") == "SERVICE_INDISPONIBLE"})
        autres = [e for e in erreurs if (e.get("extensions") or {}).get("code") != "SERVICE_INDISPONIBLE"]
        if autres:
            extensions = autres[0].get("extensions") or {}
            code = extensions.get("code") or extensions.get("classification") or "ERREUR_GRAPHQL"
            self._mesures.codes.append(code)
            raise ErreurService(200, code, autres[0].get("message", "Erreur GraphQL"))
        return donnees, indisponibles
