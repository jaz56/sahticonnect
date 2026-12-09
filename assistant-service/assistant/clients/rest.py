"""Client REST (JSON) d'un service relayé par la gateway : portail-patient (/api/portail), orchestrateur (/api/orchestrateur)."""

from __future__ import annotations

from .gateway import Gateway, Mesures, erreur_depuis_reponse


class ClientRest:
    def __init__(self, gateway: Gateway, prefixe: str, service: str, jeton: str, mesures: Mesures) -> None:
        self._gateway = gateway
        self._prefixe = prefixe
        self.service = service
        self._jeton = jeton
        self._mesures = mesures

    async def _appel(self, methode: str, chemin: str, params: dict | None = None, corps: object = None):
        reponse = await self._gateway.envoyer(methode, self._prefixe + chemin, self._jeton, self._mesures,
                                              params=params, json=corps,
                                              entetes={"Accept": "application/json"})
        if reponse.status_code >= 400:
            erreur = erreur_depuis_reponse(reponse, self.service)
            self._mesures.codes.append(erreur.code)
            raise erreur
        if reponse.status_code == 204 or not reponse.content:
            return None
        return reponse.json()

    async def get(self, chemin: str, params: dict | None = None):
        return await self._appel("GET", chemin, params=params)

    async def post(self, chemin: str, corps: object = None):
        return await self._appel("POST", chemin, corps=corps)

    async def delete(self, chemin: str):
        return await self._appel("DELETE", chemin)
