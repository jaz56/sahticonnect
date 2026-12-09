import { HttpContext, HttpErrorResponse } from '@angular/common/http';
import { Injectable, computed, effect, inject, signal } from '@angular/core';
import { firstValueFrom } from 'rxjs';
import { environment } from '../../../environments/environment';
import {
  AppelOutil, AssistantService as ClientAssistant, EvenementActionProposee, Mode, ResultatAction, StatutAction,
} from '../../api/assistant';
import { Authentification } from '../auth/authentification.service';
import { SANS_NOTIFICATION, lireErreur } from '../erreurs';
import { OUVREUR_SSE } from '../flux-workflows.service';

/** État d'une carte d'action : proposée, envoi en cours, puis résultat (ou expirée / déjà traitée côté serveur). */
export type EtatCarte = 'PROPOSEE' | 'ENVOI' | StatutAction | 'REFUSEE';

export interface CarteAction extends EvenementActionProposee {
  etat: EtatCarte;
  /** Message du résultat (ou de l'erreur) après confirmation / annulation. */
  message?: string;
  appel?: AppelOutil;
}

export interface MessageAssistant {
  id: number;
  auteur: 'utilisateur' | 'assistant';
  texte: string;
  /** Appels réels aux services (événements outil_appele), affichés en ligne technique sous la réponse. */
  appels: AppelOutil[];
  actions: CarteAction[];
  enCours: boolean;
  erreur?: string;
}

/**
 * Conversation avec l'assistant-service, via la gateway (/api/assistant), avec le jeton de l'utilisateur.
 * <ul>
 *   <li>message : POST /conversations/messages, réponse en SSE (fetch-event-source : POST + en-tête Authorization,
 *       ce que l'EventSource du navigateur ne sait pas faire) ; les morceaux de texte s'ajoutent au fil de l'eau ;</li>
 *   <li>actions : jamais exécutées par la conversation ; la carte « Confirmer » appelle POST /actions/{id}/confirmer
 *       (client généré depuis le contrat docs/openapi/assistant.yaml).</li>
 * </ul>
 */
@Injectable({ providedIn: 'root' })
export class AssistantConversation {
  private readonly client = inject(ClientAssistant);
  private readonly auth = inject(Authentification);
  private readonly ouvreur = inject(OUVREUR_SSE);

  readonly ouvert = signal(false);
  readonly messages = signal<MessageAssistant[]>([]);
  readonly mode = signal<Mode | null>(null);
  /** Pourquoi le mode règles est utilisé alors que l'IA est configurée (API injoignable…). */
  readonly raison = signal<string | null>(null);
  readonly suggestions = signal<string[]>([]);
  readonly enCours = computed(() => this.messages().some((m) => m.enCours));

  private conversationId: string | null = null;
  private compteur = 0;
  private controleur: AbortController | null = null;

  constructor() {
    // changement d'utilisateur (déconnexion, autre compte) : la conversation ne le suit jamais
    let login: string | null = null;
    effect(() => {
      const courant = this.auth.utilisateur()?.login ?? null;
      if (courant !== login) {
        login = courant;
        this.nouvelleConversation();
        this.suggestions.set([]);
        this.mode.set(null);
        if (!courant) {
          this.ouvert.set(false);
        }
      }
    });
  }

  basculer(): void {
    this.ouvert.update((o) => !o);
    if (this.ouvert() && this.suggestions().length === 0) {
      this.chargerSuggestions();
    }
  }

  chargerSuggestions(): void {
    this.client.listerSuggestions('body', false, { context: new HttpContext().set(SANS_NOTIFICATION, true) }).subscribe({
      next: (s) => {
        this.suggestions.set(s.suggestions);
        this.mode.set(s.mode);
      },
      error: () => this.suggestions.set([]),
    });
  }

  nouvelleConversation(): void {
    this.controleur?.abort();
    this.controleur = null;
    this.conversationId = null;
    this.messages.set([]);
  }

  async envoyer(texte: string): Promise<void> {
    const message = texte.trim();
    if (!message || this.enCours()) {
      return;
    }
    this.ajouter({ auteur: 'utilisateur', texte: message, appels: [], actions: [], enCours: false });
    const id = this.ajouter({ auteur: 'assistant', texte: '', appels: [], actions: [], enCours: true });
    const controleur = new AbortController();
    this.controleur = controleur;

    const jeton = await this.auth.jeton();
    const headers: Record<string, string> = { 'Content-Type': 'application/json', Accept: 'text/event-stream' };
    if (jeton) {
      headers['Authorization'] = `Bearer ${jeton}`;
    }
    const corps = this.conversationId ? { conversationId: this.conversationId, message } : { message };
    try {
      await this.ouvreur(`${environment.assistantUrl}/conversations/messages`, {
        method: 'POST',
        headers,
        body: JSON.stringify(corps),
        signal: controleur.signal,
        openWhenHidden: true,
        onopen: async (reponse) => {
          if (!reponse.ok) {
            throw new ErreurOuverture(await messageErreur(reponse));
          }
        },
        onmessage: (evenement) => this.traiter(id, evenement.event, evenement.data),
        onclose: () => {
          throw new FinFlux(); // réponse complète : surtout pas de reconnexion (le message serait renvoyé)
        },
        onerror: (erreur) => {
          throw erreur;
        },
      });
    } catch (e) {
      if (!(e instanceof FinFlux) && !controleur.signal.aborted) {
        const texteErreur = e instanceof ErreurOuverture ? e.message : "L'assistant ne répond pas (gateway ou assistant-service indisponible).";
        this.maj(id, (m) => ({ ...m, erreur: texteErreur }));
      }
    } finally {
      this.maj(id, (m) => ({ ...m, enCours: false }));
    }
  }

  async confirmer(actionId: string): Promise<void> {
    await this.repondreAction(actionId, (contexte) => this.client.confirmerAction({ actionId }, 'body', false, { context: contexte }));
  }

  async annuler(actionId: string): Promise<void> {
    await this.repondreAction(actionId, (contexte) => this.client.annulerAction({ actionId }, 'body', false, { context: contexte }));
  }

  private async repondreAction(actionId: string, appel: (c: HttpContext) => import('rxjs').Observable<ResultatAction>): Promise<void> {
    this.majCarte(actionId, (c) => ({ ...c, etat: 'ENVOI' }));
    try {
      const r = await firstValueFrom(appel(new HttpContext().set(SANS_NOTIFICATION, true)));
      const message = r.erreur ? `${r.message} (${r.erreur.code} : ${r.erreur.message})` : r.message;
      this.majCarte(actionId, (c) => ({ ...c, etat: r.statut, message, appel: r.appel }));
    } catch (e) {
      // 409 déjà traitée, 410 expirée, 403 autre utilisateur… : la carte affiche la raison, sans snackbar
      const erreur = e instanceof HttpErrorResponse ? lireErreur(e) : null;
      this.majCarte(actionId, (c) => ({ ...c, etat: 'REFUSEE', message: erreur?.message ?? 'Action impossible.' }));
    }
  }

  private traiter(id: number, nom: string, donnees: string): void {
    let d: Record<string, unknown>;
    try {
      d = JSON.parse(donnees);
    } catch {
      return;
    }
    switch (nom) {
      case 'meta':
        this.conversationId = String(d['conversationId']);
        this.mode.set(d['mode'] as Mode);
        this.raison.set((d['raison'] as string | undefined) ?? null);
        break;
      case 'texte':
        this.maj(id, (m) => ({ ...m, texte: m.texte + String(d['texte'] ?? '') }));
        break;
      case 'outil_appele':
        this.maj(id, (m) => ({ ...m, appels: [...m.appels, d as unknown as AppelOutil] }));
        break;
      case 'action_proposee':
        this.maj(id, (m) => ({ ...m, actions: [...m.actions, { ...(d as unknown as EvenementActionProposee), etat: 'PROPOSEE' }] }));
        break;
      case 'erreur':
        this.maj(id, (m) => ({ ...m, erreur: String(d['message'] ?? 'Erreur') }));
        break;
    }
  }

  private ajouter(m: Omit<MessageAssistant, 'id'>): number {
    const id = ++this.compteur;
    this.messages.update((liste) => [...liste, { ...m, id }]);
    return id;
  }

  private maj(id: number, f: (m: MessageAssistant) => MessageAssistant): void {
    this.messages.update((liste) => liste.map((m) => (m.id === id ? f(m) : m)));
  }

  private majCarte(actionId: string, f: (c: CarteAction) => CarteAction): void {
    this.messages.update((liste) => liste.map((m) => m.actions.some((a) => a.actionId === actionId)
      ? { ...m, actions: m.actions.map((a) => (a.actionId === actionId ? f(a) : a)) }
      : m));
  }
}

class FinFlux extends Error {}
class ErreurOuverture extends Error {}

/** Message d'une réponse d'erreur au format Erreur (401, 403, 429, 503 de la gateway…). */
async function messageErreur(reponse: Response): Promise<string> {
  try {
    const corps = await reponse.json();
    if (corps && typeof corps.message === 'string') {
      return corps.message;
    }
  } catch {
    /* corps illisible */
  }
  return `L'assistant a refusé la demande (HTTP ${reponse.status}).`;
}
