import { Component, computed, inject, input } from '@angular/core';
import { DatePipe, DecimalPipe } from '@angular/common';
import { MatIconModule } from '@angular/material/icon';
import { MatTooltipModule } from '@angular/material/tooltip';
import { Etape, Workflow } from '../api/orchestrateur';
import { ETAPES_WORKFLOW, LIBELLES_COMPENSATIONS, LIBELLES_ETAPES } from './libelles';
import { libelleNiveau } from './ui/badge-niveau';
import { ModeTechnique } from '../core/mode-technique.service';
import { COMPENSATIONS_CLAIRES, messageEtape } from '../core/langage-clair';

export interface CaseFrise {
  nom: string;
  libelle: string;
  /** OK, ECHEC, IGNOREE, EN_COURS (étape suivante d'un workflow en cours) ou A_VENIR. */
  statut: string;
  etape?: Etape;
  /** Message affiché : clair (construit ici) ou, en mode technique, celui du service. */
  message?: string;
}

/**
 * Frise VERTICALE des 5 étapes d'un workflow (heure, nœud, nom, statut, durée, message sur 2 lignes réservées :
 * la mise à jour en direct ne fait rien bouger) : dernière exécution de chaque étape
 * (une étape relancée apparaît avec son numéro de tentative). Saga d'escalade : l'étape ESCALADE d'un workflow
 * CRITIQUE s'insère avant l'intervention ; les compensations d'un workflow ELEVEE forment une seconde ligne,
 * dans l'ordre où elles ont été exécutées (l'inverse des étapes d'origine).
 * Hors mode technique : messages en langage clair, sans durée ni code ; en mode technique : messages des services.
 */
@Component({
  selector: 'app-frise-workflow',
  imports: [MatIconModule, MatTooltipModule, DatePipe, DecimalPipe],
  templateUrl: './frise-workflow.html',
  styleUrl: './frise-workflow.scss',
})
export class FriseWorkflow {
  readonly workflow = input.required<Workflow>();
  protected readonly mode = inject(ModeTechnique);

  readonly cases = computed<CaseFrise[]>(() => {
    const wf = this.workflow();
    const executions = (wf.etapes ?? []).filter((e) => e.type !== 'COMPENSATION');
    const noms: string[] = [...ETAPES_WORKFLOW];
    if (executions.some((e) => e.nom === 'ESCALADE')) {
      noms.splice(2, 0, 'ESCALADE');
    }
    let suivanteMarquee = false;
    const technique = this.mode.actif();
    const contexte = {
      ...wf,
      medecinInforme: executions.some((e) => e.nom === 'FICHE_PUBLIEE' && e.statut === 'OK'),
    };
    return noms.map((nom) => {
      // dernière exécution de l'étape (les relances ajoutent des étapes)
      const etape = [...executions].reverse().find((e) => e.nom === nom);
      let statut: string = etape?.statut ?? 'A_VENIR';
      if (!etape && wf.enCours && !suivanteMarquee) {
        statut = 'EN_COURS';
        suivanteMarquee = true;
      }
      let message = etape?.message ?? '';
      if (!technique && etape) {
        message = messageEtape(nom, etape.statut, contexte);
        const remplace = nom === 'ESCALADE' ? etape.message?.match(/WF-\d{4}-\d{6}/)?.[0] : undefined;
        if (remplace) {
          message = `L'aggravation a été prise en compte : la prise en charge ${remplace} a été annulée au profit de l'ambulance.`;
        }
      }
      return { nom, libelle: LIBELLES_ETAPES[nom], statut, etape, message };
    });
  });

  /** Compensations exécutées (saga), dans l'ordre d'exécution. */
  readonly compensations = computed<CaseFrise[]>(() => {
    const technique = this.mode.actif();
    return (this.workflow().etapes ?? [])
      .filter((e) => e.type === 'COMPENSATION')
      .map((e) => ({
        nom: e.nom,
        libelle: (technique ? LIBELLES_COMPENSATIONS[e.nom] : COMPENSATIONS_CLAIRES[e.nom]) ?? e.nom,
        statut: e.statut,
        etape: e,
        message: technique ? e.message : '',
      }));
  });

  protected readonly libelleStatut = libelleNiveau;
}
