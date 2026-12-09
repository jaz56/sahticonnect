import { Injectable, signal } from '@angular/core';

/** Clé du navigateur (localStorage) où le choix est mémorisé. */
export const CLE_MODE_TECHNIQUE = 'sahticonnect.modeTechnique';

/**
 * « Mode technique » : désactivé par défaut, l'interface ne parle qu'en langage clair (aucun protocole, service, URL
 * ou code interne). Activé (menu de l'utilisateur), elle montre en plus les informations techniques pour la
 * démonstration : protocoles et appels réels sous les titres, échanges XML de la CNAM, codes et messages bruts des
 * étapes, ligne « via … » et mode de l'assistant, page « Architecture ».
 * Le choix est mémorisé dans le navigateur (il ne dépend pas du compte).
 */
@Injectable({ providedIn: 'root' })
export class ModeTechnique {
  readonly actif = signal(lire());

  definir(actif: boolean): void {
    this.actif.set(actif);
    try {
      localStorage.setItem(CLE_MODE_TECHNIQUE, actif ? 'oui' : 'non');
    } catch {
      // stockage indisponible (navigation privée stricte) : le choix vaut pour la session seulement
    }
  }

  basculer(): void {
    this.definir(!this.actif());
  }
}

function lire(): boolean {
  try {
    return localStorage.getItem(CLE_MODE_TECHNIQUE) === 'oui';
  } catch {
    return false;
  }
}
