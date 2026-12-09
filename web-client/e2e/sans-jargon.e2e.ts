import { APIRequestContext, Page, expect, test } from '@playwright/test';
import { CompteDemo, activerModeTechnique, seConnecter } from './outils';

/**
 * « Accès simple et transparent » : en mode normal (par défaut), AUCUN terme technique dans le texte visible
 * d'aucun écran des 3 rôles, de l'accueil public, ni des réponses de l'assistant :
 *   REST, GraphQL, SOAP, SSE, gRPC (respect de la casse), gateway, orchestrateur, localhost, api/ (sans casse).
 * En « mode technique » (menu de l'utilisateur), ces informations réapparaissent, ainsi que le lien « Architecture ».
 *   npx playwright test sans-jargon
 */

const TERMES_CASSE = /\b(REST|GraphQL|SOAP|SSE|gRPC)\b/;
const TERMES = /gateway|orchestrateur|localhost|api\//i;

/** Termes interdits trouvés dans le texte visible de la page (panneau de l'assistant compris). */
async function jargon(page: Page): Promise<string[]> {
  const texte = await page.locator('body').innerText();
  const trouves: string[] = [];
  for (const motif of [new RegExp(TERMES_CASSE, 'g'), new RegExp(TERMES, 'gi')]) {
    for (const m of texte.matchAll(motif)) {
      const i = m.index ?? 0;
      trouves.push(`« ${m[0]} » dans « …${texte.slice(Math.max(0, i - 40), i + 40).replace(/\s+/g, ' ')}… »`);
    }
  }
  return trouves;
}

/** Ouvre l'écran, attend la fin des chargements, renvoie les termes interdits trouvés (préfixés par l'écran). */
async function controler(page: Page, nom: string, url: string | null, apres?: (p: Page) => Promise<void>): Promise<string[]> {
  if (url) {
    await page.goto(url);
  }
  await page.waitForLoadState('networkidle', { timeout: 5000 }).catch(() => undefined);
  await page.waitForTimeout(1200);
  if (apres) {
    await apres(page);
    await page.waitForTimeout(800);
  }
  return (await jargon(page)).map((t) => `${nom} : ${t}`);
}

async function demander(page: Page, question: string): Promise<void> {
  if (!(await page.getByTestId('panneau-assistant').isVisible().catch(() => false))) {
    await page.getByTestId('ouvrir-assistant').click();
  }
  await page.getByTestId('question-assistant').fill(question);
  await page.getByTestId('envoyer-question').click();
  await expect(page.getByTestId('message-assistant').last()).not.toContainText('Recherche en cours', { timeout: 20_000 });
}

async function workflowEnEchec(request: APIRequestContext): Promise<string | null> {
  const jeton = await request.post('http://localhost:8180/realms/sahticonnect/protocol/openid-connect/token', {
    form: { grant_type: 'password', client_id: 'scripts', username: 'admin', password: 'demo' },
  });
  const r = await request.get('http://localhost:8080/api/orchestrateur/workflows?etat=ECHEC', {
    headers: { Authorization: `Bearer ${(await jeton.json()).access_token}` },
  });
  const liste = (await r.json()) as { id: string }[];
  return liste[0]?.id ?? null;
}

const PATIENT = ['/', '/patient/profil', '/patient/prendre-rdv', '/patient/rdv', '/patient/ordonnances', '/patient/ambulance'];

const ECRANS: Record<string, { compte: CompteDemo; urls: string[]; questions: string[] }> = {
  ahmed: {
    compte: 'ahmed',
    urls: [...PATIENT, '/medecin/tableau-de-bord' /* accès refusé */, '/admin/workflows'],
    questions: ['Quels sont mes prochains rendez-vous ?', 'Où est mon ambulance ?', 'Quelles sont mes ordonnances actives ?',
      'Annuler mon prochain rendez-vous'],
  },
  'dr.chaabane': {
    compte: 'dr.chaabane',
    urls: [...PATIENT, '/medecin/tableau-de-bord', '/medecin/patients/PAT-0001', '/medecin/patients/PAT-0003', '/medecin/alertes'],
    questions: ['Quels patients sont à risque ?', 'Quelles alertes ne sont pas résolues ?', 'Résumé du patient PAT-0001'],
  },
  admin: {
    compte: 'admin',
    urls: ['/', '/admin/workflows', '/admin/workflows?etat=ECHEC', '/admin/cnam'],
    questions: ['Quelles prises en charge sont en échec ?', 'Vérifier les droits CNAM de PAT-0002',
      'Comparer les garanties pour PAT-0003', 'Historique CNAM de PAT-0001', 'Relance la première'],
  },
};

test.describe.configure({ mode: 'serial' });

test('accueil public (déconnecté) : aucun terme technique', async ({ page }) => {
  const trouves = await controler(page, 'accueil public', '/');
  await expect(page.getByTestId('accueil-public')).toBeVisible();
  expect(trouves, trouves.join('\n')).toEqual([]);
});

for (const [nom, { compte, urls, questions }] of Object.entries(ECRANS)) {
  test(`${nom} : aucun terme technique, sur tous ses écrans et dans l'assistant`, async ({ page, request }) => {
    test.setTimeout(180_000);
    await seConnecter(page, compte);
    const trouves: string[] = [];
    for (const url of urls) {
      trouves.push(...(await controler(page, url, url)));
    }
    if (compte === 'admin') {
      // détail d'une prise en charge en échec (frise, motif), puis la CNAM : chaque onglet et une erreur SOAP
      const wf = await workflowEnEchec(request);
      if (wf) {
        trouves.push(...(await controler(page, `workflow ${wf}`, `/admin/workflows?id=${wf}`)));
      }
      for (const onglet of ['Comparer les garanties', 'Historique des soins', 'Émettre une feuille de soins']) {
        trouves.push(...(await controler(page, `cnam ${onglet}`, '/admin/cnam',
          async (p) => { await p.getByRole('tab', { name: onglet }).click(); })));
      }
      trouves.push(...(await controler(page, 'cnam erreur', '/admin/cnam', async (p) => {
        await p.getByTestId('vignette').fill('VG-2026-000003'); // vignette d'un autre patient → erreur de la CNAM
        await p.getByTestId('envoyer-verifier').click();
        await expect(p.getByTestId('soap-fault')).toBeVisible();
      })));
      await expect(page.getByTestId('lien-architecture')).toHaveCount(0);
    }
    // menu de l'utilisateur ouvert (interrupteur « Mode technique »)
    trouves.push(...(await controler(page, 'menu utilisateur', '/', async (p) => { await p.getByTestId('utilisateur').click(); })));
    await page.keyboard.press('Escape');
    // assistant : réponses, cartes d'action, sans ligne « via » ni badge du mode
    for (const question of questions) {
      await demander(page, question);
      trouves.push(...(await controler(page, `assistant « ${question} »`, null)));
    }
    await expect(page.getByTestId('appel-outil')).toHaveCount(0);
    await expect(page.getByTestId('mode-assistant')).toHaveCount(0);
    expect(trouves, `${trouves.length} terme(s) technique(s) visible(s) :\n${trouves.join('\n')}`).toEqual([]);
  });
}

test('mode technique : les informations techniques réapparaissent, avec la page Architecture', async ({ page }) => {
  await activerModeTechnique(page);
  await seConnecter(page, 'admin');
  // barre latérale : protocoles ; lien Architecture
  await expect(page.locator('nav')).toContainText('REST');
  await expect(page.locator('nav')).toContainText('SOAP');
  await page.getByTestId('lien-architecture').click();
  await expect(page).toHaveURL(/\/architecture$/);
  await expect(page.getByTestId('etat-gateway')).toBeVisible();
  const architecture = await page.locator('body').innerText();
  expect(architecture).toMatch(TERMES_CASSE);
  expect(architecture).toMatch(/gateway/i);
  // ligne technique sous les titres, opérations SOAP et échange XML
  await page.goto('/admin/cnam');
  await expect(page.getByRole('tab', { name: 'verifierDroitsCNAM' })).toBeVisible();
  await page.getByTestId('envoyer-verifier').click();
  await expect(page.getByRole('tab', { name: /Réponse brute/ })).toBeVisible();
  // assistant : ligne « via … » et badge du mode
  await demander(page, 'Quelles prises en charge sont en échec ?');
  await expect(page.getByTestId('mode-assistant')).toHaveText(/Mode (règles|IA)/);
  await expect(page.getByTestId('appel-outil').last()).toHaveText(/via REST · orchestrateur · \d+ ms/);
});

test('mode technique désactivé : la page Architecture redirige vers l\'accueil', async ({ page }) => {
  await seConnecter(page, 'admin');
  await page.goto('/architecture');
  await expect(page).not.toHaveURL(/architecture/);
});
