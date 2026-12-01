import { Component, computed, effect, inject, signal } from '@angular/core';
import { FormsModule } from '@angular/forms';
import { Router } from '@angular/router';
import { MatFormFieldModule } from '@angular/material/form-field';
import { MatSelectModule } from '@angular/material/select';
import { MatInputModule } from '@angular/material/input';
import { MatIconModule } from '@angular/material/icon';
import { MatProgressBarModule } from '@angular/material/progress-bar';
import { FiltrePatients, NiveauRisque, PatientsGQL, PatientsQuery } from '../../../graphql/generated';
import { SessionService } from '../../../core/session.service';
import { libelleCode } from '../../../shared/libelles-codes';
import {
  BadgeNiveau, BlocSection, Champ, ElementFil, EnTetePage, EtatVide, LibelleCodePipe, ValeurMono,
} from '../../../shared/ui';

/**
 * Tableau de bord du médecin : query GraphQL patients(filtre), répartition par niveau de risque, une ligne par patient
 * (cliquable, ou Entrée au clavier) qui ouvre sa fiche.
 */
@Component({
  selector: 'app-tableau-de-bord',
  imports: [
    FormsModule, MatFormFieldModule, MatSelectModule, MatInputModule, MatIconModule, MatProgressBarModule, BadgeNiveau,
    BlocSection, Champ, EnTetePage, EtatVide, LibelleCodePipe, ValeurMono,
  ],
  templateUrl: './tableau-de-bord.html',
  styleUrl: './tableau-de-bord.scss',
})
export default class TableauDeBord {
  private readonly patientsGql = inject(PatientsGQL);
  private readonly router = inject(Router);
  private readonly session = inject(SessionService);

  protected readonly fil: ElementFil[] = [{ libelle: 'Espace médecin' }, { libelle: 'Tableau de bord' }];
  protected readonly services = ['Cardiologie', 'Pneumologie', 'Médecine interne'];
  protected readonly niveaux: NiveauRisque[] = ['CRITIQUE', 'ELEVE', 'MODERE', 'FAIBLE'];

  protected readonly service = signal<string | null>(null);
  protected readonly niveau = signal<NiveauRisque | null>(null);
  protected readonly pathologie = signal('');
  protected pathologieSaisie = '';

  protected readonly patients = signal<PatientsQuery['patients']>([]);
  protected readonly chargement = signal(false);

  /** Effectif par niveau de risque, du plus grave au plus faible (ordre fixe : la couleur suit le niveau). */
  protected readonly repartition = computed(() =>
    this.niveaux.map((niveau) => ({ niveau, nombre: this.patients().filter((p) => p.niveauRisque === niveau).length })),
  );
  protected readonly resumeRepartition = computed(() =>
    'Répartition par niveau de risque : ' + this.repartition().map((r) => `${libelleCode(r.niveau)} ${r.nombre}`).join(', '),
  );

  constructor() {
    effect(() => {
      const filtre: FiltrePatients = {
        service: this.service() ?? undefined,
        niveauRisque: this.niveau() ?? undefined,
        pathologie: this.pathologie() || undefined,
      };
      this.chargement.set(true);
      this.patientsGql.fetch({ variables: { filtre } }).subscribe({
        next: (r) => {
          this.patients.set(r.data?.patients ?? []);
          this.chargement.set(false);
        },
        error: () => this.chargement.set(false),
      });
    });
  }

  protected ouvrir(id: string): void {
    this.session.choisirPatient(id);
    this.router.navigate(['/medecin/patients', id]);
  }
}
