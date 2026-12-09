import { Component, inject, input } from '@angular/core';
import { ModeTechnique } from '../../core/mode-technique.service';
import { MatTooltipModule } from '@angular/material/tooltip';

/**
 * Ligne technique sous le titre d'une page : étiquettes de protocole (REST, GraphQL, SOAP, SSE…) puis l'appel réel,
 * en monospace, sur UNE ligne (tronqué avec infobulle s'il est trop long). Même rendu sur tous les écrans.
 * Affichée SEULEMENT en mode technique (menu de l'utilisateur) : sinon, rien n'est rendu.
 */
@Component({
  selector: 'app-ligne-technique',
  imports: [MatTooltipModule],
  template: `
    @if (mode.actif()) {
    <p class="ligne" data-testid="ligne-technique">
      @for (p of protocoles(); track p) { <span class="sc-etiquette">{{ p }}</span> }
      <code class="appel sc-tronque" tabindex="0" [matTooltip]="appel()" matTooltipShowDelay="300"
            [attr.aria-label]="'Appel : ' + appel()">{{ appel() }}</code>
    </p>
    }
  `,
  styles: `
    :host { display: block; min-width: 0; }
    .ligne { display: flex; align-items: center; gap: var(--sc-e-8); margin: 0; min-width: 0; }
    .sc-etiquette { flex: none; }
    .appel {
      flex: 1 1 auto;
      font-family: var(--sc-police-mono);
      font-size: var(--sc-t-12);
      line-height: var(--sc-lh-12);
      color: var(--sc-encre-secondaire);
    }
  `,
})
export class LigneTechnique {
  protected readonly mode = inject(ModeTechnique);
  readonly protocoles = input<string[]>([]);
  readonly appel = input.required<string>();
}
