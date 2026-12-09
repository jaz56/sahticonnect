import { LIBELLES_CODES } from '../shared/libelles-codes';

/**
 * Langage clair : ce que voit un utilisateur hors « mode technique ». Aucun protocole, nom de service, URL, code
 * interne ou nom d'exception : les textes venus des services sont reformulés ici, en un seul endroit.
 */

/** Service technique → ce qu'il représente pour l'utilisateur. */
export const SERVICES_CLAIRS: Record<string, string> = {
  'portail-patient': 'le service des rendez-vous',
  'dashboard-medical': 'le dossier médical',
  'dossier-cnam': 'le service de la CNAM',
  telemetrie: 'le suivi des capteurs',
  orchestrateur: 'le service des prises en charge',
  'api-gateway': "le point d'accès de la plateforme",
  gateway: "le point d'accès de la plateforme",
  assistant: "l'assistant",
  keycloak: 'le service de connexion',
};

export function serviceClair(service: string | null | undefined): string {
  return (service && SERVICES_CLAIRS[service]) || 'un service de la plateforme';
}

/** Première lettre en majuscule (« le service des rendez-vous » → « Le service des rendez-vous »). */
export function majuscule(texte: string): string {
  return texte.charAt(0).toUpperCase() + texte.slice(1);
}

const CODE = /\b[A-Z][A-Z0-9]*(?:_[A-Z0-9]+)+\b|\b(?:CRITIQUE|ELEVEE|ELEVE|MODERE|FAIBLE|NORMAL|NOUVELLE|RESOLUE|ECHEC|FACTUREE|COMPENSE|CONFIRME|ANNULE|ANNULEE|TERMINE|TERMINEE|DEMANDEE|DEPECHEE|TRANSPORT|CERTIFIEE|EMISE|AMBULANCE|PUBLIQUE|PRIVEE)\b/g;
const SERVICE = /\b(portail-patient|dashboard-medical|dossier-cnam|api-gateway|telemetrie|orchestrateur)\b/g;

/**
 * Texte libre d'un service (message d'alerte, description d'intervention, motif…) → langage clair :
 * codes remplacés par leur libellé (« Alerte ELEVEE » → « Alerte élevée »), noms de services remplacés,
 * exceptions Java et préfixes techniques retirés. Les identifiants (PAT-0001, RDV-2026-000001…) sont conservés.
 */
export function langageClair(texte: string | null | undefined): string {
  if (!texte) {
    return '';
  }
  return texte
    .replace(/\s*:?\s*\b(?:[a-z]\w*\.)*[A-Za-z]+(?:Exception|Error)\b\s*:?/g, ' : ')
    .replace(SERVICE, (s) => SERVICES_CLAIRS[s])
    .replace(CODE, (c) => (LIBELLES_CODES[c] ?? c.replace(/_/g, ' ')).toLowerCase())
    .replace(/\bNON\b/g, 'non')
    .replace(/\s*:\s*:\s*/g, ' : ')
    .replace(/\s{2,}/g, ' ')
    .replace(/\s+([,.)])/g, '$1')
    .trim()
    .replace(/^(\p{Ll})/u, (l) => l.toUpperCase());
}

/** Les informations d'un workflow utiles pour formuler ses étapes. */
export interface ContexteEtapes {
  niveau?: string | null;
  typeIntervention?: string | null;
  referenceExterne?: string | null;
  couvert?: boolean | null;
  tauxRemboursement?: number | null;
  numeroFeuilleSoins?: string | null;
  montantTotal?: number | null;
  /** Fiche publiée : le médecin a été prévenu. */
  medecinInforme?: boolean;
  compensePar?: string | null;
}

const INTERVENTIONS: Record<string, string> = {
  AMBULANCE: 'Ambulance envoyée',
  RDV_URGENCE: "Rendez-vous d'urgence fixé",
  TELECONSULTATION: 'Téléconsultation organisée',
  VISITE_DOMICILE: 'Visite à domicile organisée',
};

/**
 * Message clair d'une étape d'une prise en charge, construit à partir de son nom, de son statut et du workflow
 * (jamais du message technique du service, réservé au mode technique).
 */
export function messageEtape(nom: string, statut: string, wf: ContexteEtapes): string {
  const ambulance = wf.typeIntervention === 'AMBULANCE' || (!wf.typeIntervention && wf.niveau === 'CRITIQUE');
  const ref = wf.referenceExterne ? ` (${wf.referenceExterne})` : '';
  if (statut === 'IGNOREE') {
    return nom === 'FACTUREE' ? "Rien à facturer : l'intervention n'a pas eu lieu." : 'Étape sans objet pour cette alerte.';
  }
  if (statut === 'ECHEC') {
    switch (nom) {
      case 'ALERTE_RECUE':
        return "L'alerte n'a pas pu être enregistrée dans le dossier médical pour le moment.";
      case 'DROITS_VERIFIES':
        return 'Le service de la CNAM est momentanément indisponible : la couverture sera vérifiée plus tard, '
          + 'la prise en charge continue.';
      case 'INTERVENTION_DECLENCHEE':
        return `${ambulance ? 'Le service des ambulances' : 'Le service des rendez-vous'} est momentanément indisponible. `
          + "L'intervention n'a pas été déclenchée" + (wf.medecinInforme === false ? '.' : ', le médecin a été prévenu.');
      case 'FICHE_PUBLIEE':
        return "Le médecin n'a pas pu être informé pour le moment.";
      case 'FACTUREE':
        return "La feuille de soins n'a pas pu être émise pour le moment.";
      default:
        return "Cette étape n'a pas abouti. La prise en charge peut être relancée.";
    }
  }
  if (statut !== 'OK') {
    return '';
  }
  switch (nom) {
    case 'ALERTE_RECUE':
      return "Alerte enregistrée dans le dossier du patient.";
    case 'DROITS_VERIFIES':
      if (wf.couvert === true) {
        return `Patient couvert par la CNAM${wf.tauxRemboursement != null ? ` (remboursement ${wf.tauxRemboursement} %)` : ''}.`;
      }
      if (wf.couvert === false) {
        return "Patient non couvert : l'intervention a lieu quand même, la facturation sera régularisée.";
      }
      return 'Droits vérifiés.';
    case 'INTERVENTION_DECLENCHEE':
      return `${INTERVENTIONS[wf.typeIntervention ?? ''] ?? 'Intervention déclenchée'}${ref}.`;
    case 'FICHE_PUBLIEE':
      return 'Le médecin a été informé dans son tableau de bord.';
    case 'FACTUREE':
      return wf.numeroFeuilleSoins ? `Feuille de soins ${wf.numeroFeuilleSoins} émise.` : 'Feuille de soins émise.';
    case 'ESCALADE':
      return "L'aggravation a été prise en compte : la prise en charge précédente du patient a été annulée au profit de l'ambulance.";
    default:
      return 'Étape réussie.';
  }
}

/** Ce que défait chaque compensation, en langage clair. */
export const COMPENSATIONS_CLAIRES: Record<string, string> = {
  FACTUREE: 'Feuille de soins annulée',
  FICHE_PUBLIEE: 'Fiche du médecin mise à jour, alerte clôturée',
  INTERVENTION_DECLENCHEE: "Rendez-vous d'urgence annulé",
};

/** Erreur d'un service (schéma Erreur) → phrase pour l'utilisateur, sans code ni nom de service. */
export function messageErreurClair(erreur: { statut: number; code: string; message: string; service?: string }): string {
  if (erreur.statut === 0) {
    return 'La plateforme ne répond pas. Vérifiez votre connexion et réessayez.';
  }
  if (erreur.code === 'SERVICE_INDISPONIBLE' || erreur.statut === 503 || erreur.statut === 504) {
    return `${majuscule(serviceClair(erreur.service))} est momentanément indisponible. Réessayez dans quelques instants.`;
  }
  if (erreur.statut === 401) {
    return 'Votre session a expiré. Reconnectez-vous.';
  }
  if (erreur.statut === 403) {
    return "Vous n'avez pas accès à cette action avec votre compte.";
  }
  if (erreur.statut >= 500) {
    return 'Une erreur inattendue est survenue. Réessayez dans quelques instants.';
  }
  return langageClair(erreur.message) || 'La demande n\'a pas pu aboutir.';
}
