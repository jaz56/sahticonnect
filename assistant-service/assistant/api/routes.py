"""Routes du contrat : messages (SSE), confirmation / annulation d'actions, suggestions, santé."""

from __future__ import annotations

import logging
from collections.abc import AsyncIterator

from fastapi import APIRouter, Depends, Path, Request
from fastapi.responses import StreamingResponse

from .. import langage
from ..erreurs import ErreurApi
from ..moteur import evenements as ev
from ..moteur.suggestions import SUGGESTIONS
from ..securite.actions import ANNULEE, CONFIRMEE
from ..securite.audit import auditer
from ..securite.jetons import Utilisateur
from .schemas import Erreur, MessageRequete, ResultatAction, Sante, StatutAction, Suggestions

_journal = logging.getLogger("assistant.api")
routeur = APIRouter()


def _erreurs(*codes: int) -> dict:
    descriptions = {400: "Requête non conforme au contrat", 401: "Jeton absent ou invalide",
                    403: "Accès refusé", 404: "Ressource inconnue", 409: "Action déjà traitée",
                    410: "Action expirée", 429: "Limite de débit dépassée"}
    return {c: {"model": Erreur, "description": descriptions[c]} for c in codes}


async def utilisateur_courant(request: Request) -> Utilisateur:
    return await request.app.state.verificateur.verifier(request.headers.get("Authorization"))


async def utilisateur_limite(request: Request, utilisateur: Utilisateur = Depends(utilisateur_courant)) -> Utilisateur:
    request.app.state.limite.verifier(utilisateur.sujet)
    return utilisateur


# ---------------------------------------------------------------- POST /conversations/messages
@routeur.post("/conversations/messages", tags=["Conversations"], operation_id="envoyerMessage",
              summary="Envoyer un message à l'assistant (réponse en flux SSE)", response_class=StreamingResponse,
              responses={200: {"description": "Flux d'événements (voir la description de l'API)",
                               "content": {"text/event-stream": {"schema": {"type": "string"}}}},
                         **_erreurs(400, 401, 403, 404, 429)})
async def envoyer_message(requete: MessageRequete, request: Request,
                          utilisateur: Utilisateur = Depends(utilisateur_limite)) -> StreamingResponse:
    etat = request.app.state
    # avant le flux : une conversation inconnue ou d'un autre utilisateur donne un vrai 404
    conversation = etat.conversations.obtenir(requete.conversationId, utilisateur)

    async def flux() -> AsyncIterator[str]:
        try:
            async for e in etat.assistant.repondre(utilisateur, conversation, requete.message):
                yield e.sse()
        except Exception:  # noqa: BLE001 : le flux est déjà ouvert (200), l'erreur part dans un événement
            _journal.exception("Erreur pendant la réponse")
            yield ev.erreur("ERREUR_INTERNE", "Erreur inattendue de l'assistant ; réessayez.").sse()
            yield ev.fin(conversation.id).sse()

    return StreamingResponse(flux(), media_type="text/event-stream",
                             headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})


# ---------------------------------------------------------------- actions
_ID_ACTION = Path(min_length=1, max_length=64, description="Identifiant de l'action proposée (événement action_proposee)")


@routeur.post("/actions/{actionId}/confirmer", tags=["Actions"], operation_id="confirmerAction",
              summary="Confirmer et exécuter une action proposée", response_model=ResultatAction,
              response_model_exclude_none=True,
              responses={200: {"description": "Action exécutée (EXECUTEE) ou refusée par le service appelé (ECHEC)"},
                         **_erreurs(401, 403, 404, 409, 410, 429)})
async def confirmer_action(request: Request, actionId: str = _ID_ACTION,  # noqa: N803 (nom du contrat)
                           utilisateur: Utilisateur = Depends(utilisateur_limite)) -> ResultatAction:
    etat = request.app.state
    try:
        action = etat.magasin_actions.prendre(actionId, utilisateur, CONFIRMEE)
    except ErreurApi as e:
        auditer("CONFIRMATION_REFUSEE", utilisateur, action=actionId, code=e.code)
        raise
    # exécution avec le jeton de CETTE requête : celui de l'utilisateur qui confirme, à l'instant où il confirme
    r = await etat.executeur.executer_action(utilisateur, action)
    if r.ok:
        message = etat.executeur.message_succes(action, r.donnees)
        auditer("EXECUTEE", utilisateur, action=action.id, outil=action.outil, parametres=action.parametres,
                appel=r.appel)
        return ResultatAction(actionId=action.id, outil=action.outil, statut=StatutAction.EXECUTEE, message=message,
                              appel=r.appel)
    auditer("ECHEC", utilisateur, action=action.id, outil=action.outil, parametres=action.parametres, erreur=r.erreur)
    return ResultatAction(actionId=action.id, outil=action.outil, statut=StatutAction.ECHEC,
                          message="L'action n'a pas abouti. " + langage.texte_erreur(
                              r.erreur["code"], r.erreur["message"], r.appel["service"] if r.appel else None), appel=r.appel, erreur=r.erreur)


@routeur.post("/actions/{actionId}/annuler", tags=["Actions"], operation_id="annulerAction",
              summary="Annuler une action proposée (aucun service n'est appelé)", response_model=ResultatAction,
              response_model_exclude_none=True,
              responses={200: {"description": "Action annulée"}, **_erreurs(401, 403, 404, 409, 410, 429)})
async def annuler_action(request: Request, actionId: str = _ID_ACTION,  # noqa: N803
                         utilisateur: Utilisateur = Depends(utilisateur_limite)) -> ResultatAction:
    action = request.app.state.magasin_actions.prendre(actionId, utilisateur, ANNULEE)
    auditer("ANNULEE", utilisateur, action=action.id, outil=action.outil)
    return ResultatAction(actionId=action.id, outil=action.outil, statut=StatutAction.ANNULEE,
                          message="Action annulée, rien n'a été modifié.")


# ---------------------------------------------------------------- suggestions et santé
@routeur.get("/suggestions", tags=["Suggestions"], operation_id="listerSuggestions",
             summary="Questions suggérées selon le rôle de l'utilisateur", response_model=Suggestions,
             responses={200: {"description": "Suggestions du rôle principal et mode actif"}, **_erreurs(401, 403)})
async def lister_suggestions(request: Request, utilisateur: Utilisateur = Depends(utilisateur_courant)) -> Suggestions:
    role = utilisateur.role_principal
    mode, _ = request.app.state.assistant.mode()
    return Suggestions(role=role, mode=mode, suggestions=SUGGESTIONS[role])


@routeur.get("/health", tags=["Santé"], operation_id="sante", response_model=Sante, response_model_exclude_none=True,
             summary="État du service et mode actif (public, utilisé par le healthcheck Docker)",
             responses={200: {"description": "Service démarré"}})
async def sante(request: Request) -> Sante:
    assistant = request.app.state.assistant
    mode, raison = assistant.mode()
    return Sante(statut="UP", mode=mode, iaConfiguree=assistant.ia_configuree, modele=assistant.modele, raison=raison)
