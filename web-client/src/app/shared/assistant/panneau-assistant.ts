import { Component, ElementRef, effect, inject, signal, viewChild } from '@angular/core';
import { FormsModule } from '@angular/forms';
import { KeyValuePipe } from '@angular/common';
import { MatButtonModule } from '@angular/material/button';
import { MatIconModule } from '@angular/material/icon';
import { MatFormFieldModule } from '@angular/material/form-field';
import { MatInputModule } from '@angular/material/input';
import { MatTooltipModule } from '@angular/material/tooltip';
import { AppelOutil, Mode } from '../../api/assistant';
import { AssistantConversation, CarteAction } from '../../core/assistant/assistant.service';
import { Champ } from '../ui/champ';
import { ModeTechnique } from '../../core/mode-technique.service';
import { langageClair } from '../../core/langage-clair';

const RESULTATS: Record<string, string> = {
  EXECUTEE: 'Exécutée', ECHEC: 'Échec', ANNULEE: 'Annulée', REFUSEE: 'Refusée',
};

/**
 * Panneau de l'assistant, ouvert depuis la barre du haut sur n'importe quelle page (à droite ; plein écran sur
 * téléphone). Réponses en flux, suggestions du rôle, cartes d'action avec « Confirmer » / « Annuler ».
 * Mode technique seulement : une ligne par appel réel (« via GraphQL · dashboard-medical · 84 ms ») et le badge
 * du mode (IA ou règles) ; sinon les textes passent par langageClair (aucun code ni nom de service).
 */
@Component({
  selector: 'app-panneau-assistant',
  imports: [FormsModule, KeyValuePipe, MatButtonModule, MatIconModule, MatFormFieldModule, MatInputModule, MatTooltipModule, Champ],
  templateUrl: './panneau-assistant.html',
  styleUrl: './panneau-assistant.scss',
  host: { role: 'complementary', 'aria-labelledby': 'titre-assistant', 'data-testid': 'panneau-assistant' },
})
export class PanneauAssistant {
  protected readonly conv = inject(AssistantConversation);
  protected readonly mode = inject(ModeTechnique);
  protected readonly saisie = signal('');
  private readonly fil = viewChild<ElementRef<HTMLElement>>('fil');
  private readonly champ = viewChild<ElementRef<HTMLTextAreaElement>>('champ');

  constructor() {
    // la réponse arrive par morceaux : le fil reste calé en bas
    effect(() => {
      this.conv.messages();
      queueMicrotask(() => {
        const e = this.fil()?.nativeElement;
        if (e) {
          e.scrollTop = e.scrollHeight;
        }
      });
    });
    effect(() => {
      if (this.conv.ouvert()) {
        queueMicrotask(() => this.champ()?.nativeElement.focus());
      }
    });
  }

  protected libelleMode(mode: Mode | null): string {
    return mode === 'IA' ? 'Mode IA' : mode === 'REGLES' ? 'Mode règles' : 'Mode inconnu';
  }

  protected ligneAppel(a: AppelOutil): string {
    const base = `via ${a.protocole} · ${a.service} · ${a.duree_ms} ms`;
    return a.succes ? base : `${base} · échec${a.code ? ' ' + a.code : ''}`;
  }

  /** Texte affiché : tel quel en mode technique, en langage clair sinon. */
  protected clair(texte: string | null | undefined): string {
    return this.mode.actif() ? (texte ?? '') : langageClair(texte);
  }

  protected libelleResultat(c: CarteAction): string {
    return RESULTATS[c.etat] ?? '';
  }

  protected heure(iso: string): string {
    return new Intl.DateTimeFormat('fr-TN', { hour: '2-digit', minute: '2-digit', timeZone: 'Africa/Tunis' }).format(new Date(iso));
  }

  protected envoyer(texte = this.saisie()): void {
    if (!texte.trim() || this.conv.enCours()) {
      return;
    }
    this.saisie.set('');
    void this.conv.envoyer(texte);
  }

  protected touche(e: KeyboardEvent): void {
    // Entrée envoie, Maj + Entrée passe à la ligne
    if (e.key === 'Enter' && !e.shiftKey) {
      e.preventDefault();
      this.envoyer();
    }
  }

  /** Les détails gardent l'ordre du serveur (pas de tri alphabétique). */
  protected readonly ordreServeur = () => 0;
}
