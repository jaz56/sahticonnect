import { Component, computed, effect, inject, signal } from '@angular/core';
import { DatePipe } from '@angular/common';
import { RouterLink } from '@angular/router';
import { toSignal } from '@angular/core/rxjs-interop';
import { MatButtonModule } from '@angular/material/button';
import { MatFormFieldModule } from '@angular/material/form-field';
import { MatInputModule } from '@angular/material/input';
import { MatDatepickerModule } from '@angular/material/datepicker';
import { MatProgressBarModule } from '@angular/material/progress-bar';
import { Creneau, Medecin, PortailService, RendezVous, StatutRendezVous } from '../../../api/portail';
import { SessionService } from '../../../core/session.service';
import { NotificationService } from '../../../core/notification.service';
import { dateIso } from '../../../core/dates';
import { BadgeNiveau, BlocSection, Champ, ElementFil, EnTetePage, EtatVide, ValeurMono } from '../../../shared/ui';

/** Mes RDV : liste, déplacement (créneaux libres du même médecin), annulation. */
@Component({
  selector: 'app-mes-rdv',
  imports: [
    DatePipe, RouterLink, MatButtonModule, MatFormFieldModule, MatInputModule, MatDatepickerModule, MatProgressBarModule,
    BadgeNiveau, BlocSection, Champ, EnTetePage, EtatVide, ValeurMono,
  ],
  templateUrl: './mes-rdv.html',
  styles: `
    .actions-ligne { display: inline-flex; gap: var(--sc-e-12); }
    .sc-tableau td.detail { max-width: 240px; }
    .creneaux { margin-top: var(--sc-e-24); }
  `,
})
export default class MesRdv {
  private readonly portail = inject(PortailService);
  private readonly notifications = inject(NotificationService);
  protected readonly session = inject(SessionService);

  protected readonly fil = computed<ElementFil[]>(() => [{ libelle: this.session.titreDossier() }, { libelle: 'Rendez-vous' }]);
  protected readonly rendezVous = signal<RendezVous[]>([]);
  /** 10 lignes, puis « Voir tout ». */
  protected readonly LIGNES = 10;
  protected readonly tousLesRdv = signal(false);
  protected readonly rendezVousVisibles = computed(() => (this.tousLesRdv() ? this.rendezVous() : this.rendezVous().slice(0, this.LIGNES)));
  protected readonly chargement = signal(false);
  private readonly medecins = toSignal(this.portail.listerMedecins({}), { initialValue: [] as Medecin[] });
  protected readonly nomsMedecins = computed(
    () => new Map(this.medecins().map((m) => [m.id, `Dr ${m.prenom} ${m.nom}`])),
  );

  /** RDV en cours de déplacement, et créneaux libres proposés. */
  protected readonly aDeplacer = signal<RendezVous | null>(null);
  protected readonly dateDeplacement = signal<Date | null>(null);
  protected readonly creneaux = signal<Creneau[] | null>(null);
  protected readonly aujourdhui = new Date();

  constructor() {
    effect(() => this.charger(this.session.patientId()));
  }

  protected charger(patientId = this.session.patientId()): void {
    this.chargement.set(true);
    this.portail.listerRendezVous({ patientId }).subscribe({
      next: (liste) => {
        this.rendezVous.set([...liste].sort((a, b) => b.debut.localeCompare(a.debut)));
        this.chargement.set(false);
      },
      error: () => this.chargement.set(false),
    });
  }

  protected modifiable(rdv: RendezVous): boolean {
    return rdv.statut === StatutRendezVous.CONFIRME && new Date(rdv.debut) > new Date();
  }

  protected commencerDeplacement(rdv: RendezVous): void {
    this.aDeplacer.set(rdv);
    this.dateDeplacement.set(null);
    this.creneaux.set(null);
  }

  protected chercherCreneaux(date: Date | null): void {
    const rdv = this.aDeplacer();
    this.dateDeplacement.set(date);
    if (!rdv || !date) {
      return;
    }
    // même médecin, même type de consultation
    this.portail.rechercherCreneaux({ medecinId: rdv.medecinId, date: dateIso(date), type: rdv.type, disponibles: true })
      .subscribe((c) => this.creneaux.set(c));
  }

  protected deplacer(creneau: Creneau): void {
    const rdv = this.aDeplacer();
    if (!rdv) {
      return;
    }
    this.portail.modifierRendezVous({ id: rdv.id, rendezVousMiseAJour: { creneauId: creneau.id } }).subscribe(() => {
      this.notifications.succes(`RDV ${rdv.id} déplacé`);
      this.aDeplacer.set(null);
      this.charger();
    });
  }

  protected annuler(rdv: RendezVous): void {
    if (!confirm(`Annuler le RDV ${rdv.id} ?`)) {
      return;
    }
    this.portail.annulerRendezVous({ id: rdv.id }).subscribe(() => {
      this.notifications.succes(`RDV ${rdv.id} annulé`);
      this.charger();
    });
  }
}
