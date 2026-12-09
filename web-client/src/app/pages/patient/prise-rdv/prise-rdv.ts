import { Component, computed, inject, signal } from '@angular/core';
import { DatePipe } from '@angular/common';
import { FormsModule } from '@angular/forms';
import { RouterLink } from '@angular/router';
import { toSignal } from '@angular/core/rxjs-interop';
import { MatFormFieldModule } from '@angular/material/form-field';
import { MatSelectModule } from '@angular/material/select';
import { MatInputModule } from '@angular/material/input';
import { MatDatepickerModule } from '@angular/material/datepicker';
import { MatButtonModule } from '@angular/material/button';
import { MatButtonToggleModule } from '@angular/material/button-toggle';
import { MatProgressBarModule } from '@angular/material/progress-bar';
import { Creneau, Medecin, PortailService, RendezVous, TypeConsultation } from '../../../api/portail';
import { SessionService } from '../../../core/session.service';
import { NotificationService } from '../../../core/notification.service';
import { dateIso } from '../../../core/dates';
import { DtPipe } from '../../../core/dt.pipe';
import { BlocSection, Champ, ElementFil, EnTetePage, EtatVide, ValeurMono } from '../../../shared/ui';

/** Prise de RDV en 4 étapes : 1 médecin et type → 2 date → 3 créneau (matin / après-midi) → 4 confirmer. */
@Component({
  selector: 'app-prise-rdv',
  imports: [
    FormsModule, DatePipe, RouterLink, DtPipe, MatFormFieldModule, MatSelectModule, MatInputModule, MatDatepickerModule,
    MatButtonModule, MatButtonToggleModule, MatProgressBarModule, BlocSection, Champ, EnTetePage, EtatVide, ValeurMono,
  ],
  templateUrl: './prise-rdv.html',
  styleUrl: './prise-rdv.scss',
})
export default class PriseRdv {
  private readonly portail = inject(PortailService);
  private readonly notifications = inject(NotificationService);
  protected readonly session = inject(SessionService);

  protected readonly medecins = toSignal(this.portail.listerMedecins({}), { initialValue: [] as Medecin[] });
  protected readonly medecinId = signal<string | null>(null);
  protected readonly medecin = computed(() => this.medecins().find((m) => m.id === this.medecinId()) ?? null);
  protected readonly date = signal<Date | null>(null);
  protected readonly type = signal<TypeConsultation>(TypeConsultation.PRESENTIEL);
  protected readonly creneaux = signal<Creneau[] | null>(null);
  protected readonly creneauId = signal<string | null>(null);
  protected readonly recherche = signal(false);
  protected readonly reservation = signal(false);
  protected readonly confirme = signal<RendezVous | null>(null);
  protected motif = '';

  protected readonly aujourdhui = new Date();
  protected readonly types = [TypeConsultation.PRESENTIEL, TypeConsultation.TELECONSULTATION];
  protected readonly fil = computed<ElementFil[]>(() => [{ libelle: this.session.titreDossier() }, { libelle: 'Prendre RDV' }]);

  protected readonly etapes = [
    { numero: 1, libelle: 'Médecin et type' },
    { numero: 2, libelle: 'Date' },
    { numero: 3, libelle: 'Créneau' },
    { numero: 4, libelle: 'Confirmer' },
  ];
  /** Première étape encore à faire. */
  protected readonly etapeCourante = computed(() => (!this.medecinId() ? 1 : !this.date() ? 2 : !this.creneauId() ? 3 : 4));

  /** Créneaux libres groupés : matin (avant 12 h) et après-midi (heure de Tunis, telle que renvoyée par le portail). */
  protected readonly groupes = computed(() => {
    const liste = this.creneaux() ?? [];
    const heure = (c: Creneau) => Number(c.debut.substring(11, 13));
    return [
      { libelle: 'Matin', creneaux: liste.filter((c) => heure(c) < 12) },
      { libelle: 'Après-midi', creneaux: liste.filter((c) => heure(c) >= 12) },
    ];
  });
  protected readonly creneauChoisi = computed(() => (this.creneaux() ?? []).find((c) => c.id === this.creneauId()) ?? null);

  protected choisirMedecin(id: string): void {
    this.medecinId.set(id);
    if (!this.medecin()?.teleconsultation) {
      this.type.set(TypeConsultation.PRESENTIEL);
    }
    this.rechercher();
  }

  protected rechercher(): void {
    const medecinId = this.medecinId();
    const date = this.date();
    this.creneauId.set(null);
    this.confirme.set(null);
    if (!medecinId || !date) {
      this.creneaux.set(null);
      return;
    }
    this.recherche.set(true);
    this.portail.rechercherCreneaux({ medecinId, date: dateIso(date), type: this.type(), disponibles: true }).subscribe({
      next: (c) => {
        this.creneaux.set(c);
        this.recherche.set(false);
      },
      error: () => this.recherche.set(false),
    });
  }

  protected reserver(): void {
    const creneauId = this.creneauId();
    if (!creneauId) {
      return;
    }
    this.reservation.set(true);
    this.portail
      .creerRendezVous({
        rendezVousCreation: {
          identifiantPatient: this.session.patientId(),
          medecinId: this.medecinId() ?? undefined,
          creneauId,
          type: this.type(),
          motif: this.motif || undefined,
        },
      })
      .subscribe({
        next: (rdv) => {
          this.confirme.set(rdv);
          this.reservation.set(false);
          this.notifications.succes(`RDV ${rdv.id} confirmé`);
          this.rechercher();
          this.confirme.set(rdv);
        },
        // 409 CRENEAU_DEJA_RESERVE (pris entre-temps) : snackbar de l'intercepteur, puis créneaux rafraîchis
        error: () => {
          this.reservation.set(false);
          this.rechercher();
        },
      });
  }
}
