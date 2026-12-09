import { Component, computed, effect, inject, signal } from '@angular/core';
import { DatePipe } from '@angular/common';
import { MatSlideToggleModule } from '@angular/material/slide-toggle';
import { Ordonnance, PortailService } from '../../../api/portail';
import { SessionService } from '../../../core/session.service';
import { BlocSection, ElementFil, EnTetePage, EtatVide, ValeurMono } from '../../../shared/ui';

/** Ordonnances du patient (REST), actives seulement ou toutes ; une ordonnance par bloc, lignes de traitement en liste. */
@Component({
  selector: 'app-ordonnances',
  imports: [DatePipe, MatSlideToggleModule, BlocSection, EnTetePage, EtatVide, ValeurMono],
  template: `
    <app-en-tete-page [fil]="fil()" titre="Ordonnances" [protocoles]="['REST']"
                      [appel]="'GET /api/portail/patients/' + session.patientId() + '/ordonnances?actives=' + actives()">
      <mat-slide-toggle actions hideIcon [checked]="actives()" (change)="actives.set($event.checked)" data-testid="filtre-actives">
        Seulement les ordonnances actives
      </mat-slide-toggle>
    </app-en-tete-page>

    <div class="sc-page">
      <div class="liste">
        @for (o of ordonnances(); track o.id) {
          <app-bloc-section [titre]="'Ordonnance ' + o.id" [sousTitre]="o.medecinNom" [attr.data-ordonnance]="o.id">
            <div class="sc-stack">
              <dl class="sc-champs">
                <div><dt>Émise le</dt><dd><app-valeur-mono [valeur]="o.dateEmission | date: 'dd/MM/yyyy'" /></dd></div>
                @if (o.dateFinValidite) { <div><dt>Valable jusqu'au</dt><dd><app-valeur-mono [valeur]="o.dateFinValidite | date: 'dd/MM/yyyy'" /></dd></div> }
                <div><dt>Renouvelable</dt><dd>{{ o.renouvelable ? 'Oui' : 'Non' }}</dd></div>
              </dl>
              <ul class="lignes">
                @for (l of o.lignes; track l.medicament) {
                  <li>
                    <span class="medicament">{{ l.medicament }}</span>
                    <span class="sc-secondaire">{{ l.posologie }}@if (l.dureeJours) {, pendant <app-valeur-mono [valeur]="l.dureeJours" unite="jours" />}</span>
                  </li>
                }
              </ul>
              @if (o.remarques) { <p class="remarques">{{ o.remarques }}</p> }
            </div>
          </app-bloc-section>
        } @empty {
          <app-etat-vide [message]="actives() ? 'Aucune ordonnance active.' : 'Aucune ordonnance.'" />
        }
      </div>
    </div>
  `,
  styles: `
    .liste { display: grid; grid-template-columns: repeat(auto-fill, minmax(min(360px, 100%), 1fr)); gap: var(--sc-e-16); align-items: start; }
    .lignes { margin: 0; padding: 0; list-style: none; display: flex; flex-direction: column; gap: var(--sc-e-12); }
    .lignes li { display: flex; flex-direction: column; gap: var(--sc-e-4); padding-left: var(--sc-e-12); border-left: 2px solid var(--sc-bordure); }
    .medicament { font-weight: var(--sc-graisse-forte); }
    .remarques { margin: 0; color: var(--sc-encre-secondaire); }
  `,
})
export default class Ordonnances {
  private readonly portail = inject(PortailService);
  protected readonly session = inject(SessionService);
  protected readonly fil = computed<ElementFil[]>(() => [{ libelle: this.session.titreDossier() }, { libelle: 'Ordonnances' }]);
  protected readonly actives = signal(true);
  protected readonly ordonnances = signal<Ordonnance[]>([]);

  constructor() {
    effect(() => {
      const id = this.session.patientId();
      const actives = this.actives();
      this.portail.listerOrdonnancesPatient({ id, actives }).subscribe((o) => this.ordonnances.set(o));
    });
  }
}
