import { Component, computed, inject, signal } from '@angular/core';
import { DatePipe, DecimalPipe } from '@angular/common';
import { RouterLink } from '@angular/router';
import { MatButtonModule } from '@angular/material/button';
import { MatProgressBarModule } from '@angular/material/progress-bar';
import { AccueilMedecinGQL, AccueilMedecinQuery } from '../../graphql/generated';
import { Authentification } from '../../core/auth/authentification.service';
import { SessionService } from '../../core/session.service';
import { LIBELLES_CONSTANTES } from '../../shared/libelles';
import { BadgeNiveau, BlocSection, EnTetePage, EtatErreur, EtatVide, LangageClairPipe, LibelleCodePipe, ValeurMono } from '../../shared/ui';

type PatientAccueil = AccueilMedecinQuery['patients'][number];
const ORDRE_RISQUE: Record<string, number> = { CRITIQUE: 0, ELEVE: 1, MODERE: 2, FAIBLE: 3 };

/**
 * Accueil du médecin : patients à risque (élevé ou critique), alertes non résolues (les plus récentes d'abord) et
 * dernières interventions organisées. Une seule requête au dossier médical ; le tri se fait ici.
 */
@Component({
  selector: 'app-accueil-medecin',
  imports: [DatePipe, DecimalPipe, RouterLink, MatButtonModule, MatProgressBarModule, BadgeNiveau, BlocSection, EnTetePage, EtatErreur,
    EtatVide, LangageClairPipe, LibelleCodePipe, ValeurMono],
  template: `
    <app-en-tete-page [titre]="'Bonjour, ' + (auth.utilisateur()?.nom ?? '')" sousTitre="Vos patients suivis à domicile"
                      [protocoles]="['GraphQL']" appel="query AccueilMedecin : patients { niveauRisque, alertes, interventions }">
      <a actions mat-stroked-button routerLink="/medecin/alertes">Alertes en direct</a>
    </app-en-tete-page>
    <div class="sc-page" data-testid="accueil-medecin">
      @if (chargement()) { <mat-progress-bar class="sc-chargement" mode="indeterminate" aria-label="Chargement" /> }
      @if (erreur()) { <app-etat-erreur message="Le dossier médical est momentanément indisponible." detail="Réessayez dans quelques instants." /> }

      <div class="grille">
        <app-bloc-section titre="Patients à risque" [accent]="true" data-testid="accueil-patients-risque"
                          [sousTitre]="aRisque().length === 0 ? '' : aRisque().length + (aRisque().length > 1 ? ' patients' : ' patient') + ', les plus fragiles en premier'">
          @if (aRisque().length > 0) {
            <ul class="liste">
              @for (p of aRisque(); track p.id) {
                <li class="ligne-lien">
                  <a [routerLink]="['/medecin/patients', p.id]" (click)="session.choisirPatient(p.id)">
                    <span class="fort">{{ p.prenom }} {{ p.nom }}</span>
                    <span class="sc-t-12 sc-secondaire">{{ p.pathologie }} · {{ nonResolues(p) }} alerte{{ nonResolues(p) > 1 ? 's' : '' }} à traiter</span>
                  </a>
                  <app-badge-niveau [valeur]="p.niveauRisque" />
                </li>
              }
            </ul>
          } @else if (!chargement()) {
            <app-etat-vide message="Aucun patient à risque élevé ou critique." />
          }
          <div class="sc-actions"><a mat-stroked-button routerLink="/medecin/tableau-de-bord">Tous les patients</a></div>
        </app-bloc-section>

        <app-bloc-section titre="Alertes non résolues" data-testid="accueil-alertes"
                          [sousTitre]="alertes().length === 0 ? '' : alertes().length + (alertes().length > 1 ? ' alertes' : ' alerte') + ', la plus récente en premier'">
          @if (alertes().length > 0) {
            <ul class="liste">
              @for (a of alertes().slice(0, 6); track a.id) {
                <li class="ligne-lien">
                  <a [routerLink]="['/medecin/patients', a.patient.id]" (click)="session.choisirPatient(a.patient.id)">
                    <span class="fort">{{ a.patient.prenom }} {{ a.patient.nom }} · {{ constante(a.typeConstante) }} {{ a.valeur | number: '1.0-1' }}</span>
                    <span class="sc-t-12 sc-secondaire">{{ a.statut | libelleCode }}, {{ a.horodatage | date: 'dd/MM à HH:mm' }}</span>
                  </a>
                  <app-badge-niveau [valeur]="a.niveau" />
                </li>
              }
            </ul>
          } @else if (!chargement()) {
            <app-etat-vide message="Aucune alerte à traiter." />
          }
        </app-bloc-section>
      </div>

      <app-bloc-section titre="Dernières interventions" data-testid="accueil-interventions">
        @if (interventions().length > 0) {
          <ul class="liste">
            @for (i of interventions(); track i.id) {
              <li class="ligne-lien">
                <a [routerLink]="['/medecin/patients', i.patient.id]" (click)="session.choisirPatient(i.patient.id)">
                  <span class="fort">{{ i.type | libelleCode }} · {{ i.patient.prenom }} {{ i.patient.nom }}</span>
                  <span class="sc-t-12 sc-secondaire sc-coupure">{{ i.description | clair }}</span>
                </a>
                <span class="sc-cluster fin">
                  <app-badge-niveau [valeur]="i.statutFacturation" />
                  <app-valeur-mono [valeur]="i.dateCreation | date: 'dd/MM HH:mm'" />
                </span>
              </li>
            }
          </ul>
        } @else if (!chargement()) {
          <app-etat-vide message="Aucune intervention pour l'instant." />
        }
      </app-bloc-section>
    </div>
  `,
  styleUrl: './accueil-roles.scss',
})
export class AccueilMedecin {
  private readonly gql = inject(AccueilMedecinGQL);
  protected readonly auth = inject(Authentification);
  protected readonly session = inject(SessionService);

  private readonly patients = signal<PatientAccueil[]>([]);
  protected readonly chargement = signal(true);
  protected readonly erreur = signal(false);

  protected readonly aRisque = computed(() =>
    this.patients()
      .filter((p) => p.niveauRisque === 'CRITIQUE' || p.niveauRisque === 'ELEVE')
      .sort((a, b) => ORDRE_RISQUE[a.niveauRisque] - ORDRE_RISQUE[b.niveauRisque] || this.nonResolues(b) - this.nonResolues(a)),
  );
  protected readonly alertes = computed(() =>
    this.patients()
      .flatMap((p) => p.alertes.filter((a) => a.statut !== 'RESOLUE').map((a) => ({ ...a, patient: p })))
      .sort((a, b) => b.horodatage.localeCompare(a.horodatage)),
  );
  protected readonly interventions = computed(() =>
    this.patients()
      .flatMap((p) => p.interventions.map((i) => ({ ...i, patient: p })))
      .sort((a, b) => b.dateCreation.localeCompare(a.dateCreation))
      .slice(0, 5),
  );

  constructor() {
    this.gql.fetch({ fetchPolicy: 'network-only' }).subscribe({
      next: (r) => {
        this.patients.set(r.data?.patients ?? []);
        this.chargement.set(false);
      },
      error: () => {
        this.erreur.set(true);
        this.chargement.set(false);
      },
    });
  }

  protected nonResolues(p: PatientAccueil): number {
    return p.alertes.filter((a) => a.statut !== 'RESOLUE').length;
  }

  protected constante(type: string): string {
    return LIBELLES_CONSTANTES[type] ?? type;
  }
}
