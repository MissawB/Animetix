import React, { useState, useEffect } from 'react';
import { useTranslation } from 'react-i18next';
import { useReaderStore, type ImageWidth, type ReaderMode } from '../stores/useReaderStore';
import { WebtoonMode } from './modes/WebtoonMode';
import { TraditionalMode } from './modes/TraditionalMode';
import { TranslateMode } from './modes/TranslateMode';
import { Layout, Scroll, Sparkles, Settings as SettingsIcon, X } from 'lucide-react';

export const MangaReader: React.FC = () => {
  const { t } = useTranslation();
  const {
    mode,
    setMode,
    readingDirection,
    setReadingDirection,
    pageLayout,
    setPageLayout,
    splitWidePages,
    setSplitWidePages,
    imageWidth,
    setImageWidth,
    gapSize,
    setGapSize,
    brightness,
    setBrightness,
  } = useReaderStore();

  const [showSettings, setShowSettings] = useState(false);

  // Keyboard navigation shortcuts
  useEffect(() => {
    const handleKeyDown = (e: KeyboardEvent) => {
      // Escape closes settings panel
      if (e.key === 'Escape') {
        setShowSettings(false);
      }

      // Traditional / Translate modes arrow keys navigation
      if (mode !== 'webtoon') {
        const state = useReaderStore.getState();
        if (state.pages.length === 0) return;

        if (e.key === 'ArrowRight') {
          if (state.readingDirection === 'rtl') {
            state.goToPrevPage();
          } else {
            state.goToNextPage();
          }
        } else if (e.key === 'ArrowLeft') {
          if (state.readingDirection === 'rtl') {
            state.goToNextPage();
          } else {
            state.goToPrevPage();
          }
        }
      }
    };

    window.addEventListener('keydown', handleKeyDown);
    return () => window.removeEventListener('keydown', handleKeyDown);
  }, [mode]);

  const renderMode = () => {
    switch (mode) {
      case 'webtoon':
        return <WebtoonMode />;
      case 'traditional':
        return <TraditionalMode />;
      case 'translate':
        return <TranslateMode />;
      default:
        return null;
    }
  };

  const modeIcons = {
    webtoon: <Scroll className="w-4 h-4" />,
    traditional: <Layout className="w-4 h-4" />,
    translate: <Sparkles className="w-4 h-4" />,
  };

  // Les libelles sont traduits, l'identifiant de mode ne l'est jamais : `m`
  // sert de cle de store et de valeur de `setMode`, il ne doit pas atteindre
  // l'ecran. Le selecteur rendait `{m}` tel quel, donc « webtoon »,
  // « traditional » et « translate » s'affichaient bruts dans les deux langues.
  const modeLabels: Record<ReaderMode, string> = {
    webtoon: t('reader.mode_webtoon', 'Webtoon'),
    traditional: t('reader.mode_traditional', 'Traditionnel'),
    translate: t('reader.mode_translate', 'Traduction'),
  };

  return (
    <div className="w-full h-full flex flex-col relative">
      <div className="flex justify-center items-center gap-4 mb-12 relative">
        {/* Fond navy fixe : il ne suit pas le thème, donc les tokens de ses
            boutons doivent lire l'édition de nuit. */}
        <div
          data-bs-theme="dark"
          className="bg-navy-900/80 backdrop-blur-md p-1.5 rounded-2xl flex gap-1 border border-surface-text/10"
        >
          {(['traditional', 'webtoon', 'translate'] as const).map((m) => (
            <button
              key={m}
              onClick={() => setMode(m)}
              className={`px-6 py-2.5 rounded-xl flex items-center gap-2 text-xs font-black uppercase tracking-widest transition-all ${
                mode === m
                  ? /* Revue finale (Finding 2) : bg-anime-accent (l'ambre --color-accent)
                       n'est PAS redéfini en édition de nuit — sous le conteneur déclaré
                       ci-dessus, text-surface-text lisait quand même l'encre de nuit,
                       forcée, sur cet ambre : 10.56:1 -> 1.53:1 (mesuré). text-on-accent
                       est le jeton pensé pour une surface accent pleine : 11.29:1 ici. */
                    'bg-anime-accent text-on-accent shadow-lg'
                  : 'text-surface-muted hover:text-surface-text hover:bg-surface-text/5'
              }`}
            >
              {modeIcons[m]}
              {modeLabels[m]}
            </button>
          ))}
        </div>

        <div className="relative">
          {/* Fond navy fixe (état inactif) : il ne suit pas le thème, donc
              les tokens de ce bouton doivent lire l'édition de nuit. La
              déclaration reste nécessaire pour CET état (bg-navy-900/80) —
              revue finale (Finding 2) : seul l'état actif (bg-anime-accent,
              ambre non théma-réactif) avait besoin de text-on-accent au lieu
              de text-surface-text, voir plus bas. */}
          <button
            data-bs-theme="dark"
            onClick={() => setShowSettings(!showSettings)}
            className={`p-3.5 rounded-2xl hover:bg-surface-text/5 border transition-all ${
              showSettings
                ? 'bg-anime-accent text-on-accent border-anime-accent'
                : 'text-surface-muted hover:text-surface-text border-surface-text/10 bg-navy-900/80 backdrop-blur-md'
            }`}
            title="Paramètres du lecteur"
          >
            <SettingsIcon className="w-5 h-5" />
          </button>

          {/* Settings Panel Popover */}
          <AnimatePresence>
            {showSettings && (
              // Fond sombre fixe : il ne suit pas le thème, donc les tokens
              // de ce panneau (et de ses enfants) doivent lire l'édition de
              // nuit.
              <div
                data-bs-theme="dark"
                className="absolute right-0 top-16 bg-surface-card/95 backdrop-blur-2xl border border-surface-text/10 p-6 rounded-2xl w-80 shadow-2xl z-50 text-surface-text space-y-5"
              >
                <div className="flex items-center justify-between border-b border-surface-text/5 pb-3">
                  <h3 className="text-xs font-black uppercase tracking-wider text-anime-accent flex items-center gap-2">
                    <SettingsIcon className="w-4 h-4" /> Options de lecture
                  </h3>
                  <button
                    onClick={() => setShowSettings(false)}
                    className="text-surface-muted hover:text-surface-text"
                  >
                    <X className="w-4 h-4" />
                  </button>
                </div>

                {/* Revue finale (Finding 2, complément) : les cinq groupes de bascules
                    ci-dessous (sens de lecture, affichage, découpage large, espacement)
                    portent tous le même motif que le sélecteur de mode et le bouton
                    réglages plus haut — `bg-anime-accent` (ambre fixe, jamais redéfini
                    en nuit) associé à `text-surface-text` sur leur état actif, à
                    l'intérieur du panneau déclaré sombre à la ligne 137. Même mesure
                    exacte (mêmes jetons CSS, donc mêmes chiffres) : 10.56:1 (jour, sans
                    déclaration) -> 1.53:1 (nuit forcée sur l'ambre) -> 11.29:1 avec
                    text-on-accent. Balayé pour tout le fichier ET tout `src` — aucun
                    autre site n'associe un fond accent opaque fixe à du texte tokenisé
                    à l'intérieur d'un sous-arbre déclaré (voir le rapport). */}
                {/* Sens de lecture — seul `TraditionalMode` le lit (mesuré le
                    2026-09-09 : `WebtoonMode` et `TranslateMode` ne le
                    référencent pas). Un réglage affiché mais inerte est pire
                    qu'un réglage absent : l'utilisateur croit avoir agi. */}
                {mode === 'traditional' && (
                  <>
                    {/* Reading Direction */}
                    <div className="space-y-2">
                      <label
                        htmlFor="reader-reading-direction"
                        className="text-[10px] font-black uppercase tracking-widest text-surface-muted"
                      >
                        Sens de lecture
                      </label>
                      <div
                        id="reader-reading-direction"
                        className="grid grid-cols-2 gap-2 bg-surface-card p-1 rounded-xl border border-surface-text/5"
                      >
                        <button
                          onClick={() => setReadingDirection('rtl')}
                          className={`py-1.5 rounded-lg text-[10px] font-bold uppercase tracking-wider transition-all ${
                            readingDirection === 'rtl'
                              ? 'bg-anime-accent text-on-accent'
                              : 'text-surface-muted hover:text-surface-text'
                          }`}
                        >
                          Manga (RTL)
                        </button>
                        <button
                          onClick={() => setReadingDirection('ltr')}
                          className={`py-1.5 rounded-lg text-[10px] font-bold uppercase tracking-wider transition-all ${
                            readingDirection === 'ltr'
                              ? 'bg-anime-accent text-on-accent'
                              : 'text-surface-muted hover:text-surface-text'
                          }`}
                        >
                          Webtoon/BD (LTR)
                        </button>
                      </div>
                    </div>
                  </>
                )}

                {/* Affichage + découpe : lus par `TraditionalMode` seul. */}
                {mode === 'traditional' && (
                  <>
                    <div className="space-y-2">
                      <label
                        htmlFor="reader-page-layout"
                        className="text-[10px] font-black uppercase tracking-widest text-surface-muted"
                      >
                        Affichage
                      </label>
                      <div
                        id="reader-page-layout"
                        className="grid grid-cols-2 gap-2 bg-surface-card p-1 rounded-xl border border-surface-text/5"
                      >
                        <button
                          onClick={() => setPageLayout('single')}
                          className={`py-1.5 rounded-lg text-[10px] font-bold uppercase tracking-wider transition-all ${
                            pageLayout === 'single'
                              ? 'bg-anime-accent text-on-accent'
                              : 'text-surface-muted hover:text-surface-text'
                          }`}
                        >
                          Simple page
                        </button>
                        <button
                          onClick={() => setPageLayout('double')}
                          className={`py-1.5 rounded-lg text-[10px] font-bold uppercase tracking-wider transition-all ${
                            pageLayout === 'double'
                              ? 'bg-anime-accent text-on-accent'
                              : 'text-surface-muted hover:text-surface-text'
                          }`}
                        >
                          Double page
                        </button>
                      </div>
                    </div>

                    {/* Split Wide Pages */}
                    <div className="flex items-center justify-between bg-surface-bg/40 border border-surface-text/5 p-3 rounded-xl">
                      <span className="text-[10px] font-black uppercase tracking-widest text-surface-muted">
                        Découper doubles pages
                      </span>
                      <input
                        type="checkbox"
                        checked={splitWidePages}
                        onChange={(e) => setSplitWidePages(e.target.checked)}
                        aria-label="Découper doubles pages"
                        className="w-4 h-4 accent-anime-accent cursor-pointer"
                      />
                    </div>
                  </>
                )}

                {/* Gap Size (Only visible in webtoon mode) */}
                {mode === 'webtoon' && (
                  <div className="space-y-2">
                    <label
                      htmlFor="reader-gap-size"
                      className="text-[10px] font-black uppercase tracking-widest text-surface-muted"
                    >
                      Espacement
                    </label>
                    <div
                      id="reader-gap-size"
                      className="grid grid-cols-3 gap-2 bg-surface-card p-1 rounded-xl border border-surface-text/5"
                    >
                      {(['none', 'small', 'medium'] as const).map((size) => (
                        <button
                          key={size}
                          onClick={() => setGapSize(size)}
                          className={`py-1.5 rounded-lg text-[10px] font-bold uppercase tracking-wider transition-all ${
                            gapSize === size
                              ? 'bg-anime-accent text-on-accent'
                              : 'text-surface-muted hover:text-surface-text'
                          }`}
                        >
                          {size === 'none' ? 'Aucun' : size === 'small' ? 'Petit' : 'Moyen'}
                        </button>
                      ))}
                    </div>
                  </div>
                )}

                {/* Largeur d'image — lue par `TraditionalMode` ET
                    `WebtoonMode`, jamais par `TranslateMode`. */}
                {mode !== 'translate' && (
                  <>
                    {/* Image Width */}
                    <div className="space-y-2">
                      <label
                        htmlFor="reader-image-width"
                        className="text-[10px] font-black uppercase tracking-widest text-surface-muted"
                      >
                        Largeur max
                      </label>
                      <select
                        id="reader-image-width"
                        value={imageWidth}
                        onChange={(e) => setImageWidth(e.target.value as ImageWidth)}
                        className="w-full bg-surface-card border border-surface-text/10 rounded-xl px-3 py-2 text-xs focus:outline-none focus:border-anime-accent font-semibold text-surface-text"
                      >
                        <option value="scale-80">Étroite (80%)</option>
                        <option value="scale-100">Standard (100%)</option>
                        <option value="scale-xl">Optimisée (Max XL)</option>
                        <option value="scale-2xl">Large (Max 2XL)</option>
                        <option value="scale-full">Plein écran</option>
                      </select>
                    </div>
                  </>
                )}

                {/* Luminosité — appliquée globalement par `MangaReader`
                    (`filter: brightness(...)` sur le conteneur), donc valable
                    dans les TROIS modes : elle reste toujours affichée. */}
                <div className="space-y-2">
                  <div className="flex justify-between items-center text-[10px] font-black uppercase tracking-widest text-surface-muted">
                    <span>Luminosité</span>
                    <span className="text-anime-accent font-bold">{brightness}%</span>
                  </div>
                  <input
                    type="range"
                    min="20"
                    max="100"
                    value={brightness}
                    onChange={(e) => setBrightness(parseInt(e.target.value))}
                    aria-label="Luminosité"
                    className="w-full accent-anime-accent cursor-pointer"
                  />
                </div>
              </div>
            )}
          </AnimatePresence>
        </div>
      </div>

      <div className="flex-1 overflow-y-auto" style={{ filter: `brightness(${brightness}%)` }}>
        {renderMode()}
      </div>
    </div>
  );
};

// Simple stub for AnimatePresence to avoid build errors if framer-motion imports are missing
const AnimatePresence: React.FC<{ children: React.ReactNode }> = ({ children }) => <>{children}</>;
