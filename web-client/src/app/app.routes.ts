import { inject, isDevMode } from '@angular/core';
import { Router, Routes } from '@angular/router';
import { ModeTechnique } from './core/mode-technique.service';
import { roleGuard } from './core/auth/role.guard';

/**
 * Un écran = un composant standalone chargé à la demande (lazy loading). Chaque groupe d'écrans est gardé par les
 * rôles du jeton (mêmes règles que la gateway : PATIENT, MEDECIN, ADMIN pour le portail ; MEDECIN, ADMIN pour
 * GraphQL ; ADMIN pour l'orchestrateur et la CNAM).
 */
export const routes: Routes = [
  { path: '', title: 'Accueil', loadComponent: () => import('./pages/accueil/accueil') },

  // Patient (REST, portail-patient via la gateway)
  { path: 'patient/profil', title: 'Mon profil', canActivate: [roleGuard('PATIENT', 'MEDECIN', 'ADMIN')], loadComponent: () => import('./pages/patient/profil/profil') },
  { path: 'patient/prendre-rdv', title: 'Prendre RDV', canActivate: [roleGuard('PATIENT', 'MEDECIN', 'ADMIN')], loadComponent: () => import('./pages/patient/prise-rdv/prise-rdv') },
  { path: 'patient/rdv', title: 'Mes RDV', canActivate: [roleGuard('PATIENT', 'MEDECIN', 'ADMIN')], loadComponent: () => import('./pages/patient/mes-rdv/mes-rdv') },
  { path: 'patient/ordonnances', title: 'Ordonnances', canActivate: [roleGuard('PATIENT', 'MEDECIN', 'ADMIN')], loadComponent: () => import('./pages/patient/ordonnances/ordonnances') },
  { path: 'patient/ambulance', title: 'Suivi ambulance', canActivate: [roleGuard('PATIENT', 'MEDECIN', 'ADMIN')], loadComponent: () => import('./pages/patient/ambulance/ambulance') },

  // Médecin (GraphQL, dashboard-medical via la gateway)
  { path: 'medecin/tableau-de-bord', title: 'Tableau de bord', canActivate: [roleGuard('MEDECIN', 'ADMIN')], loadComponent: () => import('./pages/medecin/tableau-de-bord/tableau-de-bord') },
  { path: 'medecin/patients/:id', title: 'Fiche patient', canActivate: [roleGuard('MEDECIN', 'ADMIN')], loadComponent: () => import('./pages/medecin/fiche-patient/fiche-patient') },
  { path: 'medecin/alertes', title: 'Alertes en direct', canActivate: [roleGuard('MEDECIN', 'ADMIN')], loadComponent: () => import('./pages/medecin/alertes-direct/alertes-direct') },

  // Admin (REST + SSE orchestrateur, SOAP CNAM)
  { path: 'admin/workflows', title: 'Prises en charge', canActivate: [roleGuard('ADMIN')], loadComponent: () => import('./pages/admin/workflows/workflows') },
  { path: 'admin/cnam', title: 'Droits et facturation CNAM', canActivate: [roleGuard('ADMIN')], loadComponent: () => import('./pages/admin/cnam/cnam') },

  // Mode technique (menu de l'utilisateur) : schéma d'architecture et état technique des services
  {
    path: 'architecture', title: 'Architecture',
    canActivate: [roleGuard('PATIENT', 'MEDECIN', 'ADMIN'), () => inject(ModeTechnique).actif() || inject(Router).createUrlTree(['/'])],
    loadComponent: () => import('./pages/architecture/architecture'),
  },

  { path: 'acces-refuse', title: 'Accès refusé', loadComponent: () => import('./pages/acces-refuse/acces-refuse') },

  // Système de design (tokens, composants) : en développement seulement (ng serve), absent du build de production
  { path: 'design', title: 'Système de design', canMatch: [() => isDevMode()], loadComponent: () => import('./pages/design/design') },

  { path: '**', redirectTo: '' },
];
