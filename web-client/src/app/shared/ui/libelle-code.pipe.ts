import { Pipe, PipeTransform } from '@angular/core';
import { libelleCode } from '../libelles-codes';

/** Code d'un contrat → libellé français : {{ 'INTERVENTION_DECLENCHEE' | libelleCode }} → « Intervention déclenchée ». */
@Pipe({ name: 'libelleCode' })
export class LibelleCodePipe implements PipeTransform {
  transform(code: string | null | undefined): string {
    return libelleCode(code);
  }
}
