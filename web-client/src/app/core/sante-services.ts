import { DestroyRef, Injectable, inject, signal } from '@angular/core';
import { HttpClient, HttpContext } from '@angular/common/http';
import { takeUntilDestroyed } from '@angular/core/rxjs-interop';
import { Observable, catchError, forkJoin, map, of, switchMap, timer } from 'rxjs';
import { environment } from '../../environments/environment';
import { SANS_NOTIFICATION } from './erreurs';
import { Authentification } from './auth/authentification.service';

/** État d'un service vu du navigateur (toujours à travers la gateway, sauf Keycloak). */
export type EtatService = 'VERIFICATION' | 'DISPONIBLE' | 'INDISPONIBLE' | 'CONNEXION_REQUISE' | 'INTERNE';

export interface ServiceSonde {
  id: string;
  /** Nom technique (page Architecture, mode technique). */
  nom: string;
  /** Ce que le service représente pour l'utilisateur (accueil administrateur). */
  nomClair: string;
  protocoles: string[];
  /** Sonde : requête sans effet, sans notification d'erreur ; absente pour un service non exposé. */
  sonde?: () => Observable<EtatService>;
}

/**
 * Santé des services, sondée toutes les 15 s à travers la gateway (requêtes sans effet : contrats, WSDL, __typename).
 * Une instance par écran (fournie par le composant) : la sonde s'arrête quand l'écran est fermé.
 */
@Injectable()
export class SanteServices {
  private readonly http = inject(HttpClient);
  private readonly auth = inject(Authentification);

  /** Statut brut de la gateway (UP, DOWN, injoignable), affiché tel quel en mode technique. */
  readonly statutGateway = signal<string>('…');
  readonly etats = signal<Record<string, EtatService>>({});

  readonly services: ServiceSonde[] = [
    { id: 'gateway', nom: 'api-gateway', nomClair: "Le point d'accès de la plateforme", protocoles: ['HTTP'], sonde: () => this.sondeGateway() },
    { id: 'portail', nom: 'portail-patient', nomClair: 'Le service des rendez-vous', protocoles: ['REST'],
      sonde: () => this.sondeTexte(`${environment.gatewayUrl}/api/portail/openapi/portail-patient.yaml`) },
    { id: 'dashboard', nom: 'dashboard-medical', nomClair: 'Le dossier médical', protocoles: ['GraphQL'], sonde: () => this.sondeGraphql() },
    { id: 'orchestrateur', nom: 'orchestrateur', nomClair: 'Le service des prises en charge', protocoles: ['REST', 'SSE'],
      sonde: () => this.sondeTexte(`${environment.gatewayUrl}/api/orchestrateur/openapi/orchestrateur.yaml`) },
    { id: 'cnam', nom: 'dossier-cnam', nomClair: 'Le service de la CNAM', protocoles: ['SOAP'], sonde: () => this.sondeTexte(`${environment.cnamUrl}/dossier-cnam.wsdl`) },
    { id: 'telemetrie', nom: 'telemetrie', nomClair: 'Le suivi des capteurs', protocoles: ['gRPC'] },
    { id: 'keycloak', nom: 'keycloak', nomClair: 'Le service de connexion', protocoles: ['OIDC'],
      sonde: () => this.sondeTexte(`${environment.keycloak.authority}/.well-known/openid-configuration`) },
  ];

  constructor() {
    timer(0, 15000)
      .pipe(
        switchMap(() => forkJoin(Object.fromEntries(this.services.map((s) => [s.id, s.sonde ? s.sonde() : of<EtatService>('INTERNE')])))),
        takeUntilDestroyed(inject(DestroyRef)),
      )
      .subscribe((etats) => this.etats.set(etats));
  }

  etat(id: string): EtatService {
    return this.etats()[id] ?? 'VERIFICATION';
  }

  /** Requêtes de santé : un échec est attendu et affiché par l'écran, jamais en snackbar. */
  private readonly contexte = () => new HttpContext().set(SANS_NOTIFICATION, true);

  private sondeGateway(): Observable<EtatService> {
    return this.http.get<{ status: string }>(environment.santeGatewayUrl, { context: this.contexte() }).pipe(
      map((s) => {
        this.statutGateway.set(s.status);
        return s.status === 'UP' ? ('DISPONIBLE' as const) : ('INDISPONIBLE' as const);
      }),
      catchError((e) => {
        this.statutGateway.set(e.status === 503 ? 'DOWN' : 'injoignable');
        return of<EtatService>('INDISPONIBLE');
      }),
    );
  }

  private sondeTexte(url: string): Observable<EtatService> {
    return this.http.get(url, { responseType: 'text', context: this.contexte() }).pipe(
      map(() => 'DISPONIBLE' as const),
      catchError(() => of<EtatService>('INDISPONIBLE')),
    );
  }

  /** GraphQL n'est ouvert qu'aux médecins et administrateurs : sinon, l'état reste inconnu (connexion requise). */
  private sondeGraphql(): Observable<EtatService> {
    if (!this.auth.aUnRole('MEDECIN', 'ADMIN')) {
      return of<EtatService>('CONNEXION_REQUISE');
    }
    return this.http.post(environment.graphqlUrl, { query: '{ __typename }' }, { context: this.contexte() }).pipe(
      map(() => 'DISPONIBLE' as const),
      catchError(() => of<EtatService>('INDISPONIBLE')),
    );
  }
}
