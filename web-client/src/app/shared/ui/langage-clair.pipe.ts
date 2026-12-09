import { Pipe, PipeTransform } from '@angular/core';
import { langageClair } from '../../core/langage-clair';

/** Texte libre d'un service → langage clair : {{ alerte.message | clair }} (« Alerte ELEVEE » → « Alerte élevée »). */
@Pipe({ name: 'clair' })
export class LangageClairPipe implements PipeTransform {
  transform(texte: string | null | undefined): string {
    return langageClair(texte);
  }
}
