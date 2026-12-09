import { Component, inject } from '@angular/core';
import { RouterLink } from '@angular/router';
import { MatButtonModule } from '@angular/material/button';
import { MatIconModule } from '@angular/material/icon';
import { Authentification } from '../../core/auth/authentification.service';
import { ModeTechnique } from '../../core/mode-technique.service';

/**
 * Écran affiché quand le rôle de l'utilisateur ne donne pas accès à la page demandée (garde de route).
 * Une seule ligne d'alignement à gauche : icône, titre, texte et boutons partent du même bord intérieur (24 px).
 */
@Component({
  selector: 'app-acces-refuse',
  imports: [RouterLink, MatButtonModule, MatIconModule],
  template: `
    <div class="sc-page">
      <section class="refus" data-testid="acces-refuse" aria-labelledby="titre-refus">
        <mat-icon class="icone" aria-hidden="true">block</mat-icon>
        <h1 id="titre-refus">Accès refusé</h1>
        <p class="message">Vous n'avez pas accès à cette page avec votre compte.</p>
        <p class="sc-secondaire">
          Vous êtes connecté avec le compte <span class="sc-mono">{{ auth.utilisateur()?.login }}</span>. Si vous pensez que
          c'est une erreur, connectez-vous avec un autre compte.
        </p>
        @if (mode.actif()) {
          <p class="code"><span class="sc-etiquette">403</span> <span class="sc-mono">ACCES_REFUSE</span>
            <span class="sc-t-12 sc-secondaire">rôles du jeton : {{ auth.roles().join(', ') || 'aucun' }} ; droits vérifiés par l'API Gateway à chaque requête</span></p>
        }
        <div class="sc-actions">
          <a mat-flat-button routerLink="/">Retour à l'accueil</a>
          <button mat-stroked-button type="button" (click)="auth.deconnecter()">Changer de compte</button>
        </div>
      </section>
    </div>
  `,
  styles: `
    .refus {
      display: flex;
      flex-direction: column;
      align-items: flex-start;
      gap: var(--sc-e-8);
      max-width: 640px;
      margin: var(--sc-e-48) auto 0;
      padding: var(--sc-e-24);
      background: var(--sc-surface);
      border: var(--sc-trait) solid var(--sc-bordure);
      border-top: 3px solid var(--sc-critique);
      border-radius: var(--sc-rayon);
      box-sizing: border-box;
      width: 100%;
    }
    .icone { color: var(--sc-critique); --sc-icone: 32px; font-size: 32px; width: 32px; height: 32px; }
    h1 { margin: var(--sc-e-8) 0 0; font-size: var(--sc-t-28); line-height: var(--sc-lh-28); font-weight: var(--sc-graisse-forte); }
    p { margin: 0; max-width: 64ch; }
    .message { font-size: var(--sc-t-20); line-height: var(--sc-lh-20); color: var(--sc-encre); }
    .code { display: flex; flex-wrap: wrap; align-items: center; gap: var(--sc-e-8); }
    .sc-actions { margin-top: var(--sc-e-16); }
  `,
})
export default class AccesRefuse {
  protected readonly auth = inject(Authentification);
  protected readonly mode = inject(ModeTechnique);
}
