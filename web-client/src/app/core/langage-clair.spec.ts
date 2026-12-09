import { TestBed } from '@angular/core/testing';
import { CLE_MODE_TECHNIQUE, ModeTechnique } from './mode-technique.service';
import { langageClair, messageErreurClair, messageEtape, serviceClair } from './langage-clair';

/** Termes qui ne doivent jamais apparaître hors du mode technique (même liste que e2e/sans-jargon.e2e.ts). */
const JARGON = /\b(REST|GraphQL|SOAP|SSE|gRPC)\b|gateway|orchestrateur|localhost|api\/|portail-patient|dashboard-medical|Exception|[A-Z]+_[A-Z_]+/i;

describe('langage clair', () => {
  it('reformule un texte libre de service : codes, services et exceptions', () => {
    const t = langageClair('Alerte ELEVEE FC ≥ 110 – intervention NON déclenchée (portail-patient indisponible : '
      + 'java.net.http.HttpTimeoutException) – facturation A_REGULARISER');
    expect(t).toContain('Alerte élevée');
    expect(t).toContain('intervention non déclenchée');
    expect(t).toContain('le service des rendez-vous');
    expect(t).not.toMatch(JARGON);
  });

  it('garde les identifiants et les sigles ordinaires', () => {
    expect(langageClair('Patient PAT-0001, RDV-2026-000001, CNAM')).toBe('Patient PAT-0001, RDV-2026-000001, CNAM');
  });

  it('nomme les services en langage courant', () => {
    expect(serviceClair('dossier-cnam')).toBe('le service de la CNAM');
    expect(serviceClair('inconnu')).toBe('un service de la plateforme');
  });

  it("explique une intervention en échec sans nom de service ni code", () => {
    const m = messageEtape('INTERVENTION_DECLENCHEE', 'ECHEC', { niveau: 'ELEVEE', typeIntervention: 'RDV_URGENCE' });
    expect(m).toBe("Le service des rendez-vous est momentanément indisponible. L'intervention n'a pas été déclenchée, "
      + 'le médecin a été prévenu.');
    expect(messageEtape('INTERVENTION_DECLENCHEE', 'ECHEC', { niveau: 'CRITIQUE' })).toContain('Le service des ambulances');
  });

  it('erreurs HTTP : phrases simples, sans code', () => {
    expect(messageErreurClair({ statut: 503, code: 'SERVICE_INDISPONIBLE', message: 'x', service: 'portail-patient' }))
      .toBe('Le service des rendez-vous est momentanément indisponible. Réessayez dans quelques instants.');
    expect(messageErreurClair({ statut: 403, code: 'ACCES_REFUSE', message: 'Accès refusé' })).not.toMatch(JARGON);
    expect(messageErreurClair({ statut: 0, code: 'RESEAU', message: "L'API Gateway (http://localhost:8080) ne répond pas" }))
      .not.toMatch(JARGON);
  });
});

describe('ModeTechnique', () => {
  beforeEach(() => localStorage.clear());

  it('désactivé par défaut, mémorisé dans le navigateur', () => {
    const mode = TestBed.inject(ModeTechnique);
    expect(mode.actif()).toBe(false);
    mode.basculer();
    expect(mode.actif()).toBe(true);
    expect(localStorage.getItem(CLE_MODE_TECHNIQUE)).toBe('oui');
    mode.definir(false);
    expect(localStorage.getItem(CLE_MODE_TECHNIQUE)).toBe('non');
  });
});
