import { Component, inject } from '@angular/core';
import { MatButtonModule } from '@angular/material/button';
import { MatIconModule } from '@angular/material/icon';
import { Authentification } from '../../core/auth/authentification.service';

/**
 * Accueil public (visiteur non connecté) : présentation de la plateforme en langage clair, comme une page d'accueil
 * de service de santé. Aucun chiffre, témoignage ou logo inventé ; l'architecture et l'état des services n'y figurent
 * pas (page « Architecture », mode technique).
 */
@Component({
  selector: 'app-accueil-public',
  imports: [MatButtonModule, MatIconModule],
  templateUrl: './accueil-public.html',
  styleUrl: './accueil-public.scss',
})
export class AccueilPublic {
  protected readonly auth = inject(Authentification);

  protected allerA(id: string): void {
    document.getElementById(id)?.scrollIntoView({ behavior: 'smooth', block: 'start' });
  }
}
