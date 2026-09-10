import { describe, it, expect } from 'vitest';
import { imageDataUrl } from '../imageDataUrl';

/**
 * Trois appels du frontend construisaient `data:image/png;base64,${...}` en
 * dur (`translatePage.ts`, `MangaLabPage.tsx` deux fois), alors que TOUS les
 * producteurs backend mesurés enregistrent en **JPEG** —
 * `image_gen_mixin.py` fait `image.save(buffered, format="JPEG")` sur ses
 * trois chemins.
 *
 * Ça s'affiche quand même : les navigateurs reniflent le contenu. Mais le type
 * déclaré est faux, et il sert ailleurs — un « enregistrer l'image sous »
 * produit un fichier `.png` contenant du JPEG, et tout consommateur qui fait
 * confiance à l'en-tête est induit en erreur.
 *
 * Les signatures sont lues sur le base64 lui-même : les premiers caractères
 * encodent les premiers octets, donc aucun décodage n'est nécessaire.
 */
describe('imageDataUrl', () => {
  it('reconnaît le JPEG, ce que la production rend réellement', () => {
    // FF D8 FF -> '/9j/'
    expect(imageDataUrl('/9j/4AAQSkZJRg==')).toBe('data:image/jpeg;base64,/9j/4AAQSkZJRg==');
  });

  it('reconnaît le PNG', () => {
    // 89 50 4E 47 -> 'iVBORw0KGgo'
    expect(imageDataUrl('iVBORw0KGgoAAAA')).toBe('data:image/png;base64,iVBORw0KGgoAAAA');
  });

  it('reconnaît le WebP et le GIF', () => {
    expect(imageDataUrl('UklGRiIAAABXRUJQ')).toContain('image/webp');
    expect(imageDataUrl('R0lGODlhAQABAAAA')).toContain('image/gif');
  });

  it('laisse intacte une data URL déjà complète', () => {
    // Certains adaptateurs rendent déjà `data:image/jpeg;base64,...`. La
    // repréfixer produirait `data:image/png;base64,data:image/jpeg;...`,
    // exactement le défaut corrigé côté backend le 2026-09-08.
    const deja = 'data:image/jpeg;base64,/9j/4AAQ';
    expect(imageDataUrl(deja)).toBe(deja);
  });

  it('retombe sur le JPEG pour une signature inconnue, et pas sur le PNG', () => {
    // Garde de DIRECTION : sans lui, un défaut à `image/png` satisferait les
    // tests PNG ci-dessus tout en reproduisant le bug d'origine sur le seul
    // format que la production produit vraiment.
    expect(imageDataUrl('QUJDREVG')).toBe('data:image/jpeg;base64,QUJDREVG');
  });

  it('rend une chaîne vide pour une entrée vide', () => {
    // Un `data:image/jpeg;base64,` sans charge utile serait une image cassée
    // affichée comme si elle était valide.
    expect(imageDataUrl('')).toBe('');
  });
});
