import { Page, expect, test } from '@playwright/test';
import { writeFileSync, mkdirSync } from 'node:fs';
import { CompteDemo, prochainJourOuvre } from './outils';

/**
 * Contrôle automatique de la mise en page, sur TOUS les écrans des 3 rôles, à 1440 et 390 px de large.
 * Échoue si :
 *   ESPACEMENT : deux champs ou boutons voisins à moins de 12 px (bordure à bordure) ;
 *   ALIGNEMENT : un champ et un bouton sur la même ligne n'ont pas la même hauteur ou le même bord bas ;
 *   BORD       : un élément interactif à moins de 16 px du bord intérieur de son bloc ;
 *   LIBELLE    : un champ sans libellé visible au-dessus (libellé flottant ou placeholder seul) ;
 *   DEFILEMENT : la page défile horizontalement ;
 *   DEBORDEMENT: un texte dépasse de son conteneur.
 * Le panneau de l'assistant est contrôlé ouvert (suggestions, réponse, carte d'action proposée puis exécutée) pour
 * chaque compte connecté. « admin-technique » : mêmes écrans en mode technique, plus la page Architecture.
 * Le rapport complet (toutes les violations) est écrit dans test-results/mise-en-page/<compte>-<largeur>.txt.
 *   npx playwright test mise-en-page
 */

interface Ecran {
  nom: string;
  url: string;
  /** Action après le chargement (onglet, date…), pour contrôler aussi l'état qu'elle fait apparaître. */
  apres?: (page: Page) => Promise<void>;
}

const PATIENT: Ecran[] = [
  { nom: 'accueil', url: '/' },
  { nom: 'profil', url: '/patient/profil' },
  {
    nom: 'prendre-rdv', url: '/patient/prendre-rdv', apres: async (p) => {
      const date = p.getByTestId('choix-date');
      if (await date.isVisible().catch(() => false)) {
        await date.fill(prochainJourOuvre(3));
        await date.press('Tab');
      }
    },
  },
  { nom: 'mes-rdv', url: '/patient/rdv' },
  { nom: 'ordonnances', url: '/patient/ordonnances' },
  { nom: 'ambulance', url: '/patient/ambulance' },
];

/**
 * Panneau de l'assistant ouvert, après une question (réponse, ligne technique en mode technique, carte d'action
 * si proposée). `confirmer` : la carte est confirmée, pour contrôler aussi le résultat « Exécutée » et son message.
 */
function assistant(question: string, confirmer = false): Ecran {
  return {
    nom: confirmer ? 'assistant-action-executee' : 'assistant', url: '/', apres: async (p) => {
      await p.getByTestId('ouvrir-assistant').click();
      await p.getByTestId('suggestion').first().waitFor({ timeout: 10_000 }).catch(() => undefined);
      await p.getByTestId('question-assistant').fill(question);
      await p.getByTestId('envoyer-question').click();
      await expect(p.getByTestId('message-assistant').last()).not.toContainText('Recherche en cours', { timeout: 20_000 });
      if (confirmer) {
        await p.getByTestId('confirmer-action').last().click();
        await p.getByTestId('resultat-action').last().waitFor({ timeout: 20_000 });
      }
    },
  };
}

/** Onglet de l'écran CNAM, par son libellé (langage clair ou nom de l'opération SOAP en mode technique). */
function ongletCnam(nom: string, libelle: string): Ecran {
  return { nom, url: '/admin/cnam', apres: async (p) => { await p.getByRole('tab', { name: libelle }).click(); } };
}

const ECRANS_ADMIN: Ecran[] = [
  { nom: 'accueil', url: '/' },
  { nom: 'workflows', url: '/admin/workflows' },
  { nom: 'cnam-verifier', url: '/admin/cnam', apres: async (p) => { await p.getByTestId('envoyer-verifier').click(); await p.waitForTimeout(1500); } },
];

const ECRANS: Record<string, { compte: CompteDemo | null; technique?: boolean; ecrans: Ecran[] }> = {
  deconnecte: { compte: null, ecrans: [{ nom: 'accueil', url: '/' }] },
  ahmed: {
    compte: 'ahmed',
    ecrans: [...PATIENT, { nom: 'acces-refuse', url: '/medecin/tableau-de-bord' },
      assistant(`Je voudrais un rendez-vous avec le Dr Chaabane le ${prochainJourOuvre(9)}`),
      assistant(`Je voudrais un rendez-vous avec le Dr Chaabane le ${prochainJourOuvre(10)}`, true)],
  },
  'dr.chaabane': {
    compte: 'dr.chaabane',
    ecrans: [
      ...PATIENT,
      { nom: 'tableau-de-bord', url: '/medecin/tableau-de-bord' },
      { nom: 'fiche-patient', url: '/medecin/patients/PAT-0001' },
      { nom: 'alertes-direct', url: '/medecin/alertes' },
      assistant('Quelles alertes ne sont pas résolues ?'),
    ],
  },
  admin: {
    compte: 'admin',
    ecrans: [
      ...ECRANS_ADMIN,
      ongletCnam('cnam-comparer', 'Comparer les garanties'),
      ongletCnam('cnam-historique', 'Historique des soins'),
      ongletCnam('cnam-emettre', 'Émettre une feuille de soins'),
      assistant('Comparer les garanties pour PAT-0003'),
    ],
  },
  'admin-technique': {
    compte: 'admin',
    technique: true,
    ecrans: [
      ...ECRANS_ADMIN,
      { nom: 'cnam-xml', url: '/admin/cnam', apres: async (p) => {
        await p.getByTestId('envoyer-verifier').click();
        await p.getByRole('tab', { name: /Réponse brute/ }).click();
      } },
      ongletCnam('cnam-comparer', 'comparerGaranties'),
      ongletCnam('cnam-historique', 'consulterHistorique'),
      ongletCnam('cnam-emettre', 'emettreFeuilleDeSoins'),
      { nom: 'architecture', url: '/architecture' },
      assistant('Quelles prises en charge sont en échec ?'),
    ],
  },
};

const LARGEURS = [1440, 390];

/** Contrôles exécutés DANS la page ; renvoie une ligne par violation. */
function controler(): string[] {
  const violations: string[] = [];
  const visible = (e: Element) => {
    const r = e.getBoundingClientRect();
    const s = getComputedStyle(e);
    return r.width > 0 && r.height > 0 && s.visibility !== 'hidden' && s.display !== 'none' && !e.closest('[inert],[aria-hidden="true"]');
  };
  const nommer = (e: Element) => {
    const t = (e.getAttribute('data-testid') || e.getAttribute('aria-label') || (e.textContent ?? '').replace(/\s+/g, ' ').trim()).slice(0, 40);
    return `<${e.tagName.toLowerCase()}${e.id ? '#' + e.id : ''}> « ${t} »`;
  };
  // contrôles composés : leurs parties se touchent par conception
  const COMPOSES = '.sc-compose, .mat-mdc-paginator, .mat-button-toggle-group, .mat-mdc-tab-header, nav, .barre-laterale, .cdk-overlay-container, .mat-mdc-form-field-icon-suffix, .mat-mdc-form-field-icon-prefix, .mat-datepicker-toggle';
  // occulté : recouvert par une couche fixe (barre du haut collante après défilement, panneau de l'assistant ouvert
  // par-dessus la page) ; l'utilisateur ne le voit pas, il n'est donc pas comparé à ses voisins
  const couches = [document.querySelector('app-panneau-assistant'), document.querySelector('.barre-haut')].filter((c): c is Element => !!c);
  const occulte = (e: Element) => {
    const r = e.getBoundingClientRect();
    for (const couche of couches) {
      if (couche.contains(e)) continue;
      const p = couche.getBoundingClientRect();
      if (r.left < p.right && r.right > p.left && r.top < p.bottom && r.bottom > p.top) return true;
    }
    const x = r.left + r.width / 2, y = r.top + r.height / 2;
    if (x < 0 || y < 0 || x >= innerWidth || y >= innerHeight) return false;
    const dessus = document.elementFromPoint(x, y);
    if (!dessus || e.contains(dessus) || dessus.contains(e)) return false;
    const couche = dessus.closest('.barre-haut, app-panneau-assistant');
    return !!couche && !couche.contains(e);
  };
  const champs = [...document.querySelectorAll('.mat-mdc-form-field')].filter((c) => visible(c) && !occulte(c));
  const boutons = [...document.querySelectorAll('.mat-mdc-button-base, button')]
    .filter((b) => visible(b) && !occulte(b) &&!b.closest(COMPOSES) && !b.closest('.mat-mdc-form-field') && !b.classList.contains('evitement'));
  // boîte d'un champ : le cadre du contrôle (sans l'aide en dessous)
  const boite = (e: Element) => (e.classList.contains('mat-mdc-form-field') ? e.querySelector('.mat-mdc-text-field-wrapper') ?? e : e).getBoundingClientRect();
  const elements = [...champs.map((e) => ({ e, type: 'champ' })), ...boutons.map((e) => ({ e, type: 'bouton' }))];

  // ---------- ESPACEMENT et ALIGNEMENT ----------
  for (let i = 0; i < elements.length; i++) {
    for (let j = i + 1; j < elements.length; j++) {
      const a = elements[i], b = elements[j];
      if (a.e.contains(b.e) || b.e.contains(a.e)) continue;
      const ra = boite(a.e), rb = boite(b.e);
      const chevauchementV = Math.min(ra.bottom, rb.bottom) - Math.max(ra.top, rb.top);
      const chevauchementH = Math.min(ra.right, rb.right) - Math.max(ra.left, rb.left);
      const ecartH = Math.max(rb.left - ra.right, ra.left - rb.right);
      const ecartV = Math.max(rb.top - ra.bottom, ra.top - rb.bottom);
      const memeLigne = chevauchementV > 0;
      const memeColonne = chevauchementH > 0;
      if (memeLigne && ecartH < 12) {
        violations.push(`ESPACEMENT ${a.type} ${nommer(a.e)} et ${b.type} ${nommer(b.e)} : ${Math.round(ecartH)} px à l'horizontale (12 minimum)`);
      } else if (memeColonne && ecartV < 12) {
        violations.push(`ESPACEMENT ${a.type} ${nommer(a.e)} et ${b.type} ${nommer(b.e)} : ${Math.round(ecartV)} px à la verticale (12 minimum)`);
      }
      // champ + bouton côte à côte (même ligne, proches) : même hauteur, même bord bas
      if (a.type !== b.type && memeLigne && ecartH < 64 && chevauchementV > Math.min(ra.height, rb.height) / 2) {
        if (Math.abs(ra.height - rb.height) > 1) {
          violations.push(`ALIGNEMENT ${nommer(a.e)} (${Math.round(ra.height)} px) et ${nommer(b.e)} (${Math.round(rb.height)} px) : hauteurs différentes`);
        }
        if (Math.abs(ra.bottom - rb.bottom) > 1) {
          violations.push(`ALIGNEMENT ${nommer(a.e)} et ${nommer(b.e)} : bords bas décalés de ${Math.round(Math.abs(ra.bottom - rb.bottom))} px`);
        }
      }
    }
  }

  // ---------- BORD : élément interactif à 16 px au moins du bord intérieur de son bloc ----------
  const BLOCS = '.bloc, .panneau, .evenement, .mat-mdc-card, [data-bloc]';
  for (const { e } of elements) {
    const bloc = e.closest(BLOCS);
    if (!bloc || e.closest('td, th')) continue;   // une cellule de tableau porte déjà sa marge
    const rb = bloc.getBoundingClientRect();
    const s = getComputedStyle(bloc);
    const interieur = {
      left: rb.left + parseFloat(s.borderLeftWidth), right: rb.right - parseFloat(s.borderRightWidth),
      top: rb.top + parseFloat(s.borderTopWidth), bottom: rb.bottom - parseFloat(s.borderBottomWidth),
    };
    const r = boite(e);
    const distances = { gauche: r.left - interieur.left, droite: interieur.right - r.right, haut: r.top - interieur.top, bas: interieur.bottom - r.bottom };
    const trop = Object.entries(distances).filter(([, d]) => d < 15.5);
    if (trop.length > 0) {
      violations.push(`BORD ${nommer(e)} : ${trop.map(([cote, d]) => `${Math.round(d)} px du bord ${cote}`).join(', ')} (16 minimum)`);
    }
  }

  // ---------- LIBELLE : libellé visible au-dessus de chaque champ ----------
  for (const champ of champs) {
    if (champ.closest('.barre-haut')) continue;   // sélecteur de patient de la barre du haut : libellé « Patient » à gauche
    const cadre = boite(champ);
    const flottant = champ.querySelector('.mat-mdc-floating-label');
    if (flottant && visible(flottant)) {
      violations.push(`LIBELLE ${nommer(champ)} : libellé flottant dans le champ (il doit être au-dessus)`);
      continue;
    }
    const controle = champ.querySelector('input, mat-select, textarea, select');
    const id = controle?.id;
    const libelle = (champ.closest('app-champ')?.querySelector(':scope > label') ?? (id ? document.querySelector(`label[for="${CSS.escape(id)}"]`) : null)) as HTMLElement | null;
    if (!libelle || !visible(libelle) || libelle.getBoundingClientRect().bottom > cadre.top + 2) {
      const placeholder = controle?.getAttribute('placeholder');
      violations.push(`LIBELLE ${nommer(champ)} : pas de libellé visible au-dessus${placeholder ? ` (placeholder seul : « ${placeholder} »)` : ''}`);
    }
  }

  // ---------- DEFILEMENT horizontal ----------
  const doc = document.documentElement;
  if (doc.scrollWidth > doc.clientWidth + 1) {
    violations.push(`DEFILEMENT la page défile horizontalement (${doc.scrollWidth} px pour ${doc.clientWidth} px)`);
  }

  // ---------- DEBORDEMENT : un TEXTE dépasse de son conteneur ----------
  // On mesure chaque nœud de texte (pas les éléments internes de Material) : il ne doit pas dépasser le bloc qui le
  // contient, sauf s'il est volontairement coupé (overflow hidden/auto, troncature avec infobulle).
  const signales = new Set<Element>();
  const zones = [document.querySelector('main') ?? document.body, document.querySelector('app-panneau-assistant')].filter((z): z is Element => !!z);
  for (const contenu of zones) {
  const marcheur = document.createTreeWalker(contenu, NodeFilter.SHOW_TEXT);
  for (let n = marcheur.nextNode(); n; n = marcheur.nextNode()) {
    if (!(n.textContent ?? '').trim() || !n.parentElement || !visible(n.parentElement)) continue;
    if (n.parentElement.closest('svg, .cdk-overlay-container, .cdk-visually-hidden, .sc-masque')) continue;
    // conteneur de référence : le premier ancêtre non « inline » ; on s'arrête si un ancêtre coupe le contenu
    let conteneur: Element | null = n.parentElement;
    let coupe = false;
    while (conteneur && conteneur !== contenu) {
      const s = getComputedStyle(conteneur);
      if (s.overflowX !== 'visible' || s.textOverflow === 'ellipsis') { coupe = true; break; }
      if (s.display !== 'inline') break;
      conteneur = conteneur.parentElement;
    }
    if (coupe || !conteneur || signales.has(conteneur)) continue;
    const plage = document.createRange();
    plage.selectNodeContents(n);
    const rt = plage.getBoundingClientRect();
    const rc = conteneur.getBoundingClientRect();
    if (rt.width > 0 && (rt.right > rc.right + 1 || rt.left < rc.left - 1)) {
      signales.add(conteneur);
      violations.push(`DEBORDEMENT texte « ${(n.textContent ?? '').trim().slice(0, 40)} » dépasse ${nommer(conteneur)} de ${Math.round(Math.max(rt.right - rc.right, rc.left - rt.left))} px`);
    }
  }
  }  return [...new Set(violations)];
}

async function seConnecterA(page: Page, compte: CompteDemo): Promise<void> {
  await page.goto('/');
  await page.getByTestId('connexion').first().click();
  await page.locator('#username').fill(compte);
  await page.locator('#password').fill('demo');
  await page.locator('#kc-login').click();
  await expect(page.getByTestId('utilisateur')).toBeVisible({ timeout: 20_000 });
}

test.describe.configure({ mode: 'parallel' });

for (const [nomCompte, { compte, technique, ecrans }] of Object.entries(ECRANS)) {
  for (const largeur of LARGEURS) {
    test(`mise en page : ${nomCompte} à ${largeur} px`, async ({ browser }) => {
      test.setTimeout(180_000);
      const contexte = await browser.newContext({ viewport: { width: largeur, height: 900 }, locale: 'fr-FR', timezoneId: 'Africa/Tunis' });
      const page = await contexte.newPage();
      if (technique) {
        await page.addInitScript(() => localStorage.setItem('sahticonnect.modeTechnique', 'oui'));
      }
      if (compte) {
        await seConnecterA(page, compte);
      }
      const rapport: string[] = [];
      for (const ecran of ecrans) {
        await page.goto(ecran.url);
        await page.waitForLoadState('networkidle', { timeout: 5000 }).catch(() => undefined);
        await page.waitForTimeout(800);
        if (ecran.apres) {
          await ecran.apres(page);
          await page.waitForTimeout(800);
        }
        for (const v of await page.evaluate(controler)) {
          rapport.push(`[${nomCompte} ${largeur} px] ${ecran.nom} : ${v}`);
        }
      }
      await contexte.close();
      mkdirSync('test-results/mise-en-page', { recursive: true });
      writeFileSync(`test-results/mise-en-page/${nomCompte}-${largeur}.txt`, rapport.join('\n') + '\n');
      expect(rapport, `${rapport.length} violation(s) de mise en page :\n${rapport.join('\n')}`).toEqual([]);
    });
  }
}
