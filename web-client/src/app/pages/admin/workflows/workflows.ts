import { Component, DestroyRef, computed, effect, inject, input, signal, untracked } from '@angular/core';
import { DatePipe } from '@angular/common';
import { takeUntilDestroyed } from '@angular/core/rxjs-interop';
import { Subscription } from 'rxjs';
import { MatFormFieldModule } from '@angular/material/form-field';
import { MatSelectModule } from '@angular/material/select';
import { MatButtonModule } from '@angular/material/button';
import { MatProgressBarModule } from '@angular/material/progress-bar';
import { EtatWorkflow, OrchestrateurService, Workflow } from '../../../api/orchestrateur';
import { FluxWorkflowsService } from '../../../core/flux-workflows.service';
import { NotificationService } from '../../../core/notification.service';
import { PATIENTS } from '../../../core/session.service';
import { DtPipe } from '../../../core/dt.pipe';
import { FriseWorkflow } from '../../../shared/frise-workflow';
import { fusionnerWorkflows, plusRecent } from './fusion-workflows';
import { BadgeNiveau, BlocSection, Champ, ElementFil, EnTetePage, EtatVide, ValeurMono, libelleNiveau } from '../../../shared/ui';
import { ModeTechnique } from '../../../core/mode-technique.service';
import { LIBELLES_ETAPES, LIBELLES_INTERVENTIONS, libelle } from '../../../shared/libelles';

/**
 * Workflows de l'orchestrateur : tableau (REST, filtres patient et état), détail en frise verticale des étapes,
 * mise à jour en direct par le flux SSE ; « Relancer » pour un workflow en ECHEC.
 */
@Component({
  selector: 'app-workflows',
  imports: [
    DatePipe, DtPipe, MatFormFieldModule, MatSelectModule, MatButtonModule, MatProgressBarModule, FriseWorkflow,
    BadgeNiveau, BlocSection, Champ, EnTetePage, EtatVide, ValeurMono,
  ],
  templateUrl: './workflows.html',
  styleUrl: './workflows.scss',
})
export default class Workflows {
  private readonly orchestrateur = inject(OrchestrateurService);
  private readonly notifications = inject(NotificationService);
  protected readonly flux = inject(FluxWorkflowsService);
  private readonly destroyRef = inject(DestroyRef);
  private chargementEnCours?: Subscription;

  /** ?id=WF-… : workflow à ouvrir (lien « Suivre le workflow » de l'accueil). */
  readonly id = input<string>();
  /** Filtre d'état initial (?etat=ECHEC, lien de l'accueil administrateur). */
  readonly etat = input<EtatWorkflow>();
  protected readonly mode = inject(ModeTechnique);

  protected readonly patients = PATIENTS;
  protected readonly etats = Object.values(EtatWorkflow);
  protected readonly filtrePatient = signal<string | null>(null);
  protected readonly filtreEtat = signal<EtatWorkflow | null>(null);

  protected readonly workflows = signal<Workflow[]>([]);
  protected readonly selectionId = signal<string | null>(null);
  protected readonly selection = computed(() => this.workflows().find((w) => w.id === this.selectionId()) ?? null);

  /** 25 lignes, puis « Voir tout » ; le workflow sélectionné reste toujours visible, même plus ancien. */
  protected readonly LIGNES = 25;
  protected readonly tousLesWorkflows = signal(false);
  protected readonly workflowsVisibles = computed(() => {
    const liste = this.workflows();
    if (this.tousLesWorkflows() || liste.length <= this.LIGNES) {
      return liste;
    }
    const debut = liste.slice(0, this.LIGNES);
    const choisi = this.selection();
    return choisi && !debut.includes(choisi) ? [...debut, choisi] : debut;
  });
  protected readonly chargement = signal(false);
  protected readonly dernierEvenement = signal<Date | null>(null);
  protected readonly libelleEtape = (c?: string) => libelle(LIBELLES_ETAPES, c);
  protected readonly libelleIntervention = (c?: string) => libelle(LIBELLES_INTERVENTIONS, c);
  protected readonly libelleEtat = libelleNiveau;
  protected readonly fil: ElementFil[] = [{ libelle: 'Administration' }, { libelle: 'Prises en charge' }];

  constructor() {
    effect(() => {
      const patientId = this.filtrePatient() ?? undefined;
      const etat = this.filtreEtat() ?? undefined;
      untracked(() => this.charger(patientId, etat));
    });
    effect(() => {
      const etat = this.etat();
      if (etat) {
        untracked(() => this.filtreEtat.set(etat));
      }
    });
    effect(() => {
      const id = this.id();
      if (id) {
        untracked(() => this.selectionId.set(id));
      }
    });
    // resynchronisation à chaque (re)connexion du flux SSE : les événements émis avant l'ouverture du flux (ou pendant
    // une coupure) ne sont pas rejoués par le serveur ; sans cela, un workflow terminé entre le chargement de la liste
    // et la connexion resterait affiché à une étape intermédiaire
    effect(() => {
      if (this.flux.connecte()) {
        untracked(() => this.charger(this.filtrePatient() ?? undefined, this.filtreEtat() ?? undefined));
      }
    });

    // flux SSE : chaque changement d'état d'un workflow remplace (ou ajoute) sa ligne
    this.flux.workflows$.pipe(takeUntilDestroyed(this.destroyRef)).subscribe((wf) => {
      this.dernierEvenement.set(new Date());
      if (!this.correspondAuxFiltres(wf)) {
        return;
      }
      this.workflows.update((liste) => {
        const affiche = liste.find((w) => w.id === wf.id);
        const sans = liste.filter((w) => w.id !== wf.id);
        return [affiche ? plusRecent(affiche, wf) : wf, ...sans].sort((a, b) => b.dateCreation.localeCompare(a.dateCreation));
      });
    });
    this.destroyRef.onDestroy(() => this.chargementEnCours?.unsubscribe());
  }

  private charger(patientId?: string, etat?: EtatWorkflow): void {
    // une seule liste attendue à la fois (chargement initial, filtres, resynchronisation SSE) : la requête précédente
    // est annulée, sinon sa réponse, plus ancienne, pourrait arriver après la nouvelle
    this.chargementEnCours?.unsubscribe();
    this.chargement.set(true);
    this.chargementEnCours = this.orchestrateur.listerWorkflows({ patientId, etat }).subscribe({
      next: (liste) => {
        // fusion et non remplacement : un événement SSE plus récent que l'instantané REST est conservé
        this.workflows.update((affiches) => fusionnerWorkflows(liste, affiches, (wf) => this.correspondAuxFiltres(wf)));
        this.chargement.set(false);
        if (!this.selectionId() && liste.length > 0) {
          this.selectionId.set(liste[0].id);
        }
      },
      error: () => this.chargement.set(false),
    });
  }

  private correspondAuxFiltres(wf: Workflow): boolean {
    return (!this.filtrePatient() || wf.patientId === this.filtrePatient())
      && (!this.filtreEtat() || wf.etat === this.filtreEtat());
  }

  protected relancer(wf: Workflow): void {
    this.orchestrateur.relancerWorkflow({ id: wf.id }).subscribe((relance) => {
      this.notifications.succes(`Workflow ${wf.id} relancé : seules les étapes manquantes sont rejouées`);
      this.workflows.update((liste) => liste.map((w) => (w.id === relance.id ? relance : w)));
    });
  }
}
