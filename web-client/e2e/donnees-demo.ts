import { execSync } from 'node:child_process';
import { existsSync, mkdirSync, readFileSync, rmSync, writeFileSync } from 'node:fs';
import { join } from 'node:path';

/**
 * Remise en état des données de démonstration après les tests Playwright.
 *
 * Les tests passent par les vrais services : ils prennent des rendez-vous, déclenchent des alertes (workflows, RDV
 * d'urgence, ambulances, fiches, feuilles de soins), relancent le workflow de démonstration… Pour que la démo garde
 * ses données d'origine, on photographie AVANT les tests les bases qu'ils modifient (pg_dump, données seulement,
 * séquences comprises) et on les restaure À LA FIN (TRUNCATE + rechargement, en une seule transaction par base).
 *
 * Tout passe par `docker compose exec postgres` : aucun service n'est arrêté ni redémarré. Les services relisent la
 * base à chaque requête (identifiants tirés de séquences PostgreSQL, simulation d'ambulance et niveau de risque
 * recalculés depuis la base) : la restauration à chaud est sans effet de bord.
 *
 * telemetrie n'est pas concernée (les tests déclenchent les alertes par l'orchestrateur, pas par le capteur).
 * Désactivable avec E2E_REMISE_EN_ETAT=0 (stack hors Docker, par exemple).
 */

const RACINE = join(__dirname, '..', '..');
const DOSSIER = join(__dirname, '..', '.e2e-instantane');
export const BASES = ['portail', 'dashboard', 'cnam', 'orchestrateur'] as const;

function active(): boolean {
  return process.env['E2E_REMISE_EN_ETAT'] !== '0';
}

/** Exécute un script SQL sur une base (psql du conteneur postgres) ; `transaction` : tout ou rien. */
function psql(base: string, script: string, transaction = false): string {
  return execSync(`docker compose exec -T postgres psql -U postgres -d ${base} -v ON_ERROR_STOP=1 -q -At`
    + (transaction ? ' --single-transaction' : ''), {
    cwd: RACINE, input: script, encoding: 'utf8', maxBuffer: 64 * 1024 * 1024, stdio: ['pipe', 'pipe', 'pipe'],
  });
}

/** Photographie des bases (avant les tests). */
export function photographier(): void {
  if (!active()) {
    return;
  }
  mkdirSync(DOSSIER, { recursive: true });
  for (const base of BASES) {
    const donnees = execSync(`docker compose exec -T postgres pg_dump -U postgres -d ${base} --data-only --disable-triggers --no-owner`, {
      cwd: RACINE, encoding: 'utf8', maxBuffer: 64 * 1024 * 1024, stdio: ['ignore', 'pipe', 'pipe'],
    });
    writeFileSync(join(DOSSIER, `${base}.sql`), donnees, 'utf8');
  }
  console.log(`[données de démo] bases photographiées : ${BASES.join(', ')}`);
}

/** Restauration (après les tests) : chaque base revient exactement à la photographie, séquences comprises. */
export function restaurer(): void {
  if (!active()) {
    return;
  }
  for (const base of BASES) {
    const fichier = join(DOSSIER, `${base}.sql`);
    if (!existsSync(fichier)) {
      continue;
    }
    const tables = psql(base, "SELECT string_agg(format('%I.%I', schemaname, tablename), ', ') "
      + "FROM pg_tables WHERE schemaname = 'public';").trim();
    psql(base, (tables ? `TRUNCATE ${tables};\n` : '') + readFileSync(fichier, 'utf8'), true);
  }
  rmSync(DOSSIER, { recursive: true, force: true });
  console.log(`[données de démo] bases restaurées : ${BASES.join(', ')}`);
}

/** globalSetup de Playwright : photographie, puis renvoie la restauration (exécutée en fin de run, même en échec). */
export default function remiseEnEtat(): () => void {
  photographier();
  return restaurer;
}
