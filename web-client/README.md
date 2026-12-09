# web-client (Angular, port 4200)

Client web unique de SahtiConnect. Il consomme les 4 types de services (REST, GraphQL, SOAP, SSE), et
**toutes ses requêtes passent par l'API Gateway** (http://localhost:8080), jamais directement par un service.

## Rôle

**Connexion Keycloak** (OIDC, Authorization Code + PKCE) : le menu découle des **rôles du jeton** (`realm_access.roles`),
il n'y a plus de sélecteur de rôle. La barre du haut affiche le nom de l'utilisateur, ses rôles et le bouton
**Déconnexion**. Un **patient** ne voit que « Mon dossier », sur son propre `patient_id` (claim du jeton) ; le
**médecin** et l'**admin** gardent le sélecteur de **patient** (PAT-0001 … PAT-0005, mémorisé dans le `localStorage`).
Une route hors de ses rôles mène à l'écran **« Accès refusé »**. Comptes de démo (mot de passe `demo`) : `ahmed` …
`hedi` (patients), `dr.chaabane`, `dr.haddad`, `dr.kallel` (médecins), `admin`.

| Écran | Rôle | Protocole (via la gateway) | Ce qu'il montre |
|---|---|---|---|
| Accueil public | déconnecté | – | Présentation (comment ça marche, pour qui, points forts), « Se connecter », accès de démonstration ; aucun terme technique |
| Accueil | Patient | REST | Prochain RDV, ordonnances actives, ambulance en cours, raccourcis |
| Accueil | Médecin | GraphQL `AccueilMedecin` | Patients à risque, alertes non résolues, dernières interventions |
| Accueil | Admin | REST `/workflows` + actuator | Bilan du jour (alertes, prises en charge en cours / facturées / en échec, parts CNAM et patient), état des services en clair, **« Simuler une alerte »** (`POST /workflows/declencher`) |
| Architecture | tous, **mode technique** | actuator | Schéma d'architecture et état technique des services (gateway comprise) ; hors mode technique, redirige vers l'accueil |
| Mon profil | Patient | REST `GET`/`PUT /patients/{id}` | Coordonnées modifiables ; erreurs 400 (`details`) et 409 `EMAIL_DEJA_UTILISE` affichées **sur les champs** |
| Prendre RDV | Patient | REST `/medecins` → `/creneaux` → `POST /rendez-vous` | Médecin → date → créneaux libres → réservation |
| Mes RDV | Patient | REST `/rendez-vous` (`PUT`, `DELETE`) | Liste, déplacement (créneaux libres du même médecin), annulation |
| Ordonnances | Patient | REST `/patients/{id}/ordonnances?actives=` | Filtre « actives » |
| Suivi ambulance | Patient | REST `/urgences/ambulances?patientId=&enCours=true`, puis `/urgences/ambulances/{id}` | Mission en cours du patient affichée directement (sinon « Aucune mission en cours »), rafraîchie toutes les 10 s ; champ AMB-… facultatif pour suivre une autre mission |
| Tableau de bord | Médecin | GraphQL `patients(filtre)` | Patients avec badge de risque, filtres service / pathologie / niveau |
| Fiche patient | Médecin | GraphQL `patient(id)` + `historiqueSoins` + `resoudreAlerte` | **Une seule requête** : profil, couverture (SOAP), constantes (gRPC), alertes, traitements, interventions. Graphique des constantes (Chart.js) rafraîchi toutes les 5 s, historique paginé, bouton « Résoudre » |
| Alertes en direct | Médecin | GraphQL **subscriptions** (WebSocket) | `nouvelleAlerte` → liste en temps réel + notification colorée ; `nouvelleIntervention` → fiche qui apparaît |
| Prises en charge | Admin | REST `/workflows` + **SSE** `/workflows/flux` | Liste filtrée, frise des 5 étapes en langage clair (message brut et durée en mode technique) mise à jour en direct, « Relancer » si échec. Saga d'escalade : badge « Compensée », étape « Aggravation prise en compte » du workflow CRITIQUE, ligne des annulations (ordre inverse) |
| Droits et facturation CNAM | Admin | **SOAP** `/api/cnam/ws` | Les 4 opérations (noms d'opération en mode technique), résultat lisible, erreur expliquée ; en mode technique, code de la Fault et onglet « XML » (enveloppe envoyée, réponse brute) |

**Mode technique** (menu de l'utilisateur, mémorisé dans le navigateur, désactivé par défaut) : sans lui, aucun
protocole, nom de service, URL, code interne ni exception n'est affiché (`core/langage-clair.ts`, pipe `clair`) ;
avec lui, étiquettes de protocole dans la barre latérale, appel réel sous chaque titre (`LigneTechnique`), détails
bruts, ligne « via … » et mode de l'assistant, page Architecture. Vérifié par `e2e/sans-jargon.e2e.ts`.

### Comment chaque protocole est consommé

| Protocole | Côté client | Généré depuis |
|---|---|---|
| REST (portail, orchestrateur) | `PortailService`, `OrchestrateurService` (HttpClient) | `docs/openapi/*.yaml` → openapi-generator `typescript-angular` |
| GraphQL (dashboard) | Apollo Angular : un service par opération (`FichePatientGQL`…) ; HTTP pour les queries et mutations, **WebSocket** (`graphql-ws`) pour les subscriptions | `docs/graphql/dashboard-medical.graphqls` + `src/app/graphql/*.graphql` → graphql-codegen |
| SOAP (CNAM) | `CnamSoapService` : enveloppes XML construites dans l'ordre des `xs:sequence`, réponses et Faults lues avec `DOMParser` | types écrits à la main d'après `docs/wsdl/dossier-cnam.xsd` (`cnam.types.ts`) |
| SSE (orchestrateur) | `FluxWorkflowsService` : `@microsoft/fetch-event-source` (en-tête `Authorization`) encapsulé dans un Observable, reconnexion automatique avec un jeton frais | – |
| REST + SSE (assistant) | `AssistantConversation` : message en `POST` lu en SSE avec `@microsoft/fetch-event-source` (texte au fil de l'eau, `outil_appele`, `action_proposee`), sans reconnexion (le message serait renvoyé) ; confirmation et annulation par le client généré | `docs/openapi/assistant.yaml` → openapi-generator |
| gRPC (telemetrie) | **non consommé directement** : le navigateur ne parle pas gRPC. Les constantes arrivent par GraphQL (le dashboard appelle telemetrie), les alertes par la subscription `nouvelleAlerte` | – |

### Assistant (bonus 4)

Bouton « Assistant » dans la barre du haut, sur toutes les pages (rôles connectés). Le panneau s'ouvre à droite
(plein écran sur téléphone, Échap le ferme) : suggestions du rôle, réponses en flux, une ligne technique discrète par
appel réel (« via GraphQL · dashboard-medical · 84 ms »), cartes d'action avec « Confirmer » / « Annuler » puis le
résultat, badge « Mode IA » ou « Mode règles » (avec la raison en infobulle quand l'IA est en pause). La conversation
est effacée au changement d'utilisateur. Voir [assistant-service](../assistant-service/README.md).

### Authentification

| Élément | Fichier | Rôle |
|---|---|---|
| Configuration OIDC | `core/auth/auth.config.ts` | Realm `sahticonnect`, client public `web-client`, `responseType: 'code'` (PKCE S256), refresh token renouvelé 30 s avant l'expiration (jeton de 5 min), contrôle de session au démarrage |
| Utilisateur | `core/auth/authentification.service.ts` | Signals `connecte`, `utilisateur`, `roles`, `estPatient` ; `jeton()`, `connecter()`, `deconnecter()` (révocation + fin de session Keycloak) |
| Intercepteur | `core/auth/jeton.interceptor.ts` | `Authorization: Bearer` sur les seules requêtes vers la gateway (jamais vers Keycloak ou une autre origine), sauf `/actuator/health` |
| Gardes | `core/auth/role.guard.ts` | `roleGuard('MEDECIN', 'ADMIN')` : non connecté → Keycloak ; rôle absent → `/acces-refuse` |
| WebSocket | `core/graphql/graphql.provider.ts` | `url` asynchrone de graphql-ws : `?access_token=` frais à chaque (re)connexion |
| SSE | `core/flux-workflows.service.ts` | fetch-event-source avec l'en-tête ; reconnexion interne désactivée (elle garderait l'ancien jeton) |

Les gardes et les menus ne sont qu'un **confort** : la sécurité est appliquée par la gateway (et le portail pour
l'appartenance). Un patient qui forge une requête vers le dossier d'un autre reçoit 403 `ACCES_REFUSE`.

### Gestion des erreurs

- **Intercepteur HTTP** : toute erreur est lue au format `Erreur` du contrat (y compris le 503 `SERVICE_INDISPONIBLE` de la
  gateway). Un snackbar affiche le code, le message, le service en cause et le **`X-Correlation-Id`** renvoyé par la
  gateway, pour retrouver la requête dans les journaux.
- **Réponses GraphQL partielles** (`errorPolicy: 'all'`) : un champ distant en panne (couverture SOAP, constantes gRPC,
  historique) est remplacé par une puce **« Service indisponible (dossier-cnam) »**. Le reste de la fiche s'affiche
  normalement.
- **SOAP** : la Fault (`Client` ou `Server`) est affichée dans l'écran CNAM avec le code de son `<detail>`
  (`VIGNETTE_INVALIDE`, `PATIENT_INCONNU`, `SERVICE_INDISPONIBLE`…).
- **SSE** : coupure réseau, flux fermé, 503 de la gateway ou 401 (jeton expiré) → nouvelle tentative, avec un jeton
  frais, après 1 s, 2 s, 4 s… jusqu'à 30 s. L'état du flux est affiché.
- **Subscriptions** : `graphql-ws` se reconnecte avec un délai croissant.

### Format tunisien

Locale `fr-TN` : dates `24/11/2026 14:30` à l'heure de Tunis (UTC+1), montants avec le pipe `dt` (`145,000 DT`,
toujours 3 décimales).

### Captures d'écran

Prises par Playwright contre la stack Docker (`npm run captures`), dans [`docs/captures/`](../docs/captures/).

| | |
|---|---|
| ![Accueil](../docs/captures/01-accueil.png) Accueil | ![Prise de RDV](../docs/captures/02-prise-rdv.png) Prise de RDV (REST) |
| ![Tableau de bord](../docs/captures/03-tableau-de-bord.png) Tableau de bord (GraphQL) | ![Fiche patient](../docs/captures/04-fiche-patient.png) Fiche patient (GraphQL) |
| ![Alertes en direct](../docs/captures/05-alertes-direct.png) Alertes en direct (subscriptions) | ![Workflows](../docs/captures/06-workflows.png) Workflows (REST + SSE) |
| ![CNAM](../docs/captures/07-cnam-soap.png) Droits et facturation CNAM | ![Fault SOAP](../docs/captures/08-cnam-fault-xml.png) SOAP Fault et XML brut (mode technique) |
| ![Réponse partielle](../docs/captures/09-reponse-partielle.png) Réponse partielle : dossier-cnam arrêté, seule la couverture est remplacée par la puce | ![Saga](../docs/captures/10-saga-compensation.png) Saga d'escalade : workflow ELEVEE « Compensé », compensations en ordre inverse |

## Contrat

Le client n'a pas de contrat propre : il est **généré depuis ceux des services** (`docs/`, source de vérité).

```powershell
npm run generate:api       # docs/openapi/portail-patient.yaml, orchestrateur.yaml, assistant.yaml → src/app/api/ (openapi-generator 7.16.0)
npm run generate:graphql   # docs/graphql/dashboard-medical.graphqls + src/app/graphql/*.graphql → src/app/graphql/generated.ts
npm run generate           # les deux (lancé automatiquement avant start, build et test)
```

- Le code généré n'est **pas versionné** (`.gitignore`). Il est régénéré à chaque build, y compris dans l'image Docker.
- Une opération GraphQL qui ne respecte pas le schéma fait échouer la génération. Un contrat REST qui change casse la
  compilation là où le client l'utilise.
- `SET_TAGS_FOR_ALL_OPERATIONS` regroupe chaque contrat REST en un seul service (les tags accentués du portail, comme
  « Médecins », donneraient sinon des noms de classe peu lisibles).

## Lancer

Prérequis : **Node ≥ 22.22** (Angular 22), et Java pour openapi-generator (déjà présent pour les services).

```powershell
cd web-client
npm install
npm start                  # génère les clients puis http://localhost:4200 (la gateway doit tourner sur 8080)
```

Avec Docker, le client fait partie de la stack : `docker compose up --build -d`, puis http://localhost:4200.
- **Image** : build multi-stage. Une étape Node (avec un JRE pour openapi-generator) génère les clients depuis
  `docs/` puis construit l'application. L'étape finale nginx sert les fichiers statiques, avec un repli vers
  `index.html` pour le routing Angular (`nginx.conf`).
- **Conteneur** : port 4200 sur la machine, `depends_on: api-gateway (healthy)`.

## Tester

```powershell
npm test                   # 47 tests unitaires (Vitest) :
                           #  - assistant : POST + Bearer, texte en flux, appels et cartes d'action, confirmation, 410 et 429 ;
                           #  - CnamSoapService : enveloppes des 4 opérations, réponses, Fault Client, Fault de la gateway, transport ;
                           #  - intercepteur d'erreurs : schéma Erreur, X-Correlation-Id, details par champ, SANS_NOTIFICATION ;
                           #  - intercepteur de jeton : Bearer vers la gateway seulement, pas sur /actuator/health ni vers Keycloak ;
                           #  - gardes de rôle : non connecté → Keycloak, rôle absent → /acces-refuse ; lecture du jeton (rôles, patient_id) ;
                           #  - pipe dt ; flux SSE (en-tête Authorization, reconnexion avec délai croissant et jeton frais, désabonnement) ;
                           #  - fusion liste REST + flux SSE (workflows) : une réponse REST plus ancienne n'écrase pas un état reçu par SSE ;
                           #  - composants : fiche patient avec réponse partielle (puces), frise du workflow (statuts, relance),
                           #    suivi ambulance (mission en cours sans identifiant, aucune mission, ?mission=AMB-…)

# Bonus Playwright, contre la stack Docker complète (docker compose up -d) ; inclut la saga d'escalade (badge « Compensé »)
npx playwright install chromium   # une fois
npm run e2e                # connexion par la vraie page Keycloak, puis : ahmed prend un RDV et le retrouve ;
                           # ahmed → écran médecin « Accès refusé », dossier PAT-0002 → 403 (même avec X-Patient-Id forgé) ;
                           # dr.chaabane voit l'alerte en direct (WebSocket ?access_token) → FACTUREE chez admin (SSE) ;
                           # admin : saga d'escalade
npx playwright test assistant   # assistant en mode règles : ahmed (RDV lus puis pris et confirmé), leila (résultats
                           # vides, ligne « via » affichée), dr.chaabane (patients à risque, GraphQL), admin (workflow
                           # de démonstration WF-AAAA-900001 en échec → relance confirmée → FACTUREE ; aucun service arrêté)
# Données de démo : photographiées avant les tests et restaurées à la fin (e2e/donnees-demo.ts, docker compose exec
# postgres) ; RDV, alertes, workflows… créés par les tests ne restent pas. $env:E2E_REMISE_EN_ETAT='0' pour désactiver.
npm run captures           # régénère docs/captures/
```

## Système de design

Direction « dossier clinique » : sobre, dense, lisible, inspirée des logiciels hospitaliers et des moniteurs de constantes.
La page de connexion Keycloak porte la même identité (thème `docker/keycloak/themes/sahticonnect`).

| Élément | Où | Contenu |
|---|---|---|
| Tokens | `src/styles/_tokens.scss` | Couleurs (encre `#13212B` pour la barre latérale, un seul accent `#0F5C63`, gravité réservée aux niveaux), polices, 6 tailles (12, 14, 15, 20, 28, 32), grille de 8 px, rayons, hauteurs (champ 40 px, bouton 36 px) |
| Thème Material 3 | `src/styles/_theme.scss` | Champs, boutons, onglets, bascules, interrupteur, menus, dialogues, infobulles, toasts réglés un par un : coins de 6 px, ombres réservées à ce qui flotte, désactivé lisible (AA) |
| Mise en page | `src/styles/_composants.scss` | Primitives `sc-stack`, `sc-cluster` (`--champs` : champ + bouton alignés en bas), `sc-form-grid` (16 / 20 px), `sc-actions` (24 px au-dessus) ; filet de sécurité : 12 px entre deux contrôles voisins même hors primitives |
| Composants | `src/app/shared/ui/` | `en-tete-page` (bandeau, fil d'Ariane, ligne technique), `bloc-section` (filet d'accent pour le bloc principal), `champ` (libellé AU-DESSUS), `badge-niveau`, `valeur-mono`, `moniteur-constante`, `etat-vide`, `etat-erreur`, `ligne-technique`, pipe `libelleCode` |
| Icônes, titres | `public/`, `core/titre.strategy.ts` | Favicon SVG (tracé de pouls) + PNG 32/192/512, apple-touch-icon, ICO, manifest, générés depuis le SVG par `node scripts/generer-icones.mjs` ; onglets « Fiche patient · SahtiConnect » |
| Démonstration | `/design` (`ng serve` seulement) | Couleurs avec contrastes mesurés, typographie, espacements, formes, composants |

Polices hébergées avec l'application (paquets `@fontsource`, aucune requête vers un service externe) : **Source Sans 3**
pour l'interface, **IBM Plex Mono** pour tous les chiffres et identifiants, **Material Symbols Outlined** pour les icônes.

**Contrôle automatique** : `npx playwright test mise-en-page` parcourt tous les écrans des 3 rôles à 1440 et 390 px et
échoue au premier défaut d'espacement, d'alignement, de libellé, de défilement horizontal ou de débordement
(rapport complet : `test-results/mise-en-page/`). Captures avant/après : [`docs/captures/refonte/`](../docs/captures/refonte/).
## Choix techniques

- **Angular 22.3** (dernière version stable) : composants standalone, signals, détection des changements sans zone.js
  (zoneless), routes en lazy loading (un chunk par écran), nouvelle syntaxe de contrôle (`@if`, `@for`).
- **Angular Material 3**, thème clair (azur et cyan) et couleurs de niveau dédiées (critique, élevée, modérée,
  faible). Mise en page responsive : menu en tiroir sous 900 px.
- **Bundle initial** : environ 1 Mo (217 ko compressé), surtout Angular Material. Chart.js n'est chargé qu'avec la fiche
  patient. Les budgets d'`angular.json` sont fixés à 1,2 / 1,5 Mo (la bibliothèque OIDC ajoute environ 22 ko).
- **Apollo Client 4** : les options par défaut (`errorPolicy: 'all'`) sont déclarées par augmentation de module, ce qui
  type les résultats en conséquence. Le lien est séparé : HTTP pour les queries et mutations (via HttpClient, donc via
  l'intercepteur), WebSocket pour les subscriptions.
- **graphql-codegen** : `typescript-operations` (v7) génère lui-même les enums et inputs utilisés, en types union.
  Le plugin `typescript` n'est donc pas ajouté (il les aurait déclarés en double).
- **SOAP sans bibliothèque** : un navigateur n'a pas de pile SOAP. Construire l'XML à la main, dans l'ordre exact du
  XSD, et le relire avec `DOMParser` suffit pour 4 opérations, et montre ce qu'est réellement une enveloppe.
- **angular-auth-oidc-client 22** pour l'OIDC : certifiée OpenID Foundation, maintenue au rythme d'Angular (version
  22 pour Angular 22, compatible standalone et zoneless), indépendante du fournisseur (aucune dépendance à
  Keycloak : changer d'IdP ne change que l'`authority`), Code + PKCE, refresh token et révocation intégrés.
  Écartées : `keycloak-angular` (lié à Keycloak, et à `keycloak-js` dont les versions suivent le serveur) et
  `angular-oauth2-oidc` (moins suivie, versions en retard sur Angular).
- **@microsoft/fetch-event-source plutôt qu'EventSource** : l'`EventSource` natif ne peut pas envoyer d'en-tête
  `Authorization`, il faudrait mettre le jeton dans l'URL (journaux, historique). fetch-event-source s'appuie sur
  `fetch` et garde le format SSE ; l'Observable ajoute la reconnexion avec jeton frais et l'annulation au
  désabonnement.
