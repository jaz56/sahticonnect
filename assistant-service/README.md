# assistant-service : assistant conversationnel SahtiConnect (bonus 4)

Python 3.12 · FastAPI · port **8086** · contrat [`docs/openapi/assistant.yaml`](../docs/openapi/assistant.yaml)

## Rôle

Un chatbot qui répond aux besoins de chaque rôle **en appelant les services existants à travers la gateway**,
avec le jeton de l'utilisateur. Il n'a ni base de données ni accès direct aux services : il ne sait que ce que
les outils lui renvoient.

| Rôle | Outils (* = action, proposée puis exécutée seulement après confirmation) | Protocole · service |
|---|---|---|
| PATIENT | `mes_prochains_rdv`, `creneaux_disponibles`, `prendre_rdv`*, `annuler_rdv`*, `mes_ordonnances_actives`, `suivi_ambulance` (mission en cours par défaut, ou AMB-… indiquée) | REST · portail-patient |
| MEDECIN | `resume_patient`, `patients_a_risque`, `alertes_non_resolues`, `resoudre_alerte`* | GraphQL · dashboard-medical |
| ADMIN | `workflows_en_echec`, `detail_workflow`, `relancer_workflow`* | REST · orchestrateur |
| ADMIN | `verifier_droits_cnam`, `comparer_garanties`, `historique_cnam` | SOAP · dossier-cnam |

Un patient ne travaille que sur **son** dossier : l'identifiant vient du claim `patient_id` du jeton, jamais du message.

## Contrat (contract-first)

| Méthode | Chemin | Réponse |
|---|---|---|
| POST | `/conversations/messages` | flux SSE : `meta` (conversation, mode), `texte`…, `outil_appele` {outil, service, protocole, duree_ms, succes}, `action_proposee` {actionId, resume, details, expireLe}, `erreur`, `fin` |
| POST | `/actions/{actionId}/confirmer` | `ResultatAction` (EXECUTEE / ECHEC) ; 403 autre utilisateur, 404, 409 déjà traitée, 410 expirée |
| POST | `/actions/{actionId}/annuler` | `ResultatAction` (ANNULEE) |
| GET | `/suggestions` | questions types du rôle + mode actif |
| GET | `/health` | `{statut, mode IA/REGLES, iaConfiguree, modele, raison}` (public) |

Erreurs au format `Erreur` commun aux autres services (`NON_AUTHENTIFIE`, `ACCES_REFUSE`, `TROP_DE_REQUETES`…).
`tests/test_contrat.py` vérifie que l'OpenAPI produit par FastAPI correspond au contrat (chemins, opérations,
codes de réponse, schémas et champs).

Via la gateway : `http://localhost:8080/api/assistant/...` (tous les rôles authentifiés, SSE sans délai maximal).

## Structure

```
assistant/
  api/        routes FastAPI + schémas Pydantic (miroir du contrat)
  clients/    gateway (httpx async, jeton relayé, X-Correlation-Id), REST, GraphQL, SOAP
  outils/     un outil = paramètres Pydantic + appel réel + mise en forme ; filtrés par rôle
  securite/   jetons (JWKS Keycloak), actions à confirmer, limite de débit, audit, injection
  moteur/     llm (mode IA, Claude), regles (mode règles), extraction, conversations, bascule
tests/        pytest + respx (gateway simulée : tests/monde.py)
```

## Lancer

Avec toute la plateforme (recommandé) :

```powershell
docker compose up -d --build
# mode IA : renseigner ANTHROPIC_API_KEY dans .env (jamais dans Git), sinon mode règles
```

En local (gateway sur 8080, Keycloak sur 8180) :

```powershell
cd assistant-service
py -3.12 -m venv .venv
.venv\Scripts\pip install -r requirements-dev.txt
$env:KEYCLOAK_JWKS = "http://localhost:8180/realms/sahticonnect/protocol/openid-connect/certs"
.venv\Scripts\python -m assistant          # http://localhost:8086/health
```

| Variable | Défaut | Rôle |
|---|---|---|
| `GATEWAY_URL` | `http://localhost:8080` | adresse de la gateway (dans Docker : `http://api-gateway:8080`) |
| `KEYCLOAK_ISSUER` | `http://localhost:8180/realms/sahticonnect` | issuer exigé (le même que la gateway) |
| `KEYCLOAK_JWKS` | dérivé de l'issuer | clés publiques (dans Docker : `http://keycloak:8080/...`) |
| `KEYCLOAK_AUDIENCE` | `sahticonnect-gateway` | audience exigée |
| `ANTHROPIC_API_KEY` | vide | active le mode IA |
| `ASSISTANT_MODEL` | `claude-haiku-5-5` | modèle Claude |
| `ASSISTANT_LIMITE_PAR_MINUTE` | 20 | messages et confirmations par utilisateur et par minute |
| `ASSISTANT_DUREE_ACTION_S` | 300 | validité d'une action proposée |
| `ASSISTANT_PAUSE_IA_S` | 60 | après une panne de l'API Claude, durée en mode règles avant de réessayer |

## Tester

```powershell
cd assistant-service
.venv\Scripts\python -m pytest -q
# ou en Python 3.12, dans Docker (depuis la racine) :
docker build -f assistant-service/Dockerfile --target tests .
```

| Fichier | Ce qui est vérifié |
|---|---|
| `test_contrat.py` | OpenAPI généré compatible avec `docs/openapi/assistant.yaml` |
| `test_securite.py` | jeton absent, expiré, mauvais issuer/audience/signature ; même jeton relayé ; limite de débit ; corrélation |
| `test_roles.py` | outils visibles et appelables selon le rôle (mode règles et mode IA) |
| `test_outils.py` | chaque outil contre la gateway simulée (respx), erreurs des services, service indisponible |
| `test_actions.py` | confirmation obligatoire, usage unique, expiration 5 min, action d'un autre utilisateur, audit |
| `test_injection.py` | consigne cachée dans un résultat d'outil : aucune action, signalée et tracée |
| `test_regles.py` | mode règles : au moins 15 phrases réelles par rôle, refus des conseils médicaux, suites de conversation |
| `test_formulation.py` | pluriels accordés (0, 1, 2…), jamais « (s) » ; ligne « via » (`outil_appele`) présente quand le résultat est vide |
| `test_ia.py` | mode IA (faux client) : streaming, boucle d'outils, enveloppe « données », bascule IA → règles |

Scénarios de bout en bout (Playwright, mode règles) : `web-client/e2e/assistant.e2e.ts`.

## Choix techniques

**Pourquoi FastAPI.** Le SDK officiel de l'API Claude est en Python ; FastAPI est asynchrone (un flux SSE ouvert
n'occupe pas un thread), valide les entrées avec Pydantic et produit un OpenAPI que l'on compare au contrat.
Les schémas Pydantic des outils servent deux fois : validation des paramètres et `input_schema` donné au modèle.

**Pourquoi relayer le jeton.** L'assistant n'a aucun compte technique : chaque appel à la gateway porte le jeton
de l'utilisateur. La gateway applique donc la même matrice de droits que si l'utilisateur cliquait dans l'application
(un patient ne peut pas lire le GraphQL médecin, un médecin ne peut pas appeler la CNAM), et le portail limite un
patient à son dossier (`X-Patient-Id`). L'assistant ne peut jamais avoir plus de droits que l'utilisateur. Il vérifie
lui-même le jeton (JWKS Keycloak, même issuer et même audience que la gateway) pour choisir les outils du rôle.

**Pourquoi une confirmation.** Un modèle de langage peut se tromper ou être manipulé (texte piégé dans un motif de
rendez-vous, par exemple). Aucun outil d'action n'est exécuté pendant la conversation : il crée une proposition
(`actionId` aléatoire, à usage unique, liée à l'utilisateur, valable 5 minutes) que seul un clic sur « Confirmer »
exécute. Taper « oui » ne suffit pas. Chaque proposition, confirmation, annulation, refus et injection suspectée est
écrite dans le journal d'audit avec l'identifiant de corrélation.

**Deux moteurs.** Mode IA (si `ANTHROPIC_API_KEY`) : API Messages de Claude avec tool use et streaming ; le prompt
système interdit tout conseil médical et toute donnée qui ne vient pas d'un outil. Mode règles (sans clé, ou si
l'API échoue) : reconnaissance d'intentions par mots-clés en français et extraction simple (PAT-, WF-, ALR-, dates,
heures). Mêmes outils, mêmes confirmations : la démo fonctionne hors ligne. Le mode actif est affiché dans `/health`
et dans l'interface.
