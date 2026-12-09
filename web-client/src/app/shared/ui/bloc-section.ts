import { Component, computed, inject, input } from '@angular/core';
import { ModeTechnique } from '../../core/mode-technique.service';

let compteur = 0;

/**
 * Bloc de contenu : titre de section suivi d'un filet fin, actions à droite (contenu projeté [actions]), marge interne de
 * 24 px. Tout le contenu s'aligne sur la même ligne verticale à gauche (bord intérieur du bloc).
 * Surface blanche bordée de 1 px, sans ombre. La section est nommée par son titre (aria-labelledby).
 */
@Component({
  selector: 'app-bloc-section',
  template: `
    <section class="bloc" [class.accent]="accent()" [attr.aria-labelledby]="idTitre">
      <div class="tete">
        <div class="titres">
          <h2 [id]="idTitre">{{ titre() }}</h2>
          @if (sousTitreAffiche()) { <p>{{ sousTitreAffiche() }}</p> }
        </div>
        <div class="actions"><ng-content select="[actions]" /></div>
      </div>
      <div class="corps"><ng-content /></div>
    </section>
  `,
  styles: `
    :host { display: block; min-width: 0; }
    .bloc {
      background: var(--sc-surface);
      border: var(--sc-trait) solid var(--sc-bordure);
      border-radius: var(--sc-rayon);
      padding: var(--sc-e-24);
    }
    /* bloc principal d'un écran : filet d'accent de 3 px en haut (pas sur les petits blocs) */
    .bloc.accent { border-top: 3px solid var(--sc-accent); }
    .tete {
      display: flex;
      flex-wrap: wrap;
      align-items: flex-start;
      justify-content: space-between;
      gap: var(--sc-e-12) var(--sc-e-16);
      padding-bottom: var(--sc-e-12);
      margin-bottom: var(--sc-e-16);
      border-bottom: var(--sc-trait) solid var(--sc-bordure);
    }
    .titres { display: flex; flex-direction: column; gap: var(--sc-e-4); min-width: 0; }
    /* titre de section : 15 px, petites capitales espacées, gris encre (même style que .sc-titre-section) */
    h2 {
      margin: 0;
      font-size: var(--sc-t-15);
      line-height: var(--sc-lh-15);
      font-weight: var(--sc-graisse-forte);
      font-variant-caps: all-small-caps;
      letter-spacing: 0.06em;
      color: var(--sc-encre-secondaire);
    }
    p {
      margin: 0;
      font-size: var(--sc-t-12);
      line-height: var(--sc-lh-12);
      color: var(--sc-encre-secondaire);
    }
    .actions { display: flex; flex-wrap: wrap; align-items: center; gap: var(--sc-e-12); }
    .actions:empty { display: none; }
  `,
})
export class BlocSection {
  readonly titre = input.required<string>();
  readonly sousTitre = input<string>();
  /** Sous-titre du mode technique (protocoles, services), à la place de sousTitre quand le mode est actif. */
  readonly sousTitreTechnique = input<string>();
  private readonly mode = inject(ModeTechnique);
  protected readonly sousTitreAffiche = computed(() => (this.mode.actif() && this.sousTitreTechnique()) || this.sousTitre());
  /** Bloc principal de l'écran : filet d'accent de 3 px en haut. */
  readonly accent = input(false);

  protected readonly idTitre = `bloc-${++compteur}`;
}
