import { Component, DestroyRef, computed, inject, signal } from '@angular/core';
import { FormsModule } from '@angular/forms';
import { RouterLink } from '@angular/router';
import { takeUntilDestroyed } from '@angular/core/rxjs-interop';
import { MatButtonModule } from '@angular/material/button';
import { MatIconModule } from '@angular/material/icon';
import { MatSelectModule } from '@angular/material/select';
import { MatFormFieldModule } from '@angular/material/form-field';
import { MatButtonToggleModule } from '@angular/material/button-toggle';
import { catchError, of, switchMap, timer } from 'rxjs';
import { NiveauAlerte, OrchestrateurService, Workflow } from '../../api/orchestrateur';
import { alerteSimulee } from '../../core/alertes-simulees';
import { sansNotification } from '../../core/erreurs';
import { Authentification } from '../../core/auth/authentification.service';
import { ModeTechnique } from '../../core/mode-technique.service';
import { PATIENTS } from '../../core/session.service';
import { SanteServices } from '../../core/sante-services';
import { DtPipe } from '../../core/dt.pipe';
import { BlocSection, Champ, EnTetePage, ValeurMono } from '../../shared/ui';

/** Prises en charge terminées (plus rien ne bouge) ; toutes les autres sont « en cours ». */
const TERMINEES = new Set(['FACTUREE', 'ECHEC', 'COMPENSE']);

/**
 * Accueil de l'administrateur : vue d'ensemble du jour (alertes reçues, prises en charge en cours, facturées, en
 * échec, montants part CNAM et part patient), état des services en langage clair, simulation d'une alerte.
 * Rafraîchi toutes les 15 s.
 */
@Component({
  selector: 'app-accueil-admin',
  imports: [FormsModule, RouterLink, MatButtonModule, MatIconModule, MatSelectModule, MatFormFieldModule, MatButtonToggleModule,
    BlocSection, Champ, EnTetePage, ValeurMono, DtPipe],
  providers: [SanteServices],
  templateUrl: './accueil-admin.html',
  styleUrl: './accueil-roles.scss',
})
export class AccueilAdmin {
  private readonly orchestrateur = inject(OrchestrateurService);
  protected readonly auth = inject(Authentification);
  protected readonly mode = inject(ModeTechnique);
  protected readonly sante = inject(SanteServices);

  protected readonly patients = PATIENTS;
  private readonly workflows = signal<Workflow[] | null>(null);

  /** Prises en charge créées aujourd'hui (une par alerte reçue). */
  private readonly duJour = computed(() => {
    const jour = new Date().toDateString();
    return (this.workflows() ?? []).filter((w) => new Date(w.dateCreation).toDateString() === jour);
  });
  protected readonly indicateurs = computed(() => {
    const wf = this.duJour();
    const facturees = wf.filter((w) => w.etat === 'FACTUREE' && !w.enCours);
    const somme = (cle: 'partCNAM' | 'partPatient') => facturees.reduce((t, w) => t + (w[cle] ?? 0), 0);
    return {
      alertes: wf.length,
      enCours: wf.filter((w) => w.enCours || !TERMINEES.has(w.etat)).length,
      facturees: facturees.length,
      echecs: wf.filter((w) => w.etat === 'ECHEC' && !w.enCours).length,
      partCNAM: somme('partCNAM'),
      partPatient: somme('partPatient'),
    };
  });
  protected readonly chargees = computed(() => this.workflows() !== null);

  /** Services sondés (les services internes, sans sonde, ne sont pas listés). */
  protected readonly enPanne = computed(() =>
    this.sante.services.filter((s) => s.sonde && s.id !== 'keycloak' && this.sante.etat(s.id) === 'INDISPONIBLE'),
  );
  protected readonly verification = computed(() =>
    this.sante.services.some((s) => s.sonde && this.sante.etat(s.id) === 'VERIFICATION'),
  );

  protected patientAlerte = PATIENTS[0].id;
  protected niveauAlerte: NiveauAlerte = NiveauAlerte.CRITIQUE;
  protected readonly envoi = signal(false);
  protected readonly workflowCree = signal<Workflow | null>(null);

  constructor() {
    timer(0, 15000)
      .pipe(
        switchMap(() => this.orchestrateur.listerWorkflows({}, 'body', false, { context: sansNotification() }).pipe(catchError(() => of(null)))),
        takeUntilDestroyed(inject(DestroyRef)),
      )
      .subscribe((w) => {
        if (w) {
          this.workflows.set(w);
        } else if (this.workflows() === null) {
          this.workflows.set([]);
        }
      });
  }

  protected simulerAlerte(): void {
    this.envoi.set(true);
    this.workflowCree.set(null);
    this.orchestrateur
      .declencherWorkflow({ declenchementAlerte: alerteSimulee(this.patientAlerte, this.niveauAlerte) })
      .subscribe({
        next: (wf) => {
          this.workflowCree.set(wf);
          this.workflows.update((l) => [wf, ...(l ?? [])]);
          this.envoi.set(false);
        },
        error: () => this.envoi.set(false),
      });
  }
}
