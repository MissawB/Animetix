// frontend/src/features/manga-reader/offline/QualitySelector.tsx
import React from 'react';
import { PRESET_ORDER, QUALITY_PRESETS } from './qualityPresets';
import { useDownloadQualityStore } from './useDownloadQualityStore';

/** Le réglage vit sous le chiffre d'espace disque, et pas dans un menu de
 *  réglages : le défaut étant « Originale », personne ne le trouvera s'il
 *  n'est pas là où on regarde quand on s'inquiète de la place. */
export const QualitySelector: React.FC = () => {
  const quality = useDownloadQualityStore((state) => state.quality);
  const setQuality = useDownloadQualityStore((state) => state.setQuality);

  return (
    <section className="bg-surface-text/5 border border-surface-text/5 backdrop-blur-xl p-6 rounded-3xl mb-8">
      <p className="text-[10px] font-black uppercase tracking-wider text-surface-muted mb-3">
        Qualité des téléchargements
      </p>

      <div role="group" aria-label="Qualité des téléchargements" className="flex flex-wrap gap-2">
        {PRESET_ORDER.map((preset) => {
          const isCurrent = preset === quality;
          return (
            <button
              key={preset}
              type="button"
              aria-pressed={isCurrent}
              onClick={() => setQuality(preset)}
              className={`rounded-xl px-4 py-2 text-sm font-black uppercase italic transition-colors ${
                isCurrent
                  ? 'border border-cyan-400/50 bg-cyan-500/20 text-cyan-300'
                  : 'border border-surface-text/10 text-surface-muted hover:border-surface-text/30 hover:text-surface-text/80'
              }`}
            >
              {QUALITY_PRESETS[preset].label}
            </button>
          );
        })}
      </div>

      <p className="mt-3 text-xs text-surface-muted">{QUALITY_PRESETS[quality].hint}</p>
      {/* Même opacité que la ligne au-dessus : c'est la seule phrase qui
          empêche d'attendre que la bibliothèque rétrécisse toute seule, elle
          doit rester lisible et pas se lire comme une mention légale. */}
      <p className="mt-1 text-xs italic text-surface-muted">
        S&apos;applique aux prochains téléchargements. Les chapitres déjà stockés ne changent pas.
      </p>
    </section>
  );
};
