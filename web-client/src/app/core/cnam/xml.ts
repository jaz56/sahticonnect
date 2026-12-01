import { ActeCote, LettreCle } from './cnam.types';

/** Indente un document XML pour l'affichage (onglet « XML » de l'écran CNAM). */
export function formaterXml(xml: string): string {
  if (!xml) {
    return '';
  }
  let niveau = 0;
  return xml
    .replace(/>\s*</g, '><')
    .replace(/></g, '>\n<')
    .split('\n')
    .map((ligne) => {
      if (/^<\/[^>]+>$/.test(ligne)) {
        niveau = Math.max(niveau - 1, 0);
      }
      const indentee = '  '.repeat(niveau) + ligne;
      // ouvrante non auto-fermante, sans fermante sur la même ligne, et pas une déclaration <?xml ?>
      if (/^<[^/?!][^>]*[^/]>$/.test(ligne) || /^<[^/?!>]>$/.test(ligne)) {
        niveau++;
      }
      return indentee;
    })
    .join('\n');
}

function echapper(texte: string): string {
  return texte.replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;').replace(/"/g, '&quot;');
}

/**
 * Coloration syntaxique légère d'un XML déjà indenté, pour [innerHTML] : balises en accent (classe xml-balise),
 * valeurs d'attributs à part (xml-attribut), texte en encre. Tout le contenu est échappé AVANT : aucune balise HTML
 * venue de la réponse n'est interprétée.
 */
export function colorerXml(xml: string): string {
  return xml
    .split(/(<[^>]+>)/)
    .map((morceau) => {
      if (!morceau.startsWith('<')) {
        return echapper(morceau);
      }
      const balise = echapper(morceau).replace(/(&quot;[^&]*?&quot;)/g, '<span class="xml-attribut">$1</span>');
      return `<span class="xml-balise">${balise}</span>`;
    })
    .join('');
}

/** Lit des actes saisis comme « CS 1 + K 10 » (ou séparés par des virgules). */
export function lireActes(saisie: string): ActeCote[] {
  return saisie
    .split(/[+,;]/)
    .map((morceau) => morceau.trim().split(/\s+/))
    .filter((parties) => parties.length >= 2 && parties[0])
    .map(([lettre, coefficient]) => ({
      lettreCle: lettre.toUpperCase() as LettreCle,
      coefficient: Number(coefficient.replace(',', '.')),
    }));
}
