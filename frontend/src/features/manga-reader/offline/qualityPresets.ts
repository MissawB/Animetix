// frontend/src/features/manga-reader/offline/qualityPresets.ts

export type QualityPreset = 'original' | 'balanced' | 'compact';

export interface PresetDefinition {
  /** `null` = aucune transformation : le blob est stocké tel quel. */
  recipe: { maxWidth: number; quality: number } | null;
  label: string;
  hint: string;
}

/** Les valeurs viennent de mesures sur des pages réelles, pas d'une intuition :
 *  ré-encoder sans redimensionner ne rend que 12 %, alors qu'un plafond à
 *  1200 px rend 65 %. Le levier est la RÉSOLUTION, pas la compression. */
export const QUALITY_PRESETS: Record<QualityPreset, PresetDefinition> = {
  original: {
    recipe: null,
    label: 'Originale',
    hint: 'Aucune transformation. Les pages sont stockées telles que la source les sert.',
  },
  balanced: {
    recipe: { maxWidth: 1600, quality: 0.75 },
    label: 'Équilibrée',
    // « Jusqu'à » et non « Environ » : le plafond de 1600 px ne se déclenche
    // pas sur une bande verticale de 1442 px de large, où le gain retombe à
    // ~12 %. Le 35 % mesuré est un agrégat qui incluait des pages plus larges ;
    // l'annoncer comme une moyenne mentirait sur le corpus le plus lourd.
    hint: "Jusqu'à 35 % d'espace en moins, sans différence visible à la lecture.",
  },
  compact: {
    recipe: { maxWidth: 1200, quality: 0.6 },
    label: 'Compacte',
    hint: "Environ 65 % d'espace en moins. Léger adoucissement visible en zoomant.",
  },
};

export const PRESET_ORDER: QualityPreset[] = ['original', 'balanced', 'compact'];

/** Volontairement écrit avec `includes` et non `in` : `'toString' in
 *  QUALITY_PRESETS` est vrai par héritage de prototype, ce qui laisserait
 *  passer une valeur qui n'est pas un preset. */
export const isQualityPreset = (value: unknown): value is QualityPreset =>
  typeof value === 'string' && (PRESET_ORDER as string[]).includes(value);
