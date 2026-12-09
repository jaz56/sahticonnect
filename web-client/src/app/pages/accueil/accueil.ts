import { Component, inject } from '@angular/core';
import { Authentification } from '../../core/auth/authentification.service';
import { AccueilPublic } from './accueil-public';
import { AccueilPatient } from './accueil-patient';
import { AccueilMedecin } from './accueil-medecin';
import { AccueilAdmin } from './accueil-admin';

/**
 * Accueil : page de présentation pour un visiteur, sinon l'accueil de son rôle (le plus large l'emporte :
 * administrateur, puis médecin, puis patient). L'architecture technique est dans la page « Architecture ».
 */
@Component({
  selector: 'app-accueil',
  imports: [AccueilPublic, AccueilPatient, AccueilMedecin, AccueilAdmin],
  template: `
    @if (auth.connecte() === false) {
      <app-accueil-public />
    } @else if (auth.utilisateur()) {
      @if (auth.aUnRole('ADMIN')) {
        <app-accueil-admin />
      } @else if (auth.aUnRole('MEDECIN')) {
        <app-accueil-medecin />
      } @else {
        <app-accueil-patient />
      }
    }
  `,
})
export default class Accueil {
  protected readonly auth = inject(Authentification);
}
