import { APIRequestContext, Page, expect, test } from '@playwright/test';
import { execSync } from 'node:child_process';
import { prochainJourOuvre, seConnecter } from './outils';

/**
 * Assistant (bonus 4), en mode règles (sans ANTHROPIC_API_KEY), contre la stack Docker complète :
 *   - ahmed demande ses prochains rendez-vous, puis en prend un et le confirme (puis l'annule, pour rejouer le test) ;
 *   - dr.chaabane demande les patients à risque ;
 *   - admin demande les workflows en échec et relance le workflow de démonstration (WF-AAAA-900001) jusqu'à FACTUREE.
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

test("admin : workflows en échec, puis relance confirmée jusqu'à FACTUREE", async ({ page, request }) => {
  test.setTimeout(120_000);
  // workflow de démonstration de l'orchestrateur : PAT-0003, alerte ÉLEVÉE, RDV d'urgence en échec (portail indisponible)
  const workflowId = await workflowDemoEnEchec(request);

  await seConnecter(page, 'admin');
  await ouvrirAssistant(page);
  let reponse = await demander(page, 'Quels workflows sont en échec ?');
  await expect(reponse.getByTestId('appel-outil')).toHaveText(/via REST · orchestrateur · \d+ ms/);
  await expect(reponse).toContainText(workflowId);
  await expect(reponse).toContainText('étape INTERVENTION_DECLENCHEE');

  // la relance est seulement proposée : rien ne bouge avant le clic sur « Confirmer »
  reponse = await demander(page, `Relance le workflow ${workflowId}`);
  const carte = reponse.getByTestId('carte-action');
  await expect(carte).toContainText(workflowId);
  expect((await lireWorkflow(request, workflowId)).etat).toBe('ECHEC');
  await carte.getByTestId('confirmer-action').click();
  await expect(carte.getByTestId('resultat-action')).toContainText('Exécutée', { timeout: 20_000 });

  // la relance reprend à INTERVENTION_DECLENCHEE (le portail tourne) et va jusqu'à la facturation
  await expect(async () => {
    expect((await lireWorkflow(request, workflowId)).etat).toBe('FACTUREE');
  }).toPass({ timeout: 60_000, intervals: [2000] });
  reponse = await demander(page, `Détail du workflow ${workflowId}`);
  await expect(reponse).toContainText('état FACTUREE');
});

const ORCHESTRATEUR = 'http://localhost:8080/api/orchestrateur';

async function jetonAdmin(request: APIRequestContext): Promise<string> {
  const r = await request.post('http://localhost:8180/realms/sahticonnect/protocol/openid-connect/token', {
    form: { grant_type: 'password', client_id: 'scripts', username: 'admin', password: 'demo' },
  });
  return (await r.json()).access_token as string;
}

async function lireWorkflow(request: APIRequestContext, id: string): Promise<{ id: string; etat: string }> {
  const r = await request.get(`${ORCHESTRATEUR}/workflows/${id}`, { headers: { Authorization: `Bearer ${await jetonAdmin(request)}` } });
  expect(r.status()).toBe(200);
  return r.json();
}

/**
 * Workflow de démonstration WF-AAAA-900001 (chargé par l'orchestrateur sur base vide). Une exécution précédente du
 * test l'a déjà relancé (FACTUREE) : il est alors remis dans son état de démonstration (étapes de la relance
 * supprimées) directement en base, pour que le test reste rejouable sans arrêter aucun service.
 */
async function workflowDemoEnEchec(request: APIRequestContext): Promise<string> {
  const r = await request.get(`${ORCHESTRATEUR}/workflows`, {
    params: { patientId: 'PAT-0003' }, headers: { Authorization: `Bearer ${await jetonAdmin(request)}` },
  });
  expect(r.status()).toBe(200);
  const demo = ((await r.json()) as { id: string; etat: string }[]).find((w) => /^WF-\d{4}-900001$/.test(w.id));
  expect(demo, "workflow de démonstration WF-AAAA-900001 (base de l'orchestrateur créée vide)").toBeDefined();
  if (demo!.etat !== 'ECHEC') {
    remettreEnEchec(demo!.id);
    expect((await lireWorkflow(request, demo!.id)).etat).toBe('ECHEC');
  }
  return demo!.id;
}

function remettreEnEchec(id: string): void {
  const sql = `
    DELETE FROM etape_workflow WHERE workflow_id = '${id}' AND tentative > 1;
    UPDATE workflow SET etat = 'ECHEC', etape_en_echec = 'INTERVENTION_DECLENCHEE', en_cours = false, tentative = 1,
      type_intervention = 'RDV_URGENCE', reference_externe = NULL, description_intervention = NULL, intervention_id = NULL,
      numero_feuille_soins = NULL, montant_total = NULL, part_cnam = NULL, part_patient = NULL,
      statut_facturation = 'EN_ATTENTE', date_mise_a_jour = now()
    WHERE id = '${id}';`;
  execSync('docker compose exec -T postgres psql -U postgres -d orchestrateur -v ON_ERROR_STOP=1', {
    cwd: RACINE, input: sql, stdio: ['pipe', 'ignore', 'inherit'],
  });
}
