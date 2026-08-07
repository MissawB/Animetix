import React, { useState } from 'react';
import { useTranslation } from 'react-i18next';
import { useReaderStore } from '../../stores/useReaderStore';
import { translatePage, TranslationUnavailableError } from '../../translate/translatePage';

type TranslationStatus = 'idle' | 'working' | 'unavailable' | 'failed';

/** Mode traduction : remplace le décor « Interactive Overlays (Mock) ».
 *  Le backend traduit une planche entière et rend une image — il ne segmente
 *  aucune case et n'extrait aucun dialogue. Cet écran ne promet donc rien de
 *  plus qu'un bouton qui traduit la page affichée. */
export const TranslateMode = () => {
  const { t } = useTranslation();
  const { pages, currentPageIndex } = useReaderStore();
  const currentPage = pages[currentPageIndex];

  const [translated, setTranslated] = useState<string | null>(null);
  const [status, setStatus] = useState<TranslationStatus>('idle');

  // La traduction appartient à UNE page. Changer de page l'abandonne, sinon
  // on afficherait le texte d'une page sur le dessin d'une autre. Ajusté
  // PENDANT le rendu (pattern « valeur précédente en state », déjà utilisé
  // par WebtoonMode) plutôt que dans un effect : un `setState` synchrone
  // dans un effect provoquerait un rendu en cascade superflu.
  const [prevPageUrl, setPrevPageUrl] = useState(currentPage?.url);
  if (currentPage?.url !== prevPageUrl) {
    setPrevPageUrl(currentPage?.url);
    setTranslated(null);
    setStatus('idle');
  }

  if (!currentPage) {
    return (
      <div className="flex items-center justify-center h-64 text-surface-muted italic">
        Aucune page chargée
      </div>
    );
  }

  const runTranslation = async () => {
    const requested = currentPage.url;
    setStatus('working');
    try {
      const dataUrl = await translatePage(requested);
      // La page a pu changer pendant l'appel (asynchrone) : on ne pose
      // l'image reçue que si elle concerne toujours la page affichée, sinon
      // le texte traduit d'une page se retrouverait sur le dessin d'une autre.
      const current = useReaderStore.getState();
      if (current.pages[current.currentPageIndex]?.url !== requested) return;
      setTranslated(dataUrl);
      setStatus('idle');
    } catch (error) {
      // `TranslationUnavailableError` : le brain GPU qui sert cette capacité
      // n'est pas démarré — état normal en développement, pas une panne.
      // Toute autre erreur reste un vrai échec (page illisible, API en 500…).
      setStatus(error instanceof TranslationUnavailableError ? 'unavailable' : 'failed');
    }
  };

  return (
    <div className="flex flex-col items-center">
      <div className="relative max-w-2xl w-full">
        <img
          src={translated ?? currentPage.url}
          alt={`Page ${currentPage.index + 1}`}
          className="w-full h-auto rounded-lg shadow-2xl border-4 border-anime-accent/30"
          loading="lazy"
          decoding="async"
        />
      </div>

      <div className="mt-8 flex items-center gap-3">
        <button
          onClick={runTranslation}
          disabled={status === 'working'}
          className="px-6 py-2.5 rounded-xl bg-anime-accent text-surface-text text-xs font-black uppercase tracking-widest transition-all disabled:opacity-50 disabled:cursor-not-allowed"
        >
          {t('reader.translate_action', 'Traduire cette page')}
        </button>

        {translated && (
          <button
            onClick={() => setTranslated(null)}
            className="px-6 py-2.5 rounded-xl border border-surface-text/20 text-surface-muted text-xs font-black uppercase tracking-widest transition-all hover:text-surface-text hover:bg-surface-text/5"
          >
            {t('reader.translate_original', "Voir l'originale")}
          </button>
        )}
      </div>

      {status === 'unavailable' && (
        <p className="mt-4 text-sm text-surface-muted italic">
          {t('reader.translate_unavailable', 'La traduction est indisponible pour le moment.')}
        </p>
      )}
      {status === 'failed' && (
        <p className="mt-4 text-sm text-red-400 italic">
          {t('reader.translate_failed', 'La traduction a échoué.')}
        </p>
      )}
    </div>
  );
};
