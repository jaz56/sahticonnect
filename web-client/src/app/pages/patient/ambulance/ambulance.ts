import { Component, DestroyRef, computed, effect, inject, input, signal, untracked } from '@angular/core';
import { DatePipe } from '@angular/common';
import { HttpErrorResponse } from '@angular/common/http';
import { FormsModule } from '@angular/forms';
import { takeUntilDestroyed } from '@angular/core/rxjs-interop';
import { MatFormFieldModule } from '@angular/material/form-field';
import { MatInputModule } from '@angular/material/input';
import { MatButtonModule } from '@angular/material/button';
import { Observable, Subscription, catchError, of, switchMap, timer } from 'rxjs';
import { MissionAmbulance, PortailService, StatutMission } from '../../../api/portail';
import { ErreurApi, lireErreur, sansNotification } from '../../../core/erreurs';
import { SessionService } from '../../../core/session.service';
import { ModeTechnique } from '../../../core/mode-technique.service';
import { messageErreurClair } from '../../../core/langage-clair';
import { BlocSection, Champ, ElementFil, EnTetePage, EtatErreur, EtatVide, LangageClairPipe, LibelleCodePipe, ValeurMono } from '../../../shared/ui';

const ETAPES_MISSION: StatutMission[] = [
  StatutMission.DEMANDEE, StatutMission.DEPECHEE, StatutMission.SUR_PLACE, StatutMission.TRANSPORT, StatutMission.TERMINEE,
];

/**
 * Suivi ambulance. Par défaut, la mission EN COURS du patient (GET /urgences/ambulances?patientId=&enCours=true,
 * réinterrogé toutes les 10 s tant qu'il n'y en a pas) ; dès qu'elle est trouvée, elle est suivie par son identifiant
 * (le passage à TERMINEE reste visible). Le champ AMB-… est facultatif : il sert à suivre une autre mission.
 */
@Component({
  selector: 'app-ambulance',
  imports: [
    DatePipe, FormsModule, MatFormFieldModule, MatInputModule, MatButtonModule, BlocSection, Champ, EnTetePage, EtatErreur,
    EtatVide, LangageClairPipe, LibelleCodePipe, ValeurMono,
  ],
  templateUrl: './ambulance.html',
  styleUrl: './ambulance.scss',
})
export default class Ambulance {
  private readonly portail = inject(PortailService);
  private readonly destroyRef = inject(DestroyRef);
  protected readonly session = inject(SessionService);
  protected readonly mode = inject(ModeTechnique);
  protected readonly clair = messageErreurClair;

  /** ?mission=AMB-… (lien depuis une autre page). */
  readonly mission = input<string>();
  protected identifiant = '';
  protected readonly suivie = signal<MissionAmbulance | null>(null);
  protected readonly erreur = signal<ErreurApi | null>(null);
  protected readonly derniereMiseAJour = signal<Date | null>(null);
  /** Recherche de la mission en cours terminée sans résultat. */
  protected readonly aucuneEnCours = signal(false);
  /** Mission choisie à la main (champ AMB-… ou ?mission=) plutôt que la mission en cours du patient. */
  protected readonly choixManuel = signal(false);
  protected readonly etapes = ETAPES_MISSION;
  protected readonly fil = computed<ElementFil[]>(() => [{ libelle: this.session.titreDossier() }, { libelle: 'Suivi ambulance' }]);
  private abonnement?: Subscription;

  constructor() {
    // mission en cours du patient connecté (ou du patient choisi par un médecin / admin), relue s'il change
    effect(() => {
      const patientId = this.session.patientId();
      if (!untracked(this.choixManuel)) {
        untracked(() => this.suivreMissionEnCours(patientId));
      }
    });
  }

  ngOnInit(): void {
    const demandee = this.mission();
    if (demandee) {
      this.identifiant = demandee;
      this.suivre();
    }
  }

  /** Bouton « Suivre la mission » : la mission saisie ; champ vide → retour à la mission en cours. */
  protected suivre(): void {
    const id = this.identifiant.trim().toUpperCase();
    if (!id) {
      this.choixManuel.set(false);
      this.suivreMissionEnCours(this.session.patientId());
      return;
    }
    this.choixManuel.set(true);
    this.suivreParIdentifiant(id);
  }

  private suivreMissionEnCours(patientId: string): void {
    this.demarrer(
      () => this.portail.listerMissionsAmbulance({ patientId, enCours: true }, 'body', false, { context: sansNotification() }),
      (missions) => {
        const enCours = missions[0];
        this.aucuneEnCours.set(!enCours);
        if (enCours) {
          this.suivreParIdentifiant(enCours.id, enCours);
        }
      },
    );
  }

  private suivreParIdentifiant(id: string, dejaLue?: MissionAmbulance): void {
    this.aucuneEnCours.set(false);
    this.demarrer(
      () => this.portail.consulterMissionAmbulance({ id }, 'body', false, { context: sansNotification() }),
      (m) => this.afficher(m),
      dejaLue,
    );
    if (dejaLue) {
      this.afficher(dejaLue);
    }
  }

  /** Interroge le portail tout de suite (ou dans 10 s si la réponse est déjà connue), puis toutes les 10 s. */
  private demarrer<T>(appel: () => Observable<T>, recu: (r: T) => void, dejaLue?: unknown): void {
    this.abonnement?.unsubscribe();
    this.erreur.set(null);
    if (!dejaLue) {
      this.suivie.set(null);
    }
    this.abonnement = timer(dejaLue ? 10000 : 0, 10000)
      .pipe(
        switchMap(() =>
          appel().pipe(catchError((e: HttpErrorResponse) => {
            this.erreur.set(lireErreur(e));
            return of(null);
          })),
        ),
        takeUntilDestroyed(this.destroyRef),
      )
      .subscribe((r) => {
        if (r !== null) {
          this.erreur.set(null);
          recu(r);
        }
      });
  }

  private afficher(m: MissionAmbulance): void {
    this.suivie.set(m);
    this.derniereMiseAJour.set(new Date());
  }

  protected atteinte(statut: StatutMission, courant: StatutMission): boolean {
    return ETAPES_MISSION.indexOf(statut) <= ETAPES_MISSION.indexOf(courant);
  }
}

