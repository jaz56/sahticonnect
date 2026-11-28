import { Injectable, inject } from '@angular/core';
import { Title } from '@angular/platform-browser';
import { RouterStateSnapshot, TitleStrategy } from '@angular/router';

/** Titre d'onglet de chaque page : « Fiche patient · SahtiConnect » (route sans titre : « SahtiConnect »). */
@Injectable({ providedIn: 'root' })
export class TitreSahti extends TitleStrategy {
  private readonly titre = inject(Title);

  override updateTitle(etat: RouterStateSnapshot): void {
    const page = this.buildTitle(etat);
    this.titre.setTitle(page ? `${page} · SahtiConnect` : 'SahtiConnect');
  }
}
