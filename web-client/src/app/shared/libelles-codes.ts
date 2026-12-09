/**
 * Libellés français de TOUS les codes affichés (niveaux, statuts, états de workflow, étapes, missions, feuilles…).
 * Une seule table pour toute l'application : badge-niveau, pipe libelleCode, filtres, frise.
 * Un code absent de la table s'affiche tel quel.
 */
export const LIBELLES_CODES: Record<string, string> = {
  // niveaux de gravité et de risque
  CRITIQUE: 'Critique',
  ELEVEE: 'Élevée',
  ELEVE: 'Élevé',
  MODERE: 'Modéré',
  FAIBLE: 'Faible',
  NORMAL: 'Normal',
  // alertes
  NOUVELLE: 'Nouvelle',
  PRISE_EN_CHARGE: 'Prise en charge',
  RESOLUE: 'Résolue',
  // workflows et étapes
  ALERTE_RECUE: 'Alerte reçue',
  DROITS_VERIFIES: 'Droits vérifiés',
  ESCALADE: 'Aggravation prise en compte',
  INTERVENTION_DECLENCHEE: 'Intervention déclenchée',
  FICHE_PUBLIEE: 'Médecin informé',
  FACTUREE: 'Facturée',
  ECHEC: 'Échec',
  COMPENSE: 'Compensée',
  OK: 'Réussie',
  IGNOREE: 'Ignorée',
  EN_COURS: 'En cours',
  A_VENIR: 'À venir',
  EXECUTION: 'Exécution',
  COMPENSATION: 'Compensation',
  // facturation
  EN_ATTENTE: 'En attente',
  A_REGULARISER: 'À régulariser',
  ANNULEE: 'Annulée',
  // rendez-vous, feuilles de soins
  CONFIRME: 'Confirmé',
  ANNULE: 'Annulé',
  TERMINE: 'Terminé',
  CERTIFIEE: 'Certifiée',
  EMISE: 'Émise',
  // missions d'ambulance
  DEMANDEE: 'Demandée',
  DEPECHEE: 'Dépêchée',
  SUR_PLACE: 'Sur place',
  TRANSPORT: 'En transport',
  TERMINEE: 'Terminée',
  // interventions, consultations
  AMBULANCE: 'Ambulance',
  RDV_URGENCE: "RDV d'urgence",
  VISITE_DOMICILE: 'Visite à domicile',
  TELECONSULTATION: 'Téléconsultation',
  CONSULTATION: 'Consultation',
  SUIVI: 'Suivi',
  URGENCE: 'Urgence',
  // filières CNAM
  PUBLIQUE: 'Filière publique',
  PRIVEE: 'Filière privée',
  REMBOURSEMENT: 'Remboursement',
};

export function libelleCode(code: string | null | undefined): string {
  return code ? (LIBELLES_CODES[code] ?? code) : '—';
}
