import { Component, computed, inject, input } from '@angular/core';
import { ModeTechnique } from '../../core/mode-technique.service';
import { RouterLink } from '@angular/router';
import { LigneTechnique } from './ligne-technique';

export interface ElementFil {
  libelle: string;
  /** Lien (absent pour une rubrique sans écran propre, ou pour la page courante). */
  lien?: string;
}

/**
 * En-tête commun d'un écran : bandeau léger sous la barre du haut (surface blanche, filet en bas), sur toute la
 * largeur, contenu limité à 1280 px. Fil d'Ariane, titre (28 px), description facultative, actions à droite
 * (contenu projeté [actions]), ligne technique (protocoles + appel). Le reste du contenu projeté s'affiche sous le titre (ex. : champs du dossier patient).
 * À placer AVANT le conteneur .sc-page de l'écran.
 */
@Component({
  selector: 'app-en-tete-page',
  imports: [RouterLink, LigneTechnique],
  template: `
    <header class="en-tete">
      @if (fil().length > 0) {
        <nav aria-label="Fil d'Ariane">
          <ol class="fil">
            @for (e of fil(); track $index; let dernier = $last) {
              <li>
                @if (e.lien && !dernier) {
                  <a [routerLink]="e.lien">{{ e.libelle }}</a>
                } @else {
                  <span [attr.aria-current]="dernier ? 'page' : null">{{ e.libelle }}</span>
                }
              </li>
            }
          </ol>
        </nav>
      }
      <div class="ligne-titre">
        <div class="titres">
          <h1>{{ titre() }}</h1>
          @if (sousTitreAffiche()) { <p class="sous-titre sc-coupure">{{ sousTitreAffiche() }}</p> }
          @if (appel()) { <app-ligne-technique [protocoles]="protocoles()" [appel]="appel()!" /> }
        </div>
        <div class="actions"><ng-content select="[actions]" /></div>
      </div>
      <ng-content />
    </header>
  `,
  styles: `
    :host {
      display: block;
      background: var(--sc-surface);
      border-bottom: var(--sc-trait) solid var(--sc-bordure);
    }
    .en-tete {
      display: flex;
      flex-direction: column;
      gap: var(--sc-e-8);
      max-width: var(--sc-largeur-contenu);
      margin: 0 auto;
      padding: var(--sc-e-24) var(--sc-e-32);
      box-sizing: border-box;
    }
    .fil {
      display: flex;
      flex-wrap: wrap;
      gap: var(--sc-e-8);
      margin: 0;
      padding: 0;
      list-style: none;
      font-size: var(--sc-t-12);
      line-height: var(--sc-lh-12);
      color: var(--sc-encre-secondaire);
    }
    .fil li + li::before { content: '/'; margin-right: var(--sc-e-8); color: var(--sc-encre-tertiaire); }
    .fil a { color: var(--sc-encre-secondaire); text-decoration: none; }
    .fil a:hover { color: var(--sc-accent); text-decoration: underline; }
    .fil [aria-current] { color: var(--sc-encre); }
    .ligne-titre {
      display: flex;
      flex-wrap: wrap;
      align-items: flex-end;
      justify-content: space-between;
      gap: var(--sc-e-16);
    }
    .titres { min-width: 0; flex: 1 1 320px; display: flex; flex-direction: column; gap: var(--sc-e-8); }
    h1 {
      margin: 0;
      font-size: var(--sc-t-28);
      line-height: var(--sc-lh-28);
      font-weight: var(--sc-graisse-forte);
      letter-spacing: -0.015em;
      color: var(--sc-encre);
    }
    .sous-titre { margin: 0; max-width: 80ch; color: var(--sc-encre-secondaire); }
    .actions { display: flex; flex-wrap: wrap; align-items: center; gap: var(--sc-e-12); }
    .actions:empty { display: none; }
    @media (max-width: 900px) {
      .en-tete { padding: var(--sc-e-16); }
    }
  `,
})
export class EnTetePage {
  readonly fil = input<ElementFil[]>([]);
  readonly titre = input.required<string>();
  readonly sousTitre = input<string>();
  /** Sous-titre du mode technique (protocoles, services), à la place de sousTitre quand le mode est actif. */
  readonly sousTitreTechnique = input<string>();
  private readonly mode = inject(ModeTechnique);
  protected readonly sousTitreAffiche = computed(() => (this.mode.actif() && this.sousTitreTechnique()) || this.sousTitre());
  /** Ligne technique : protocoles (REST, GraphQL, SOAP, SSE…) et appel réel, sous le titre. */
  readonly protocoles = input<string[]>([]);
  readonly appel = input<string>();
}
