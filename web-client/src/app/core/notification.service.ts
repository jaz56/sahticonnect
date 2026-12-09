import { Injectable, inject } from '@angular/core';
import { MatSnackBar, MatSnackBarConfig } from '@angular/material/snack-bar';
import { ErreurApi } from './erreurs';
import { ModeTechnique } from './mode-technique.service';
import { messageErreurClair } from './langage-clair';

/** Toast discret en haut à droite, sous la barre du haut (ne cache ni le titre ni le contenu principal). */
const TOAST: MatSnackBarConfig = { horizontalPosition: 'right', verticalPosition: 'top' };

/**
 * Messages éphémères (toasts) : erreurs des services, confirmations, alertes en direct. Fond blanc, filet coloré à
 * gauche selon la nature du message (styles .sc-toast-* dans styles/_composants.scss), bouton « Fermer » lisible.
 */
@Injectable({ providedIn: 'root' })
export class NotificationService {
  private readonly snackBar = inject(MatSnackBar);
  private readonly mode = inject(ModeTechnique);

  erreur(erreur: ErreurApi): void {
    // hors mode technique : une phrase claire ; en mode technique : code, service et identifiant de corrélation
    const suivi = erreur.correlationId ? ` (X-Correlation-Id : ${erreur.correlationId})` : '';
    const service = erreur.service ? ` [${erreur.service}]` : '';
    const texte = this.mode.actif() ? `${erreur.code}${service} : ${erreur.message}${suivi}` : messageErreurClair(erreur);
    this.snackBar.open(texte, 'Fermer', {
      ...TOAST,
      duration: 8000,
      panelClass: ['sc-toast', 'sc-toast-erreur'],
    });
  }

  succes(message: string): void {
    this.snackBar.open(message, 'Fermer', { ...TOAST, duration: 4000, panelClass: ['sc-toast', 'sc-toast-succes'] });
  }

  alerte(message: string, niveau: 'CRITIQUE' | 'ELEVEE'): void {
    this.snackBar.open(message, 'Fermer', {
      ...TOAST,
      duration: 6000,
      panelClass: ['sc-toast', niveau === 'CRITIQUE' ? 'sc-toast-critique' : 'sc-toast-elevee'],
    });
  }
}
