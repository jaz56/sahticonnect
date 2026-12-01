import { Component, input } from '@angular/core';

/**
 * Champ de formulaire : libellé AU-DESSUS du champ (jamais de libellé flottant), relié au contrôle par « pour »
 * (l'id du mat-select ou de l'input). Le champ Material est projeté tel quel ; son mat-hint ou mat-error s'affiche
 * sous le champ, aligné sur son bord gauche. À placer dans une sc-form-grid : les champs ne peuvent plus se toucher.
 *
 *   <app-champ libelle="Patient" pour="verif-patient">
 *     <mat-form-field appearance="outline" subscriptSizing="dynamic"><mat-select id="verif-patient" …/></mat-form-field>
 *   </app-champ>
 */
@Component({
  selector: 'app-champ',
  template: `
    <label class="libelle" [attr.for]="pour()">{{ libelle() }}@if (facultatif()) { <span class="facultatif">(facultatif)</span> }</label>
    <ng-content />
  `,
  styles: `
    :host { display: flex; flex-direction: column; gap: var(--sc-e-8); min-width: 0; }
    :host ::ng-deep .mat-mdc-form-field { width: 100%; }
    .libelle {
      font-size: var(--sc-t-12);
      line-height: var(--sc-lh-12);
      font-weight: var(--sc-graisse-forte);
      color: var(--sc-encre);
    }
    .facultatif { margin-left: var(--sc-e-4); font-weight: var(--sc-graisse-normale); color: var(--sc-encre-secondaire); }
  `,
})
export class Champ {
  readonly libelle = input.required<string>();
  /** id du contrôle (mat-select, input) : clic sur le libellé = focus du champ, nom accessible. */
  readonly pour = input<string>();
  readonly facultatif = input(false);
}
