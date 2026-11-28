// Génère les icônes de l'application à partir de public/favicon.svg (source unique) :
//   icon-32.png, icon-192.png, icon-512.png, apple-touch-icon.png (180, plein cadre, sans transparence), favicon.ico
// Rendu par le Chromium de Playwright (déjà installé pour les tests) : aucune dépendance de plus.
//   node scripts/generer-icones.mjs
import { chromium } from '@playwright/test';
import { readFileSync, writeFileSync } from 'node:fs';

const svg = readFileSync('public/favicon.svg', 'utf8');
// apple-touch-icon : iOS arrondit lui-même les coins, l'icône doit remplir le carré
const svgPleinCadre = svg.replace('rx="6"', 'rx="0"');

const navigateur = await chromium.launch();
const page = await navigateur.newPage();

async function rendre(source, taille) {
  await page.setViewportSize({ width: taille, height: taille });
  await page.setContent(`<html><body style="margin:0;background:transparent">${source.replace('<svg ', `<svg width="${taille}" height="${taille}" `)}</body></html>`);
  return page.screenshot({ omitBackground: true, clip: { x: 0, y: 0, width: taille, height: taille } });
}

const png32 = await rendre(svg, 32);
writeFileSync('public/icon-32.png', png32);
writeFileSync('public/icon-192.png', await rendre(svg, 192));
writeFileSync('public/icon-512.png', await rendre(svg, 512));
writeFileSync('public/apple-touch-icon.png', await rendre(svgPleinCadre, 180));
await navigateur.close();

// favicon.ico : conteneur ICO avec une image PNG de 32 × 32 (format accepté par tous les navigateurs actuels)
const entete = Buffer.alloc(6);
entete.writeUInt16LE(0, 0); // réservé
entete.writeUInt16LE(1, 2); // type : icône
entete.writeUInt16LE(1, 4); // nombre d'images
const entree = Buffer.alloc(16);
entree.writeUInt8(32, 0);   // largeur
entree.writeUInt8(32, 1);   // hauteur
entree.writeUInt8(0, 2);    // palette
entree.writeUInt8(0, 3);    // réservé
entree.writeUInt16LE(1, 4); // plans
entree.writeUInt16LE(32, 6); // bits par pixel
entree.writeUInt32LE(png32.length, 8);
entree.writeUInt32LE(6 + 16, 12);
writeFileSync('public/favicon.ico', Buffer.concat([entete, entree, png32]));
console.log('icônes générées dans public/');
