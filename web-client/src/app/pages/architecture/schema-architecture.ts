import { Component } from '@angular/core';

/**
 * Schéma d'architecture, en SVG monochrome : traits fins, libellés en monospace, seul l'accent marque la gateway
 * (point d'entrée unique). Sous 720 px, le schéma laisse la place à une liste (un SVG réduit serait illisible).
 */
@Component({
  selector: 'app-schema-architecture',
  templateUrl: './schema-architecture.html',
  styleUrl: './schema-architecture.scss',
})
export class SchemaArchitecture {
  /** Services derrière la gateway : abscisse de la boîte, nom, protocole, port, route publique. */
  protected readonly services = [
    { x: 0, nom: 'portail-patient', protocole: 'REST', port: ':8082', route: '/api/portail' },
    { x: 250, nom: 'dashboard-medical', protocole: 'GraphQL', port: ':8083', route: '/api/graphql' },
    { x: 500, nom: 'orchestrateur', protocole: 'REST + SSE', port: ':8085', route: '/api/orchestrateur' },
    { x: 750, nom: 'dossier-cnam', protocole: 'SOAP', port: ':8081', route: '/api/cnam/ws' },
  ];
}
