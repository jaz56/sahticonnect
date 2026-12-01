import { Page, expect, test } from '@playwright/test';
import { CompteDemo, choisirOption, declencherAlerteApi, prochainJourOuvre, seConnecter } from './outils';

/**
 * Captures avant/après de la refonte, phase B : TOUS les écrans, 1440 × 900, page entière (docs/captures/refonte/phase-b/).
 *   $env:REFONTE_B='avant'                       → tous les écrans
 *   $env:REFONTE_B_ECRANS='accueil,cnam'         → seulement ces écrans (préfixes des noms)
 *   $env:REFONTE_WF='WF-…'                       → workflow affiché sur l'écran Workflows
 * Ignoré sans REFONTE_B (ne réécrit pas les captures à chaque exécution des tests).
 */
const phase = process.env['REFONTE_B'];
const filtre = (process.env['REFONTE_B_ECRANS'] ?? '').split(',').map((s) => s.trim()).filter(Boolean);
const DOSSIER = '../docs/captures/refonte/phase-b';

test.describe.configure({ mode: 'serial' });
test.skip(!phase, 'captures de la refonte phase B : définir REFONTE_B=avant ou REFONTE_B=apres');

async function capturer(page: Page, nom: string): Promise<void> {
  // borné : le flux SSE (workflows) et la subscription GraphQL gardent une connexion ouverte
  await page.waitForLoadState('networkidle', { timeout: 5000 }).catch(() => undefined);
  await page.waitForTimeout(1200);
  // en haut de page : un clic (onglet) a pu faire défiler, et la capture pleine page décalerait les éléments collants
  await page.evaluate(() => window.scrollTo(0, 0));
  await page.screenshot({ path: `${DOSSIER}/${phase}-${nom}.png`, fullPage: true });
}

interface Ecran {
  nom: string;
  compte: CompteDemo | null;
  ouvrir: (page: Page) => Promise<void>;
}

const ECRANS: Ecran[] = [
  { nom: 'accueil-deconnecte', compte: null, ouvrir: async (p) => { await p.goto('/'); await expect(p.getByTestId('connexion').first()).toBeVisible(); } },
  {
    nom: 'connexion-keycloak', compte: null, ouvrir: async (p) => {
      await p.goto('/');
      await p.getByTestId('connexion').first().click();
      await expect(p.locator('#username')).toBeVisible();
    },
  },
  { nom: 'accueil', compte: 'admin', ouvrir: async (p) => { await p.goto('/'); await expect(p.getByTestId('etat-gateway')).toContainText('UP'); } },
  { nom: 'patient-profil', compte: 'ahmed', ouvrir: async (p) => { await p.goto('/patient/profil'); } },
  {
    nom: 'patient-prise-rdv', compte: 'ahmed', ouvrir: async (p) => {
      // les 4 étapes remplies : médecin, date, premier créneau libre (récapitulatif visible)
      await p.goto('/patient/prendre-rdv');
      await choisirOption(p, 'choix-medecin', /Dr /);
      await p.getByTestId('choix-date').fill(prochainJourOuvre(3));
      await p.getByTestId('choix-date').press('Tab');
      await p.getByTestId('creneaux').getByRole('option').first().click();
    },
  },
  { nom: 'patient-rdv', compte: 'ahmed', ouvrir: async (p) => { await p.goto('/patient/rdv'); } },
  { nom: 'patient-ordonnances', compte: 'ahmed', ouvrir: async (p) => { await p.goto('/patient/ordonnances'); } },
  {
    // mission de démonstration d'ahmed (données de test du portail) : le suivi s'affiche en entier
    nom: 'patient-ambulance', compte: 'ahmed', ouvrir: async (p) => {
      await p.goto('/patient/ambulance');
      await p.getByTestId('id-mission').fill(process.env['REFONTE_MISSION'] ?? 'AMB-2026-900001');
      await p.getByRole('button', { name: 'Suivre la mission' }).click();
      await expect(p.getByTestId('mission')).toBeVisible();
    },
  },
  { nom: 'medecin-tableau-de-bord', compte: 'dr.chaabane', ouvrir: async (p) => { await p.goto('/medecin/tableau-de-bord'); } },
  { nom: 'medecin-fiche-patient', compte: 'dr.chaabane', ouvrir: async (p) => { await p.goto('/medecin/patients/PAT-0001'); await expect(p.getByTestId('couverture')).toBeVisible(); } },
  {
    // deux alertes déclenchées par l'API pendant que la page écoute : liste, interventions et toast visibles
    nom: 'medecin-alertes-direct', compte: 'dr.chaabane', ouvrir: async (p) => {
      const websocket = p.waitForEvent('websocket');
      await p.goto('/medecin/alertes');
      await websocket;
      await p.waitForTimeout(1500);
      await declencherAlerteApi(p.request, 'PAT-0003', 'ELEVEE');
      await declencherAlerteApi(p.request, 'PAT-0001', 'CRITIQUE');
      await expect(p.locator('[data-alerte]').first()).toBeVisible({ timeout: 20_000 });
      await p.waitForTimeout(2500);
    },
  },
  {
    nom: 'admin-workflows', compte: 'admin', ouvrir: async (p) => {
      await p.goto(`/admin/workflows${process.env['REFONTE_WF'] ? '?id=' + process.env['REFONTE_WF'] : ''}`);
      await expect(p.getByTestId('etat-flux')).toContainText('connecté');
    },
  },
  {
    nom: 'cnam-verifier', compte: 'admin', ouvrir: async (p) => {
      await p.goto('/admin/cnam');
      await p.getByTestId('envoyer-verifier').click();
      await expect(p.getByTestId('resultat-verifier')).toBeVisible();
    },
  },
  {
    nom: 'cnam-fault', compte: 'admin', ouvrir: async (p) => {
      await p.goto('/admin/cnam');
      await p.getByTestId('vignette').fill('VG-2026-000003');
      await p.getByTestId('envoyer-verifier').click();
      await expect(p.getByTestId('soap-fault')).toBeVisible();
      await p.getByRole('tab', { name: /Réponse brute/ }).click();
    },
  },
  { nom: 'cnam-comparer', compte: 'admin', ouvrir: async (p) => { await p.goto('/admin/cnam'); await p.getByRole('tab', { name: 'comparerGaranties' }).click(); } },
  { nom: 'cnam-historique', compte: 'admin', ouvrir: async (p) => { await p.goto('/admin/cnam'); await p.getByRole('tab', { name: 'consulterHistorique' }).click(); } },
  { nom: 'cnam-emettre', compte: 'admin', ouvrir: async (p) => { await p.goto('/admin/cnam'); await p.getByRole('tab', { name: 'emettreFeuilleDeSoins' }).click(); } },
  { nom: 'acces-refuse', compte: 'ahmed', ouvrir: async (p) => { await p.goto('/admin/workflows'); await expect(p.getByTestId('acces-refuse')).toBeVisible(); } },
];

for (const ecran of ECRANS) {
  test(ecran.nom, async ({ browser }) => {
    test.skip(filtre.length > 0 && !filtre.some((f) => ecran.nom.startsWith(f)), 'écran non demandé');
    // un contexte par écran : chaque compte a sa propre session Keycloak
    const contexte = await browser.newContext();
    const page = await contexte.newPage();
    if (ecran.compte) {
      await seConnecter(page, ecran.compte);
    }
    await ecran.ouvrir(page);
    await capturer(page, ecran.nom);
    await contexte.close();
  });
}
