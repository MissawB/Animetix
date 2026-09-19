import React, { useState, Suspense } from 'react';
import { Wand2, ArrowRight, Image as ImageIcon, Cuboid, Upload } from 'lucide-react';
import { useMutation } from '@tanstack/react-query';
import { apiClient } from '../../utils/apiClient';
import { useTranslation } from 'react-i18next';

import { Link } from 'react-router-dom';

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
  LAB_CTA,
  LAB_BTN_GHOST,
  LabWait,
} from './components/shared/LabKit';

// three.js (~590 KB) is pulled in only by GLBViewer, which itself renders only
// after the user generates a 3D model. Lazy-load it so three ships in an async
// chunk fetched when the viewer actually mounts, instead of on every visit to
// this page.
const GLBViewer = React.lazy(() => import('../../components/three/GLBViewer'));

interface SpatialResult {
  original?: string;
  depth_map?: string;
  status: string;
}

interface Model3DResult {
  status: string;
  task_id: string;
  mode: string;
  model_url: string;
  preview_video: string | null;
  polycount: string | number;
  format: string;
}

const SpatialLabPage: React.FC = () => {
  const { t } = useTranslation();
  const { data: availability } = useLabsAvailability();
  const unavailable = isLabUnavailable(availability, 'spatial');
  const [image, setImage] = useState<string | null>(null);
  const [imageFile, setImageFile] = useState<File | null>(null);
  const [depthResult, setDepthResult] = useState<SpatialResult | null>(null);
  const [modelResult, setModelResult] = useState<Model3DResult | null>(null);

  const depthMutation = useMutation({
    mutationFn: async () => {
      if (!image && !imageFile) return;
      const formData = new FormData();
      // `DepthEstimationView` lit `request.FILES.get("image")`.
      if (imageFile) formData.append('image', imageFile);

      return apiClient('/api/v1/labs/spatial/depth/', {
        long: true,
        method: 'POST',
        body: formData,
        headers: {},
      });
    },
    onSuccess: (data) => {
      setDepthResult(data);
    },
  });

  const model3dMutation = useMutation({
    mutationFn: async () => {
      if (!image && !imageFile) return;
      const formData = new FormData();
      // `Generate3DDataView` lit `request.FILES.get("image")` et `title`, rien
      // d'autre : `image_file`, `image_url` et `mode` n'etaient lus par aucune
      // vue. `image` n'est de toute facon qu'un `URL.createObjectURL` local,
      // donc une URL `blob:` que le serveur ne pourrait pas ouvrir.
      if (imageFile) {
        formData.append('image', imageFile);
        formData.append('title', imageFile.name);
      }

      return apiClient('/api/v1/labs/spatial/generate-3d/', {
        long: true,
        method: 'POST',
        body: formData,
        headers: {},
      });
    },
    onSuccess: (data) => {
      setModelResult(data);
    },
  });

  const handleUpload = (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (file) {
      setImageFile(file);
      setImage(URL.createObjectURL(file));
      setDepthResult(null);
      setModelResult(null);
    }
  };

  const isLoading = depthMutation.isPending || model3dMutation.isPending;

  return (
    <LabPage>
      <LabHeader
        code="Protocole · Spatial"
        title="Relief"
        accent="monoculaire"
        lede="Charge une image : le lab estime la distance de chaque pixel pour en tirer une carte de profondeur, puis un nuage de points 3D à manipuler dans le navigateur."
      />

      <div className="grid grid-cols-1 gap-8 lg:grid-cols-4">
        {/* Instruments */}
        <div className="space-y-8 lg:col-span-1">
          {unavailable ? (
            <LabPanel title={t('labs.spatial.analyzer_title', 'Analyseur 3D')}>
              <LabEmpty
                icon={<Cuboid className="h-16 w-16" aria-hidden="true" />}
                title={t('labs.spatial.unavailable_title', 'Relief monoculaire — indisponible')}
                hint={
                  availability?.spatial?.reason ??
                  t(
                    'labs.spatial.unavailable_hint',
                    "Aucun moteur d'inférence configuré ne sert ce laboratoire.",
                  )
                }
              />
            </LabPanel>
          ) : (
            <LabPanel title={t('labs.spatial.analyzer_title', 'Analyseur 3D')}>
              <div className="space-y-3">
                <button
                  type="button"
                  onClick={() => document.getElementById('spatial-upload')?.click()}
                  className={`${LAB_BTN_GHOST} w-full justify-center`}
                >
                  <Upload className="h-3.5 w-3.5" aria-hidden="true" />{' '}
                  {t('labs.spatial.choose_image', 'CHOISIR UNE IMAGE')}
                </button>
                <input
                  type="file"
                  id="spatial-upload"
                  aria-label={t('labs.spatial.choose_image', 'Choisir une image')}
                  className="hidden"
                  accept="image/*"
                  onChange={handleUpload}
                />

                {/* Une vraie séquence : la profondeur d'abord, le nuage de points
                    ensuite — la seconde étape repart de l'image, pas de la carte. */}
                <ol className="mt-2 border-t-2 border-surface-text">
                  <li className="grid grid-cols-[2rem_minmax(0,1fr)] gap-x-3 border-b border-dotted border-surface-text/40 py-4">
                    <span
                      className="font-manga text-2xl font-black italic leading-none text-accent-ink"
                      aria-hidden
                    >
                      1
                    </span>
                    <div>
                      <button
                        type="button"
                        onClick={() => depthMutation.mutate()}
                        disabled={!image || isLoading}
                        className={LAB_CTA}
                      >
                        <Wand2 className="h-5 w-5" aria-hidden="true" />{' '}
                        {t('labs.spatial.est_depth', 'Estimer la profondeur')}
                      </button>
                      <p className="mt-2 text-[13px] text-surface-muted">
                        {t(
                          'labs.spatial.step_depth_hint',
                          'La distance de chaque pixel, en carte de profondeur.',
                        )}
                      </p>
                    </div>
                  </li>
                  <li className="grid grid-cols-[2rem_minmax(0,1fr)] gap-x-3 border-b border-dotted border-surface-text/40 py-4">
                    <span
                      className="font-manga text-2xl font-black italic leading-none text-accent-ink"
                      aria-hidden
                    >
                      2
                    </span>
                    <div>
                      <button
                        type="button"
                        onClick={() => model3dMutation.mutate()}
                        disabled={!image || isLoading}
                        className={`${LAB_BTN_GHOST} w-full justify-center py-3`}
                      >
                        <Cuboid className="h-5 w-5" aria-hidden="true" />{' '}
                        {t('labs.spatial.generate_3d_btn', 'Générer le modèle 3D')}
                      </button>
                      <p className="mt-2 text-[13px] text-surface-muted">
                        {t(
                          'labs.spatial.step_3d_hint',
                          'Repart de l’image : un nuage de points à faire tourner.',
                        )}
                      </p>
                    </div>
                  </li>
                </ol>
              </div>
            </LabPanel>
          )}

          <LabPanel title="Notes de terrain">
            <p className="text-sm leading-relaxed text-surface-muted">
              {t(
                'labs.spatial.desc1',
                "Reconstruisez la géométrie 3D à partir d'une image 2D grâce aux modèles monoculaires.",
              )}
            </p>
            <p className="mt-4 text-sm leading-relaxed text-warning-ink">
              {t(
                'labs.spatial.desc2',
                'NEW: La "Génération Modèle 3D" utilise l\'IA Gaussian Splatting pour créer un objet complet manipulable.',
              )}
            </p>
            <div className="mt-6 space-y-3">
              <Link to="/lab/spatial/gallery/" className={`${LAB_BTN_GHOST} w-full justify-center`}>
                {t('labs.spatial.view_gallery', 'Galerie 3D — bientôt')}{' '}
                <ArrowRight className="h-3 w-3" aria-hidden="true" />
              </Link>

              <Link
                to="/cinematic-reconstruction/"
                className={`${LAB_BTN_GHOST} w-full justify-center`}
              >
                {t('labs.spatial.discover_dcs', 'La même chose pour une vidéo')}{' '}
                <ArrowRight className="h-3 w-3" aria-hidden="true" />
              </Link>
            </div>
          </LabPanel>
        </div>

        {/* Viewport */}
        <div className="lg:col-span-3">
          <div className="relative flex min-h-[600px] items-center justify-center border-2 border-surface-text bg-surface-card p-8">
            {isLoading && (
              <div className="absolute inset-0 z-50 flex flex-col items-center justify-center bg-surface-bg/85 backdrop-blur-sm">
                <div className="mb-6 h-16 w-16 animate-spin rounded-full border-4 border-surface-text/20 border-t-surface-text" />
                <span className="text-[15px] font-semibold text-surface-text">
                  {model3dMutation.isPending
                    ? t(
                        'labs.spatial.generating_3d',
                        'Génération 3D en cours (peut prendre ~15s)...',
                      )
                    : t('labs.spatial.analyzing_depth', 'Analyse IA Profondeur...')}
                </span>
                <LabWait active />
              </div>
            )}

            {!image ? (
              <div className="text-center">
                <ImageIcon
                  className="mx-auto mb-6 h-32 w-32 text-surface-muted/25"
                  aria-hidden="true"
                />
                <span className="font-manga text-2xl font-black uppercase italic text-surface-muted">
                  {t('labs.spatial.no_source', 'Aucune source chargée')}
                </span>
                <p className="mt-3 text-sm text-surface-muted">
                  Choisis une image dans le panneau de gauche pour démarrer l'analyse.
                </p>
              </div>
            ) : (
              <div
                className={`grid ${modelResult ? 'grid-cols-1' : 'grid-cols-1 md:grid-cols-2'} h-full w-full gap-8 animate-fade-in`}
              >
                {!modelResult && (
                  <div className="space-y-4">
                    <span className="text-[13px] text-surface-muted">Original</span>
                    <img
                      src={image}
                      className="w-full border-2 border-surface-text"
                      alt="Original"
                      loading="lazy"
                      decoding="async"
                    />
                  </div>
                )}

                {modelResult ? (
                  <div className="flex h-[600px] w-full flex-col items-center space-y-4">
                    <span className="text-[13px] font-semibold text-warning-ink">
                      {t('labs.spatial.interactive_model', 'Modèle 3D Interactif ({{format}})', {
                        format: modelResult.format,
                      })}
                    </span>
                    <div className="relative h-full w-full overflow-hidden border-2 border-surface-text bg-surface-bg">
                      <Suspense
                        fallback={
                          <div className="flex h-full w-full items-center justify-center">
                            <div className="h-10 w-10 animate-spin rounded-full border-4 border-surface-text/20 border-t-surface-text" />
                          </div>
                        }
                      >
                        <GLBViewer
                          src={modelResult.model_url}
                          autoRotate
                          style={{ width: '100%', height: '100%' }}
                        />
                      </Suspense>
                    </div>
                  </div>
                ) : (
                  <div className="space-y-4">
                    <span className="text-[13px] font-semibold text-warning-ink">
                      Profondeur (IA)
                    </span>
                    {depthResult ? (
                      <img
                        src={depthResult.depth_map}
                        className="w-full border-2 border-surface-text"
                        alt="Depth Map"
                        loading="lazy"
                        decoding="async"
                      />
                    ) : (
                      <div className="flex aspect-square w-full items-center justify-center border-2 border-dotted border-surface-text/40 bg-surface-bg">
                        <ArrowRight
                          className="h-12 w-12 text-surface-muted/40"
                          aria-hidden="true"
                        />
                      </div>
                    )}
                  </div>
                )}
              </div>
            )}
          </div>
        </div>
      </div>

      <LabGuide
        steps={[
          {
            title: "L'image source",
            body: t(
              'labs.spatial.guide_source_desc',
              "Chargez n'importe quelle image 2D (personnage, décor, objet). C'est le point de départ de toute l'analyse.",
            ),
          },
          {
            title: 'La profondeur',
            body: t(
              'labs.spatial.guide_depth_desc',
              "L'IA estime la distance de chaque pixel et produit une carte de profondeur, comme si elle voyait le relief de l'image.",
            ),
          },
          {
            title: 'Le modèle 3D',
            body: t(
              'labs.spatial.guide_model_desc',
              "En un clic, l'image devient un objet 3D complet que vous pouvez faire tourner à la souris et retrouver dans votre galerie.",
            ),
          },
        ]}
        note={`${t(
          'labs.spatial.guide_footer_1',
          "Estimation de profondeur monoculaire et reconstruction 3D (maillage GLB, Gaussian Splatting) à partir d'une seule image.",
        )} ${t(
          'labs.spatial.guide_footer_2',
          'Le modèle généré est rendu dans un viewer WebGL interactif et archivé dans la galerie 3D.',
        )}`}
      />
    </LabPage>
  );
};

export default SpatialLabPage;
