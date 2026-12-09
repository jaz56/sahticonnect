import { APIRequestContext, Page, expect, test } from '@playwright/test';
import { execSync } from 'node:child_process';
import { prochainJourOuvre, seConnecter } from './outils';

/**
 * Assistant (bonus 4), en mode règles (sans ANTHROPIC_API_KEY), contre la stack Docker complète :
 *   - ahmed demande ses prochains rendez-vous, puis en prend un et le confirme (puis l'annule, pour rejouer le test) ;
 *   - dr.chaabane demande les patients à risque ;
 *   - admin demande les workflows en échec et en relance un.
 * Chaque réponse montre l'appel réel (« via REST · portail-patient · N ms ») : rien n'est inventé.
 *   npx playwright test assistant
 */

const RACINE = '..';

async function ouvrirAssistant(page: Page): Promise<void> {
  await page.getByTestId('ouvrir-assistant').click();
  await expect(page.getByTestId('panneau-assistant')).toBeVisible();
  await expect(page.getByTestId('mode-assistant')).toHaveText(/Mode (règles|IA)/);
}

/** Pose une question et renvoie la dernière réponse de l'assistant, une fois complète. */
async function demander(page: Page, question: string) {
  await page.getByTestId('question-assistant').fill(question);
  await page.getByTestId('envoyer-question').click();
  const reponse = page.getByTestId('message-assistant').last();
  await expect(reponse).not.toContainText('Recherche en cours', { timeout: 20_000 });
  await expect(page.getByTestId('question-assistant')).toBeEnabled();
  await expect(page.getByTestId('envoyer-question')).toBeDisabled(); // champ vidé, réponse terminée
  return reponse;
}

test.describe.configure({ mode: 'serial' });

test('ahmed : prochains rendez-vous, puis prise de rendez-vous avec confirmation', async ({ page }) => {
  await seConnecter(page, 'ahmed');
  await ouvrirAssistant(page);
  await expect(page.getByTestId('suggestion').first()).toHaveText('Quels sont mes prochains rendez-vous ?');

  // 1. lecture : un appel REST réel au portail, le texte vient de sa réponse
  let reponse = await demander(page, 'Quels sont mes prochains rendez-vous ?');
  await expect(reponse.getByTestId('appel-outil')).toHaveText(/via REST · portail-patient · \d+ ms/);
  await expect(reponse.getByTestId('carte-action')).toHaveCount(0);

  // 2. action : seulement PROPOSÉE (carte), rien n'est réservé avant le clic sur « Confirmer »
  const jour = prochainJourOuvre(5 + Math.floor(Math.random() * 8)); // le portail garde 14 jours de créneaux
  reponse = await demander(page, `Je voudrais un rendez-vous avec le Dr Chaabane le ${jour}`);
  const carte = reponse.getByTestId('carte-action');
  await expect(carte).toBeVisible();
  await expect(carte).toContainText('Dr Mohamed Chaabane');
  await carte.getByTestId('confirmer-action').click();
  const resultat = carte.getByTestId('resultat-action');
  await expect(resultat).toContainText('Exécutée');
  const rdvId = (await resultat.textContent())!.match(/RDV-\d{4}-\d{6}/)![0];
  await expect(carte.getByTestId('appel-outil')).toHaveText(/via REST · portail-patient/);

  // 3. le rendez-vous existe bien : l'assistant le retrouve dans le portail
  reponse = await demander(page, 'Quels sont mes prochains rendez-vous ?');
  await expect(reponse).toContainText(rdvId);

  // remise en état : annulation, elle aussi confirmée
  reponse = await demander(page, `Annuler le rendez-vous ${rdvId}`);
  await reponse.getByTestId('confirmer-action').click();
  await expect(reponse.getByTestId('resultat-action')).toContainText('Exécutée');
});

test('dr.chaabane : patients à risque (GraphQL)', async ({ page }) => {
  await seConnecter(page, 'dr.chaabane');
  await ouvrirAssistant(page);
  await page.getByTestId('suggestion').filter({ hasText: 'Quels patients sont à risque ?' }).click();
  const reponse = page.getByTestId('message-assistant').last();
  await expect(reponse.getByTestId('appel-outil')).toHaveText(/via GraphQL · dashboard-medical · \d+ ms/, { timeout: 20_000 });
  await expect(reponse).toContainText(/PAT-000\d|Aucun patient/);
});

test('admin : workflows en échec, puis relance confirmée', async ({ page, request }) => {
  test.setTimeout(240_000);
  // un workflow en échec : portail-patient arrêté pendant une alerte ÉLEVÉE (le RDV d'urgence ne peut pas être créé)
  const workflowId = await creerWorkflowEnEchec(request);

  await seConnecter(page, 'admin');
  await ouvrirAssistant(page);
  let reponse = await demander(page, 'Quels workflows sont en échec ?');
  await expect(reponse.getByTestId('appel-outil')).toHaveText(/via REST · orchestrateur · \d+ ms/);
  await expect(reponse).toContainText(workflowId);

  reponse = await demander(page, `Relance le workflow ${workflowId}`);
  const carte = reponse.getByTestId('carte-action');
  await expect(carte).toContainText(workflowId);
  await carte.getByTestId('confirmer-action').click();
  await expect(carte.getByTestId('resultat-action')).toContainText('Exécutée', { timeout: 20_000 });

  // la relance reprend les étapes manquantes : le workflow quitte l'état ECHEC
  await expect(async () => {
    const r = await demander(page, `Détail du workflow ${workflowId}`);
    await expect(r).not.toContainText('ECHEC', { timeout: 1000 });
  }).toPass({ timeout: 60_000, intervals: [3000] });
});

async function jetonAdmin(request: APIRequestContext): Promise<string> {
  const r = await request.post('http://localhost:8180/realms/sahticonnect/protocol/openid-connect/token', {
    form: { grant_type: 'password', client_id: 'scripts', username: 'admin', password: 'demo' },
  });
  return (await r.json()).access_token as string;
}

async function creerWorkflowEnEchec(request: APIRequestContext): Promise<string> {
  execSync('docker compose stop portail-patient', { cwd: RACINE, stdio: 'ignore' });
  try {
    const reponse = await request.post('http://localhost:8080/api/orchestrateur/workflows/declencher', {
      headers: { Authorization: `Bearer ${await jetonAdmin(request)}` },
      data: {
        alerteId: `ALR-${new Date().getFullYear()}-${700000 + Math.floor(Math.random() * 100000)}`,
        patientId: 'PAT-0003', niveau: 'ELEVEE', typeMesure: 'FREQUENCE_CARDIAQUE', valeur: 118, seuilFranchi: 'FC ≥ 110',
        message: 'Alerte ELEVEE : fréquence cardiaque 118 bpm (FC ≥ 110)',
        horodatage: new Date(Date.now() + 3600_000).toISOString().replace(/\.\d{3}Z$/, '+01:00'),
      },
    });
    expect(reponse.status()).toBe(202);
    const workflowId = (await reponse.json()).id as string;
    await expect(async () => {
      const wf = await request.get(`http://localhost:8080/api/orchestrateur/workflows/${workflowId}`, {
        headers: { Authorization: `Bearer ${await jetonAdmin(request)}` },
      });
      expect((await wf.json()).etat).toBe('ECHEC');
    }).toPass({ timeout: 60_000, intervals: [2000] });
    return workflowId;
  } finally {
    // redémarrage et attente du healthcheck ; le circuit breaker de l'orchestrateur se referme ensuite
    execSync('docker compose start portail-patient', { cwd: RACINE, stdio: 'ignore' });
    execSync('docker compose up -d --wait portail-patient', { cwd: RACINE, stdio: 'ignore', timeout: 180_000 });
    await new Promise((r) => setTimeout(r, 31_000));
  }
}
