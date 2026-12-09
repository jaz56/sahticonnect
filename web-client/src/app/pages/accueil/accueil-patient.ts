import { Component, computed, inject, signal } from '@angular/core';
import { DatePipe } from '@angular/common';
import { RouterLink } from '@angular/router';
import { toSignal } from '@angular/core/rxjs-interop';
import { MatButtonModule } from '@angular/material/button';
import { MatIconModule } from '@angular/material/icon';
import { catchError, of } from 'rxjs';
import { Medecin, MissionAmbulance, Ordonnance, PortailService, RendezVous } from '../../api/portail';
import { SessionService } from '../../core/session.service';
import { Authentification } from '../../core/auth/authentification.service';
import { AssistantConversation } from '../../core/assistant/assistant.service';
import { sansNotification } from '../../core/erreurs';
import { BadgeNiveau, BlocSection, EnTetePage, EtatVide } from '../../shared/ui';

const TYPES: Record<string, string> = {
  PRESENTIEL: 'au cabinet', TELECONSULTATION: 'en téléconsultation', DOMICILE: 'à domicile', URGENCE: 'en urgence',
};

/**
 * Accueil du patient connecté : prochain rendez-vous, ordonnances actives, ambulance en cours (seulement s'il y en a
 * une) et raccourcis vers ses écrans. Données du portail, pour son seul dossier.
 */
@Component({
  selector: 'app-accueil-patient',
  imports: [DatePipe, RouterLink, MatButtonModule, MatIconModule, BadgeNiveau, BlocSection, EnTetePage, EtatVide],
  template: `
    <app-en-tete-page [titre]="'Bonjour, ' + (auth.utilisateur()?.nom ?? '')" sousTitre="Votre espace santé"
                      [protocoles]="['REST']" [appel]="'GET /api/portail/rendez-vous, /patients/' + session.patientId() + '/ordonnances, /urgences/ambulances?enCours=true'" />
    <div class="sc-page" data-testid="accueil-patient">
      @if (ambulance(); as m) {
        <app-bloc-section titre="Ambulance en cours" [accent]="true" data-testid="accueil-ambulance">
          <div class="mise-en-avant">
            <mat-icon aria-hidden="true">ambulance</mat-icon>
            <div class="sc-stack sc-stack--8">
              <p class="fort">Ambulance <app-badge-niveau [valeur]="m.statut" /></p>
              <p class="sc-secondaire">
                @if (m.vehicule) { Véhicule {{ m.vehicule }}. }
                @if (m.delaiEstimeMinutes != null && (m.statut === 'DEMANDEE' || m.statut === 'DEPECHEE')) { Arrivée estimée dans {{ m.delaiEstimeMinutes }} min. }
                @if (m.etablissementDestination) { Destination : {{ m.etablissementDestination }}. }
              </p>
            </div>
            <a mat-flat-button routerLink="/patient/ambulance">Suivre l'ambulance</a>
          </div>
        </app-bloc-section>
      }

      <div class="grille">
        <app-bloc-section titre="Prochain rendez-vous" [accent]="!ambulance()" data-testid="accueil-prochain-rdv">
          @if (prochainRdv(); as r) {
            <div class="sc-stack sc-stack--8">
              <p class="fort grand">{{ r.debut | date: "EEEE d MMMM 'à' HH:mm" }}</p>
              <p>{{ nomMedecin(r.medecinId) }}, {{ typeRdv(r.type) }}</p>
              @if (r.motif) { <p class="sc-secondaire">{{ r.motif }}</p> }
              @if (autresRdv() > 0) {
                <p class="sc-secondaire">Et {{ autresRdv() }} autre{{ autresRdv() > 1 ? 's' : '' }} rendez-vous à venir.</p>
              }
            </div>
          } @else if (rdvCharges()) {
            <app-etat-vide message="Aucun rendez-vous à venir." />
          }
          <div class="sc-actions">
            <a mat-stroked-button routerLink="/patient/rdv">Mes rendez-vous</a>
            <a mat-flat-button routerLink="/patient/prendre-rdv">Prendre rendez-vous</a>
          </div>
        </app-bloc-section>

        <app-bloc-section titre="Ordonnances actives" data-testid="accueil-ordonnances">
          @if (ordonnances().length > 0) {
            <ul class="liste">
              @for (o of ordonnances(); track o.id) {
                <li>
                  <span class="fort">{{ medicaments(o) }}</span>
                  <span class="sc-t-12 sc-secondaire">
                    {{ o.medecinNom ?? 'Médecin non précisé' }}@if (o.dateFinValidite) {, valable jusqu'au {{ o.dateFinValidite | date: 'dd/MM/yyyy' }} }
                  </span>
                </li>
              }
            </ul>
          } @else if (ordonnancesChargees()) {
            <app-etat-vide message="Aucune ordonnance active." />
          }
          <div class="sc-actions">
            <a mat-stroked-button routerLink="/patient/ordonnances">Voir mes ordonnances</a>
          </div>
        </app-bloc-section>
      </div>

      <app-bloc-section titre="Raccourcis">
        <div class="raccourcis">
          <a mat-stroked-button routerLink="/patient/prendre-rdv"><mat-icon aria-hidden="true">event_available</mat-icon> Prendre rendez-vous</a>
          <a mat-stroked-button routerLink="/patient/rdv"><mat-icon aria-hidden="true">calendar_month</mat-icon> Mes rendez-vous</a>
          <a mat-stroked-button routerLink="/patient/ordonnances"><mat-icon aria-hidden="true">medication</mat-icon> Mes ordonnances</a>
          <a mat-stroked-button routerLink="/patient/ambulance"><mat-icon aria-hidden="true">ambulance</mat-icon> Suivi ambulance</a>
          <a mat-stroked-button routerLink="/patient/profil"><mat-icon aria-hidden="true">badge</mat-icon> Mon profil</a>
          <button mat-stroked-button type="button" (click)="assistant.ouvert.set(true)"><mat-icon aria-hidden="true">forum</mat-icon> Poser une question à l'assistant</button>
        </div>
      </app-bloc-section>
    </div>
  `,
  styleUrl: './accueil-roles.scss',
})
export class AccueilPatient {
  private readonly portail = inject(PortailService);
  protected readonly session = inject(SessionService);
  protected readonly auth = inject(Authentification);
  protected readonly assistant = inject(AssistantConversation);

  private readonly rdv = signal<RendezVous[] | null>(null);
  protected readonly ordonnances = signal<Ordonnance[]>([]);
  protected readonly ordonnancesChargees = signal(false);
  protected readonly ambulance = signal<MissionAmbulance | null>(null);
  private readonly medecins = toSignal(this.portail.listerMedecins({}, 'body', false, { context: sansNotification() }).pipe(catchError(() => of([] as Medecin[]))),
    { initialValue: [] as Medecin[] });

  protected readonly rdvCharges = computed(() => this.rdv() !== null);
  private readonly aVenir = computed(() => {
    const maintenant = Date.now();
    return (this.rdv() ?? [])
      .filter((r) => r.statut === 'CONFIRME' && new Date(r.debut).getTime() >= maintenant)
      .sort((a, b) => a.debut.localeCompare(b.debut));
  });
  protected readonly prochainRdv = computed(() => this.aVenir()[0] ?? null);
  protected readonly autresRdv = computed(() => Math.max(0, this.aVenir().length - 1));

  constructor() {
    const patientId = this.session.patientId();
    const contexte = { context: sansNotification() };
    this.portail.listerRendezVous({ patientId }, 'body', false, contexte).pipe(catchError(() => of([] as RendezVous[])))
      .subscribe((r) => this.rdv.set(r));
    this.portail.listerOrdonnancesPatient({ id: patientId, actives: true }, 'body', false, contexte)
      .pipe(catchError(() => of([] as Ordonnance[])))
      .subscribe((o) => { this.ordonnances.set(o); this.ordonnancesChargees.set(true); });
    this.portail.listerMissionsAmbulance({ patientId, enCours: true }, 'body', false, contexte)
      .pipe(catchError(() => of([] as MissionAmbulance[])))
      .subscribe((m) => this.ambulance.set(m[0] ?? null));
  }

  protected nomMedecin(id: string): string {
    const m = this.medecins().find((x) => x.id === id);
    return m ? `Dr ${m.prenom} ${m.nom}` : 'Votre médecin';
  }

  protected typeRdv(type: string): string {
    return TYPES[type] ?? '';
  }

  protected medicaments(o: Ordonnance): string {
    return o.lignes.map((l) => l.medicament).join(', ');
  }
}
