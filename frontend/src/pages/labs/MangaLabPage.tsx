import React, { useState } from 'react';
import { useMutation } from '@tanstack/react-query';
import { Upload, Wand2, Languages, Image as ImageIcon, Loader2 } from 'lucide-react';
import { useTranslation } from 'react-i18next';
import { apiClient } from '../../utils/apiClient';
import { imageDataUrl } from '../../utils/imageDataUrl';
import {
  useLabsAvailability,
  isLabUnavailable,
} from '../../features/labs/hooks/useLabsAvailability';
import {
  LabPage,
  LabHeader,
  LabPanel,
  LabEmpty,
  LabGuide,
  LAB_INPUT,
  LAB_LABEL,
  LAB_CTA,
  LabWait,
} from './components/shared/LabKit';

interface LabResponse {
  status: string;
  image?: string;
}

const MangaLabPage: React.FC = () => {
  const { t } = useTranslation();
  const { data: availability } = useLabsAvailability();
  const unavailable = isLabUnavailable(availability, 'manga');

  const cleanMutation = useMutation<LabResponse, Error, File>({
    mutationFn: (file) => {
      const formData = new FormData();
      formData.append('image', file);
      return apiClient('/api/v1/labs/manga-lab/clean/', {
        long: true,
        method: 'POST',
        body: formData,
        headers: {},
        isFormData: true,
        // Le backend rend `{"error": "cleaning_unavailable"}` (clé technique,
        // pas un message) sur un 503 -- apiClient la toasterait telle quelle.
        // Le rendu se fait plus bas via `cleanMutation.isError`/`.error`, avec
        // un texte réel selon le statut.
        skipToast: true,
      });
    },
    onSuccess: (response) => {
      if (response && response.status === 'success' && response.image) {
        setCleanedUrl(imageDataUrl(response.image));
        setView('clean');
      }
    },
  });

  const translateMutation = useMutation<LabResponse, Error, { file: File; targetLang: string }>({
    mutationFn: ({ file, targetLang }) => {
      const formData = new FormData();
      formData.append('image', file);
      formData.append('target_lang', targetLang);
      return apiClient('/api/v1/labs/manga-lab/translate/', {
        long: true,
        method: 'POST',
        body: formData,
        headers: {},
        isFormData: true,
        // Même raison que cleanMutation : `translation_unavailable` est une
        // clé technique, pas un message pour l'écran.
        skipToast: true,
      });
    },
    onSuccess: (response) => {
      if (response && response.status === 'success' && response.image) {
        setTranslatedUrl(imageDataUrl(response.image));
        setView('translated');
      }
    },
  });

  const loading = cleanMutation.isPending || translateMutation.isPending;

  // Message dédié par outil : le 503 backend distingue déjà « pas de bug,
  // juste pas de brain servi » d'une vraie panne (voir manga.py), l'écran
  // doit refléter cette distinction plutôt que d'afficher la clé technique
  // ou de se taire complètement (skipToast retire le toast générique).
  // Trois causes, trois actions differentes pour l'utilisateur :
  //   503 -> aucun brain servi, rien a faire de son cote ;
  //   402 -> `ensure_berrix` a refuse AVANT tout travail, il faut recharger ;
  //   le reste -> vraie panne, reessayer plus tard.
  // Le 402 etait aplati sur le generique : dire « reessayez plus tard » a
  // quelqu'un qui n'a plus de Bx est faux, et le chemin LECTEUR
  // (`translatePage.ts`) le distingue depuis toujours avec sa propre
  // `InsufficientBalanceError`.
  const messageDErreur = (
    mutation: { isError: boolean; error: Error | null },
    cleIndisponible: string,
    texteIndisponible: string,
  ): string | null => {
    if (!mutation.isError) return null;
    const err = mutation.error as (Error & { status?: number; code?: string }) | null;
    const status = err?.status;
    // Le moteur existe et charge encore son modèle (FLUX : ~12 min au premier
    // appel, mesuré en prod) : ce n'est pas « indisponible ».
    if (status === 503 && err?.code === 'warming_up') {
      return t(
        'labs.manga.warming_up',
        'Le moteur se réveille et charge son modèle. Réessayez dans quelques minutes.',
      );
    }
    if (status === 503) return t(cleIndisponible, texteIndisponible);
    if (status === 422 && err?.code === 'no_bubbles_detected') {
      return t(
        'labs.manga.no_bubbles',
        'Aucune bulle reconnue sur cette planche : rien à nettoyer, rien débité.',
      );
    }
    if (status === 402) {
      return t('labs.manga.insufficient_balance', 'Solde Berrix insuffisant pour cette opération.');
    }
    return t('labs.manga.error_generic', 'Une erreur est survenue. Réessayez plus tard.');
  };

  const cleanErrorMessage = messageDErreur(
    cleanMutation,
    'labs.manga.clean_unavailable',
    'Le nettoyage de planche est indisponible pour le moment.',
  );
  const translateErrorMessage = messageDErreur(
    translateMutation,
    'labs.manga.translate_unavailable',
    'La traduction est indisponible pour le moment.',
  );

  const translatedLanguageOptions = React.useMemo(
    () => [
      { value: 'French', label: t('labs.manga.lang_fr', 'Français') },
      { value: 'English', label: t('labs.manga.lang_en', 'English') },
      { value: 'Spanish', label: t('labs.manga.lang_es', 'Español') },
      { value: 'German', label: t('labs.manga.lang_de', 'Deutsch') },
      { value: 'Japanese', label: t('labs.manga.lang_ja', '日本語') },
    ],
    [t],
  );
  const [view, setView] = useState<'original' | 'clean' | 'translated'>('original');

  const [imageFile, setImageFile] = useState<File | null>(null);
  const [previewUrl, setPreviewUrl] = useState<string | null>(null);
  const [cleanedUrl, setCleanedUrl] = useState<string | null>(null);
  const [translatedUrl, setTranslatedUrl] = useState<string | null>(null);
  const [targetLanguage, setTargetLanguage] = useState<string>('French');

  const handleFileChange = (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (file) {
      setImageFile(file);
      setPreviewUrl(URL.createObjectURL(file));
      setCleanedUrl(null);
      setTranslatedUrl(null);
      setView('original');
    }
  };

  const handleClean = () => {
    if (!imageFile) return;
    cleanMutation.mutate(imageFile);
  };

  const handleTranslate = () => {
    if (!imageFile) return;
    translateMutation.mutate({ file: imageFile, targetLang: targetLanguage });
  };

  const getActiveImageUrl = () => {
    if (view === 'clean') return cleanedUrl;
    if (view === 'translated') return translatedUrl;
    return previewUrl;
  };

  const VIEWS: Array<{ id: 'original' | 'clean' | 'translated'; label: string; enabled: boolean }> =
    [
      { id: 'original', label: t('labs.manga.original', 'ORIGINAL'), enabled: true },
      { id: 'clean', label: t('labs.manga.clean', 'PROPRE'), enabled: !!cleanedUrl },
      { id: 'translated', label: t('labs.manga.translated', 'TRADUIT'), enabled: !!translatedUrl },
    ];

  return (
    <LabPage>
      <LabHeader
        code="Protocole · Manga"
        title="Atelier"
        accent="des planches"
        lede="Importe une page de manga et le laboratoire nettoie les bulles ou traduit le texte directement dans les cases, sans toucher au dessin."
      />

      <div className="grid grid-cols-1 gap-8 lg:grid-cols-12">
        {/* Outils */}
        <div className="lg:col-span-4">
          {unavailable ? (
            <LabPanel title={t('labs.manga.ai_tools', 'Outils IA')}>
              <LabEmpty
                icon={<ImageIcon className="h-16 w-16" aria-hidden="true" />}
                title={t('labs.manga.unavailable_title', 'Atelier des planches — indisponible')}
                hint={
                  availability?.manga?.reason ??
                  t(
                    'labs.manga.unavailable_hint',
                    "Aucun moteur d'inférence configuré ne sert ce laboratoire.",
                  )
                }
              />
            </LabPanel>
          ) : (
            <LabPanel title={t('labs.manga.ai_tools', 'Outils IA')}>
              <div className="space-y-6">
                <button
                  type="button"
                  onClick={() => document.getElementById('upload')?.click()}
                  className={LAB_CTA}
                >
                  <Upload className="h-5 w-5" aria-hidden="true" />{' '}
                  {t('labs.manga.btn_import', 'IMPORTER PAGE')}
                </button>
                <input
                  type="file"
                  id="upload"
                  className="hidden"
                  onChange={handleFileChange}
                  aria-label={t('labs.manga.import_aria', 'Importer une page de manga')}
                />

                <button
                  type="button"
                  disabled={!previewUrl || loading}
                  onClick={handleClean}
                  className="flex w-full cursor-pointer items-center gap-4 rounded-[2px] border-2 border-surface-text bg-transparent p-4 text-left transition-colors hover:bg-surface-text/[0.06] disabled:cursor-not-allowed disabled:opacity-50"
                >
                  <Wand2 className="h-5 w-5 flex-none text-warning-ink" aria-hidden="true" />
                  <span>
                    <span className="block text-sm font-bold text-surface-text">
                      {t('labs.manga.cleaner_title', 'Bubble Cleaner')}
                    </span>
                    <span className="mt-0.5 block text-[13px] text-surface-muted">
                      {t('labs.manga.cleaner_desc', 'Effacer les bulles de texte')}
                    </span>
                  </span>
                </button>
                {cleanErrorMessage && (
                  <p className="text-xs text-warning-ink" role="alert">
                    {cleanErrorMessage}
                  </p>
                )}

                <div className="space-y-4 border-t border-surface-text/10 pt-6">
                  <div className="space-y-2">
                    <label htmlFor="target-lang" className={LAB_LABEL}>
                      {t('labs.manga.target_language', 'Langue de Traduction')}
                    </label>
                    <select
                      id="target-lang"
                      value={targetLanguage}
                      onChange={(e) => setTargetLanguage(e.target.value)}
                      className={`${LAB_INPUT} cursor-pointer`}
                    >
                      {translatedLanguageOptions.map((opt) => (
                        <option key={opt.value} value={opt.value}>
                          {opt.label}
                        </option>
                      ))}
                    </select>
                  </div>

                  <button
                    type="button"
                    disabled={!previewUrl || loading}
                    onClick={handleTranslate}
                    className="flex w-full cursor-pointer items-center gap-4 rounded-[2px] border-2 border-surface-text bg-transparent p-4 text-left transition-colors hover:bg-surface-text/[0.06] disabled:cursor-not-allowed disabled:opacity-50"
                  >
                    <Languages className="h-5 w-5 flex-none text-warning-ink" aria-hidden="true" />
                    <span>
                      <span className="block text-sm font-bold text-surface-text">
                        {t('labs.manga.translator_title', 'Auto-Translator')}
                      </span>
                      <span className="mt-0.5 block text-[13px] text-surface-muted">
                        {t('labs.manga.translator_desc', 'Traduire la planche')}
                      </span>
                    </span>
                  </button>
                  {translateErrorMessage && (
                    <p className="text-xs text-warning-ink" role="alert">
                      {translateErrorMessage}
                    </p>
                  )}
                </div>
              </div>
            </LabPanel>
          )}
        </div>

        {/* Visionneuse */}
        <div className="lg:col-span-8">
          {!previewUrl && !loading ? (
            <LabEmpty
              icon={<ImageIcon className="h-20 w-20" aria-hidden="true" />}
              title={t('labs.manga.no_page', 'Aucune page importée')}
              hint="Importe une planche depuis le panneau d'outils : les versions propre et traduite s'afficheront ici."
            />
          ) : (
            <section className="relative flex min-h-[600px] flex-col justify-center border-2 border-surface-text bg-surface-card p-6 sm:p-8">
              {loading && (
                <div className="absolute inset-0 z-10 flex flex-col items-center justify-center bg-surface-bg/90">
                  <Loader2
                    className="mb-6 h-12 w-12 animate-spin text-warning-ink"
                    aria-hidden="true"
                  />
                  <span className="text-[15px] text-surface-muted">{t('common.loading')}</span>
                  <LabWait active />
                </div>
              )}
              {previewUrl && (
                <div className="flex min-h-[540px] flex-col justify-between">
                  <div className="mb-8 flex flex-wrap justify-center gap-3">
                    {VIEWS.map((v) => (
                      <button
                        key={v.id}
                        type="button"
                        onClick={() => setView(v.id)}
                        disabled={!v.enabled}
                        className={`cursor-pointer rounded-[2px] border-2 px-4 py-2 text-[15px] font-semibold transition-colors disabled:cursor-not-allowed disabled:opacity-40 ${
                          view === v.id
                            ? 'border-shu bg-shu text-on-accent'
                            : 'border-surface-text/30 bg-transparent text-surface-text hover:border-surface-text'
                        }`}
                      >
                        {v.label}
                      </button>
                    ))}
                  </div>
                  <div className="flex flex-grow items-center justify-center">
                    <img
                      src={getActiveImageUrl() || ''}
                      className="mx-auto max-h-[700px] object-contain"
                      alt="Manga Page View"
                      loading="lazy"
                      decoding="async"
                    />
                  </div>
                </div>
              )}
            </section>
          )}
        </div>
      </div>

      <LabGuide
        steps={[
          {
            title: 'Importe une planche',
            body: t(
              'labs.manga.guide_concept_desc',
              "Importez une page de manga et laissez l'IA la nettoyer ou la traduire, sans toucher au dessin.",
            ),
          },
          {
            title: 'Nettoie les bulles',
            body: t(
              'labs.manga.guide_cleaner_desc',
              'Efface le texte des bulles pour obtenir une planche vierge, prête à recevoir votre propre texte ou une nouvelle traduction.',
            ),
          },
          {
            title: 'Traduis la page',
            body: t(
              'labs.manga.guide_translator_desc',
              'Choisissez une langue cible et la planche est traduite directement dans les bulles. Comparez les versions avec les onglets Original, Propre et Traduit.',
            ),
          },
        ]}
        note={`${t('labs.manga.guide_footer_1', 'La page est envoyée au backend qui détecte les bulles de texte, en extrait le contenu par OCR, puis efface le lettrage par inpainting pour produire la version "propre".')} ${t('labs.manga.guide_footer_2', "Pour la traduction, le texte reconnu est traduit dans la langue cible puis réinséré dans les bulles, et l'image finale est renvoyée encodée en base64.")}`}
      />
    </LabPage>
  );
};

export default MangaLabPage;
