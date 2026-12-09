import { Component, inject } from '@angular/core';
import { BlocSection, EnTetePage, type ElementFil } from '../../shared/ui';
import { environment } from '../../../environments/environment';
import { EtatService, SanteServices } from '../../core/sante-services';
import { SchemaArchitecture } from './schema-architecture';

const LIBELLES_ETATS: Record<EtatService, string> = {
  VERIFICATION: 'Vérification…',
  DISPONIBLE: 'Disponible',
  INDISPONIBLE: 'Indisponible',
  CONNEXION_REQUISE: 'Connexion médecin requise',
  INTERNE: 'Interne, non exposé',
};

/**
 * Page « Architecture » (mode technique seulement) : schéma des services et de leurs protocoles, état technique de
 * chaque service sondé toutes les 15 s à travers la gateway. Pour la démonstration ; les utilisateurs ne la voient pas.
 */
@Component({
  selector: 'app-architecture',
  imports: [BlocSection, EnTetePage, SchemaArchitecture],
  providers: [SanteServices],
  template: `
    <app-en-tete-page [fil]="fil" titre="Architecture" sousTitre="Un client, un point d'entrée, un protocole par service"
                      [protocoles]="['HTTP', 'OIDC']" [appel]="'GET ' + urlSante + ' et sondes des contrats, toutes les 15 s'" />
    <div class="sc-page">
      <app-bloc-section titre="Schéma" sousTitre="Client web → API Gateway → 4 services (REST, GraphQL, REST + SSE, SOAP) → telemetrie (gRPC)" [accent]="true">
        <app-schema-architecture />
      </app-bloc-section>

      <app-bloc-section titre="État des services" sousTitre="Vérifié toutes les 15 s, à travers la gateway">
        <ul class="etats">
          @for (s of sante.services; track s.id) {
            <li [attr.data-service]="s.id" [attr.data-etat]="sante.etat(s.id)" [attr.data-testid]="s.id === 'gateway' ? 'etat-gateway' : null">
              <span class="nom sc-mono">{{ s.nom }}</span>
              <span class="sc-cluster protocoles">
                @for (p of s.protocoles; track p) { <span class="sc-etiquette">{{ p }}</span> }
              </span>
              <span [class]="'etat ' + sante.etat(s.id)">
                <span class="voyant" aria-hidden="true"></span>
                @if (s.id === 'gateway') { <span class="sc-mono">{{ sante.statutGateway() }}</span> } @else { {{ libelles[sante.etat(s.id)] }} }
              </span>
            </li>
          }
        </ul>
        <p class="sonde sc-t-12 sc-secondaire">Santé de la gateway : <span class="sc-mono sc-coupure">{{ urlSante }}</span></p>
      </app-bloc-section>
    </div>
  `,
  styleUrl: './architecture.scss',
})
export default class Architecture {
  protected readonly sante = inject(SanteServices);
  protected readonly urlSante = environment.santeGatewayUrl;
  protected readonly libelles = LIBELLES_ETATS;
  protected readonly fil: ElementFil[] = [{ libelle: 'Accueil', lien: '/' }, { libelle: 'Mode technique' }, { libelle: 'Architecture' }];
}
