import { Component, DestroyRef, computed, inject, signal } from '@angular/core';
import { HttpClient, HttpContext } from '@angular/common/http';
import { FormsModule } from '@angular/forms';
import { RouterLink } from '@angular/router';
import { takeUntilDestroyed } from '@angular/core/rxjs-interop';
import { MatButtonModule } from '@angular/material/button';
import { MatSelectModule } from '@angular/material/select';
import { MatFormFieldModule } from '@angular/material/form-field';
import { MatButtonToggleModule } from '@angular/material/button-toggle';
import { Observable, catchError, forkJoin, map, of, switchMap, timer } from 'rxjs';
import { environment } from '../../../environments/environment';
import { PATIENTS, SessionService } from '../../core/session.service';
import { NiveauAlerte, OrchestrateurService, Workflow } from '../../api/orchestrateur';
import { alerteSimulee } from '../../core/alertes-simulees';
import { SANS_NOTIFICATION } from '../../core/erreurs';
import { Authentification } from '../../core/auth/authentification.service';
import { BlocSection, Champ, ValeurMono } from '../../shared/ui';
import { SchemaArchitecture } from './schema-architecture';

/** État d'un service vu du navigateur (toujours à travers la gateway, sauf Keycloak). */
type Etat = 'VERIFICATION' | 'DISPONIBLE' | 'INDISPONIBLE' | 'CONNEXION_REQUISE' | 'INTERNE';

interface Service {
  id: string;
  nom: string;
  protocoles: string[];
  /** Sonde : requête sans effet, sans notification d'erreur ; absente pour un service non exposé. */
  sonde?: () => Observable<Etat>;
}

const LIBELLES_ETATS: Record<Etat, string> = {
  VERIFICATION: 'Vérification…',
  DISPONIBLE: 'Disponible',
  INDISPONIBLE: 'Indisponible',
  CONNEXION_REQUISE: 'Connexion médecin requise',
  INTERNE: 'Interne, non exposé',
};

/**
 * Accueil : présentation (titre, accroche), schéma d'architecture, état des services (sondés toutes les 15 s à travers
 * la gateway), simulation d'une alerte (médecin, admin) ou invitation à se connecter.
 */
@Component({
  selector: 'app-accueil',
  imports: [
    FormsModule, RouterLink, MatButtonModule, MatSelectModule, MatFormFieldModule, MatButtonToggleModule, BlocSection,
    Champ, ValeurMono, SchemaArchitecture,
  ],
  templateUrl: './accueil.html',
  styleUrl: './accueil.scss',
})
export default class Accueil {
  private readonly http = inject(HttpClient);
  private readonly orchestrateur = inject(OrchestrateurService);
  protected readonly session = inject(SessionService);
  protected readonly auth = inject(Authentification);

  protected readonly patients = PATIENTS;
  protected readonly urlSante = environment.santeGatewayUrl;
  protected readonly libellesEtats = LIBELLES_ETATS;
  /** Statut brut de la gateway (UP, DOWN), affiché tel quel. */
  protected readonly statutGateway = signal<string>('…');
  protected readonly etats = signal<Record<string, Etat>>({});

  protected readonly services: Service[] = [
    { id: 'gateway', nom: 'api-gateway', protocoles: ['HTTP'], sonde: () => this.sondeGateway() },
    { id: 'portail', nom: 'portail-patient', protocoles: ['REST'], sonde: () => this.sondeTexte(`${environment.gatewayUrl}/api/portail/openapi/portail-patient.yaml`) },
    { id: 'dashboard', nom: 'dashboard-medical', protocoles: ['GraphQL'], sonde: () => this.sondeGraphql() },
    { id: 'orchestrateur', nom: 'orchestrateur', protocoles: ['REST', 'SSE'], sonde: () => this.sondeTexte(`${environment.gatewayUrl}/api/orchestrateur/openapi/orchestrateur.yaml`) },
    { id: 'cnam', nom: 'dossier-cnam', protocoles: ['SOAP'], sonde: () => this.sondeTexte(`${environment.cnamUrl}/dossier-cnam.wsdl`) },
    { id: 'telemetrie', nom: 'telemetrie', protocoles: ['gRPC'] },
    { id: 'keycloak', nom: 'keycloak', protocoles: ['OIDC'], sonde: () => this.sondeTexte(`${environment.keycloak.authority}/.well-known/openid-configuration`) },
  ];

  protected patientAlerte = this.session.patientId();
  protected niveauAlerte: NiveauAlerte = NiveauAlerte.CRITIQUE;
  protected readonly envoi = signal(false);
  protected readonly workflowCree = signal<Workflow | null>(null);
  protected readonly estMedecinOuAdmin = computed(() => this.auth.aUnRole('MEDECIN', 'ADMIN'));

  constructor() {
    timer(0, 15000)
      .pipe(
        switchMap(() =>
          forkJoin(Object.fromEntries(this.services.map((s) => [s.id, s.sonde ? s.sonde() : of<Etat>('INTERNE')]))),
        ),
        takeUntilDestroyed(inject(DestroyRef)),
      )
      .subscribe((etats) => this.etats.set(etats));
  }

  protected etat(id: string): Etat {
    return this.etats()[id] ?? 'VERIFICATION';
  }

  /** Requêtes de santé : un échec est attendu et affiché ici, jamais en snackbar. */
  private readonly contexte = () => new HttpContext().set(SANS_NOTIFICATION, true);

  private sondeGateway(): Observable<Etat> {
    return this.http.get<{ status: string }>(environment.santeGatewayUrl, { context: this.contexte() }).pipe(
      map((s) => {
        this.statutGateway.set(s.status);
        return s.status === 'UP' ? ('DISPONIBLE' as const) : ('INDISPONIBLE' as const);
      }),
      catchError((e) => {
        this.statutGateway.set(e.status === 503 ? 'DOWN' : 'injoignable');
        return of<Etat>('INDISPONIBLE');
      }),
    );
  }

  private sondeTexte(url: string): Observable<Etat> {
    return this.http.get(url, { responseType: 'text', context: this.contexte() }).pipe(
      map(() => 'DISPONIBLE' as const),
      catchError(() => of<Etat>('INDISPONIBLE')),
    );
  }

  /** GraphQL n'est ouvert qu'aux médecins et administrateurs : sinon, l'état reste inconnu (connexion requise). */
  private sondeGraphql(): Observable<Etat> {
    if (!this.estMedecinOuAdmin()) {
      return of<Etat>('CONNEXION_REQUISE');
    }
    return this.http.post(environment.graphqlUrl, { query: '{ __typename }' }, { context: this.contexte() }).pipe(
      map(() => 'DISPONIBLE' as const),
      catchError(() => of<Etat>('INDISPONIBLE')),
    );
  }

  protected simulerAlerte(): void {
    this.envoi.set(true);
    this.workflowCree.set(null);
    this.orchestrateur
      .declencherWorkflow({ declenchementAlerte: alerteSimulee(this.patientAlerte, this.niveauAlerte) })
      .subscribe({
        next: (wf) => {
          this.workflowCree.set(wf);
          this.envoi.set(false);
        },
        error: () => this.envoi.set(false),
      });
  }
}
