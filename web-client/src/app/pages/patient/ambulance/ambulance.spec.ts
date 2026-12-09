import { TestBed } from '@angular/core/testing';
import { LOCALE_ID, signal } from '@angular/core';
import { registerLocaleData } from '@angular/common';
import localeFrTn from '@angular/common/locales/fr-TN';
import { provideRouter } from '@angular/router';
import { of } from 'rxjs';
import Ambulance from './ambulance';
import { MissionAmbulance, PortailService, StatutMission } from '../../../api/portail';
import { SessionService } from '../../../core/session.service';

const MISSION: MissionAmbulance = {
  id: 'AMB-2026-000007', identifiantPatient: 'PAT-0001', statut: StatutMission.SUR_PLACE, vehicule: 'SAMU-TN-01',
  etablissementDestination: 'Hôpital Charles Nicolle', delaiEstimeMinutes: 0, dateDemande: '2026-12-09T09:48:00+01:00',
};

/** timer(0) du rafraîchissement : laisse passer la première interrogation du portail. */
async function attendre(fixture: { detectChanges(): void; whenStable(): Promise<unknown> }): Promise<void> {
  await new Promise((ok) => setTimeout(ok, 20));
  fixture.detectChanges();
  await fixture.whenStable();
}

describe('Ambulance (suivi de la mission en cours)', () => {
  let missionsEnCours: MissionAmbulance[];
  const appels: unknown[] = [];

  beforeEach(() => {
    registerLocaleData(localeFrTn);
    appels.length = 0;
    TestBed.configureTestingModule({
      providers: [
        provideRouter([]),
        { provide: LOCALE_ID, useValue: 'fr-TN' },
        { provide: SessionService, useValue: { patientId: signal('PAT-0001'), titreDossier: signal('Mon dossier') } },
        {
          provide: PortailService, useValue: {
            listerMissionsAmbulance: (p: unknown) => { appels.push(['lister', p]); return of(missionsEnCours); },
            consulterMissionAmbulance: (p: unknown) => { appels.push(['consulter', p]); return of(MISSION); },
          },
        },
      ],
    });
  });

  it('affiche directement la mission en cours du patient, sans saisir d\'identifiant', async () => {
    missionsEnCours = [MISSION];
    const fixture = TestBed.createComponent(Ambulance);
    fixture.detectChanges();
    await attendre(fixture);

    expect(appels[0]).toEqual(['lister', { patientId: 'PAT-0001', enCours: true }]);
    const page: HTMLElement = fixture.nativeElement;
    expect(page.querySelector('[data-testid="mission"]')?.textContent).toContain('Mission AMB-2026-000007');
    expect(page.querySelector('[data-testid="mission"]')?.textContent).toContain('SAMU-TN-01');
    expect(page.querySelector('[data-testid="aucune-mission"]')).toBeNull();
    expect((page.querySelector('[data-testid="id-mission"]') as HTMLInputElement).value).toBe('');
  });

  it('aucune mission en cours : état vide, le champ AMB- reste disponible', async () => {
    missionsEnCours = [];
    const fixture = TestBed.createComponent(Ambulance);
    fixture.detectChanges();
    await attendre(fixture);

    const page: HTMLElement = fixture.nativeElement;
    expect(page.querySelector('[data-testid="aucune-mission"]')?.textContent).toContain("Aucune mission d'ambulance en cours.");
    expect(page.querySelector('[data-testid="mission"]')).toBeNull();
    expect(page.querySelector('[data-testid="id-mission"]')).not.toBeNull();
  });

  it('?mission=AMB-… : suit cette mission par son identifiant', async () => {
    missionsEnCours = [];
    const fixture = TestBed.createComponent(Ambulance);
    fixture.componentRef.setInput('mission', 'AMB-2026-000007');
    fixture.detectChanges();
    await attendre(fixture);

    expect(appels).toContainEqual(['consulter', { id: 'AMB-2026-000007' }]);
    expect(appels.some((a) => (a as unknown[])[0] === 'lister')).toBe(false);
    expect(fixture.nativeElement.querySelector('[data-testid="mission"]')?.textContent).toContain('AMB-2026-000007');
  });
});
