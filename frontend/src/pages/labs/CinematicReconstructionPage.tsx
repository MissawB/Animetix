import React, { useState } from 'react';
import { Box, Video, Zap, Play, Loader2, ChevronRight, Target, Maximize2 } from 'lucide-react';
import { useMutation } from '@tanstack/react-query';
import { useTranslation } from 'react-i18next';
import { apiClient } from '../../utils/apiClient';
import { motion, AnimatePresence } from 'framer-motion';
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
  LAB_LABEL,
  LAB_CTA,
  LabWait,
} from './components/shared/LabKit';

interface DCSFrame {
  model_url: string;
  timestamp: number;
  point_count: number;
}

interface DCSResult {
  frames: DCSFrame[];
}

const CinematicReconstructionPage: React.FC = () => {
  const { t } = useTranslation();
  const { data: availability } = useLabsAvailability();
  const unavailable = isLabUnavailable(availability, 'cinematic');
  const [videoFile, setVideoFile] = useState<File | null>(null);
  const [videoPreview, setVideoPreview] = useState<string | null>(null);
  const [reconstructionResult, setReconstructionResult] = useState<DCSResult | null>(null);

  const mutation = useMutation<DCSResult, Error, FormData>({
    mutationFn: (formData: FormData) =>
      apiClient('/api/v1/labs/spatial/cinematic/', {
        long: true,
        method: 'POST',
        body: formData,
        isFormData: true,
      }),
    onSuccess: (data) => {
      setReconstructionResult(data);
    },
  });

  const onFileChange = (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (file) {
      setVideoFile(file);
      const url = URL.createObjectURL(file);
      setVideoPreview(url);
    }
  };

  const onSubmit = (e: React.FormEvent) => {
    e.preventDefault();
    if (videoFile) {
      const formData = new FormData();
      // `CinematicReconstructionView` lit `request.FILES.get("video")`.
      formData.append('video', videoFile);
      formData.append('title', videoFile.name);
      mutation.mutate(formData);
    }
  };

  return (
    <LabPage>
      <LabHeader
        code="Image par image"
        title="Cinematic"
        accent="Reconstruction"
        lede={t(
          'labs.cinematic.subtitle',
          'Transformez vos séquences 2D en environnements 3D volumétriques temporels.',
        )}
      />

      <div className="grid grid-cols-1 gap-8 lg:grid-cols-12">
        {/* Configuration & Upload */}
        <div className="space-y-8 lg:col-span-4">
          {unavailable ? (
            <LabPanel
              title={t('labs.cinematic.video_source', 'Source Vidéo')}
              corner="une vidéo, des nuages de points"
            >
              <LabEmpty
                icon={<Box className="h-16 w-16" aria-hidden="true" />}
                title={t(
                  'labs.cinematic.unavailable_title',
                  'Cinematic Reconstruction — indisponible',
                )}
                hint={
                  availability?.cinematic?.reason ??
                  t(
                    'labs.cinematic.unavailable_hint',
                    "Aucun moteur d'inférence configuré ne sert ce laboratoire.",
                  )
                }
              />
            </LabPanel>
          ) : (
            <LabPanel
              title={t('labs.cinematic.video_source', 'Source Vidéo')}
              corner="une vidéo, des nuages de points"
            >
              <form onSubmit={onSubmit} className="space-y-6">
                <div className="group relative">
                  <input
                    type="file"
                    accept="video/*"
                    onChange={onFileChange}
                    aria-label={t('labs.cinematic.video_source_aria', 'Importer une vidéo source')}
                    className="absolute inset-0 z-10 h-full w-full cursor-pointer opacity-0"
                  />
                  <div
                    className={`flex aspect-video w-full flex-col items-center justify-center border-2 border-dotted p-6 transition-colors ${
                      videoFile
                        ? 'border-surface-text bg-surface-card'
                        : 'border-surface-text/40 bg-surface-bg group-hover:border-surface-text'
                    }`}
                  >
                    {videoPreview ? (
                      <video
                        src={videoPreview}
                        className="h-full w-full object-cover"
                        muted
                        aria-label={t(
                          'labs.cinematic.video_preview_aria',
                          'Aperçu de la vidéo source',
                        )}
                      />
                    ) : (
                      <>
                        <div className="mb-4 flex h-12 w-12 items-center justify-center rounded-[2px] border-2 border-surface-text">
                          <Video className="h-6 w-6 text-surface-muted" aria-hidden="true" />
                        </div>
                        <p className="text-center text-[13px] text-surface-muted">
                          Glissez une vidéo ici, ou cliquez pour la choisir
                        </p>
                      </>
                    )}
                  </div>
                </div>

                {videoFile && (
                  <div className="border-t-2 border-surface-text pt-3">
                    <p className={`${LAB_LABEL} mb-1`}>
                      {t('labs.cinematic.selected_file', 'Fichier sélectionné')}
                    </p>
                    <p className="truncate text-sm font-bold text-surface-text">{videoFile.name}</p>
                    <p className="text-[13px] text-surface-muted">
                      {(videoFile.size / (1024 * 1024)).toFixed(2)} MB
                    </p>
                  </div>
                )}

                <button
                  type="submit"
                  disabled={mutation.isPending || !videoFile}
                  className={LAB_CTA}
                >
                  {mutation.isPending ? (
                    <Loader2 className="h-6 w-6 animate-spin" />
                  ) : (
                    t('labs.cinematic.launch_reconstruction', 'Lancer la reconstruction')
                  )}
                </button>
              </form>
            </LabPanel>
          )}

          <LabPanel title="Les trois temps">
            <ul className="space-y-4">
              <li className="flex gap-3 text-[15px] leading-snug text-surface-muted">
                <Target className="h-4 w-4 shrink-0 text-warning-ink" aria-hidden="true" />{' '}
                {t('labs.cinematic.temporal_sampling', 'Deux images par seconde.')}
              </li>
              <li className="flex gap-3 text-[15px] leading-snug text-surface-muted">
                <Target className="h-4 w-4 shrink-0 text-warning-ink" aria-hidden="true" />{' '}
                {t('labs.cinematic.depth_inference', 'Estimation de profondeur, image par image.')}
              </li>
              <li className="flex gap-3 text-[15px] leading-snug text-surface-muted">
                <Target className="h-4 w-4 shrink-0 text-warning-ink" aria-hidden="true" /> Un nuage
                de points par image.
              </li>
            </ul>
          </LabPanel>
        </div>

        {/* Visualisation 3D / Résultats */}
        <div className="lg:col-span-8">
          <AnimatePresence mode="wait">
            {mutation.isPending ? (
              <motion.div
                key="pending"
                initial={{ opacity: 0 }}
                animate={{ opacity: 1 }}
                exit={{ opacity: 0 }}
                className="flex h-full flex-col items-center justify-center py-24 text-center"
              >
                <div className="relative mb-8 h-32 w-32">
                  <motion.div
                    animate={{ rotate: 360 }}
                    transition={{ duration: 4, repeat: Infinity, ease: 'linear' }}
                    className="absolute inset-0 rounded-full border-4 border-surface-text/20 border-t-surface-text"
                  />
                  <Box
                    className="absolute left-1/2 top-1/2 h-16 w-16 -translate-x-1/2 -translate-y-1/2 animate-pulse text-surface-text"
                    aria-hidden="true"
                  />
                </div>
                <h3 className="font-manga mb-2 text-2xl font-black uppercase italic text-surface-text">
                  {t('labs.cinematic.reconstruction_title', 'Reconstruction Sémantique')}
                </h3>
                <p className="text-[15px] text-surface-muted">
                  {t(
                    'labs.cinematic.reconstruction_progress',
                    'Génération de la volumétrie temporelle...',
                  )}
                </p>
                <LabWait active />
              </motion.div>
            ) : reconstructionResult ? (
              <motion.div
                key="result"
                initial={{ opacity: 0, y: 20 }}
                animate={{ opacity: 1, y: 0 }}
                className="space-y-8"
              >
                {/* Scène 3D */}
                <LabPanel
                  title="Scène 3D dynamique"
                  corner={
                    <span className="flex items-center gap-1.5">
                      <Maximize2 className="h-3.5 w-3.5" aria-hidden="true" /> Processed
                    </span>
                  }
                >
                  <div className="relative aspect-video overflow-hidden border-2 border-surface-text bg-surface-bg">
                    {/* Virtual Viewer Placeholder */}
                    <div className="flex h-full items-center justify-center p-12 text-center">
                      <div>
                        <Zap
                          className="mx-auto mb-6 h-16 w-16 animate-pulse text-warning-ink"
                          aria-hidden="true"
                        />
                        <h4 className="font-manga mb-2 text-3xl font-black uppercase italic text-surface-text">
                          {t('labs.cinematic.scene_ready', 'Scène prête')}
                        </h4>
                        <p className="text-[15px] text-surface-muted">
                          {t(
                            'labs.cinematic.scene_ready_desc',
                            'Chaque instant est un nuage de points ; parcourez-les ci-dessous.',
                          )}
                        </p>
                      </div>
                    </div>

                    {/* Timeline Controls Overlay */}
                    <div className="absolute bottom-0 left-0 flex w-full items-center gap-6 bg-gradient-to-t from-surface-bg/90 to-transparent p-8">
                      <div className="rounded-[2px] border-2 border-surface-text p-3">
                        <Play className="h-5 w-5 text-surface-text" aria-hidden="true" />
                      </div>
                      <div className="h-1 flex-grow overflow-hidden bg-surface-text/10">
                        <div className="h-full w-1/3 bg-warning-ink" />
                      </div>
                      <span className="font-mono text-[13px] font-semibold text-surface-text">
                        00:01.5 / 00:04.2
                      </span>
                    </div>
                  </div>
                </LabPanel>

                {/* Frames Grid */}
                <div className="grid grid-cols-1 gap-6 md:grid-cols-2 lg:grid-cols-3">
                  {reconstructionResult.frames.map((frame: DCSFrame, i: number) => (
                    <div key={i} className="group border-t-2 border-surface-text pt-4">
                      <div className="relative mb-4 aspect-square overflow-hidden bg-surface-bg">
                        <img
                          src={frame.model_url}
                          alt={`Instant ${i + 1}`}
                          className="h-full w-full object-cover opacity-50 grayscale transition-all group-hover:opacity-100 group-hover:grayscale-0"
                          loading="lazy"
                          decoding="async"
                        />
                        <span className="absolute left-3 top-3 rounded-[2px] border-2 border-surface-text bg-surface-bg px-2 py-0.5 text-[13px] font-semibold text-surface-text">
                          T+{frame.timestamp.toFixed(1)}s
                        </span>
                      </div>
                      <div className="flex items-center justify-between px-2">
                        <span className="text-[13px] text-surface-muted">
                          {frame.point_count.toLocaleString('fr-FR')} points
                        </span>
                        <div className="flex h-6 w-6 items-center justify-center text-warning-ink">
                          <ChevronRight className="h-4 w-4" aria-hidden="true" />
                        </div>
                      </div>
                    </div>
                  ))}
                </div>
              </motion.div>
            ) : (
              <LabEmpty
                icon={<Video className="h-20 w-20" aria-hidden="true" />}
                title={t('labs.cinematic.waiting_engine_title', 'Moteur en attente')}
                hint={t(
                  'labs.cinematic.waiting_engine_desc',
                  'Chargez une séquence vidéo pour la reconstruire.',
                )}
              />
            )}
          </AnimatePresence>
        </div>
      </div>

      <LabGuide
        steps={[
          {
            title: 'Importe une séquence',
            body: 'Glisse une vidéo 2D classique dans la zone de dépôt : le système va en reconstruire une version 3D explorable, image par image.',
          },
          {
            title: 'Lance la reconstruction',
            body: 'Clique sur « Lancer la reconstruction » et laisse le traitement se terminer. Chaque frame reconstruite apparaît dans la grille de résultats.',
          },
          {
            title: 'Juge la densité',
            body: "Chaque vignette indique son horodatage et son nombre de points 3D, ce qui permet d'évaluer la finesse de la scène reconstruite.",
          },
        ]}
        note="La vidéo est échantillonnée à deux images par seconde ; chaque image passe par une estimation de profondeur (Depth Anything), et chaque carte de profondeur devient un nuage de points horodaté, avec son nombre de points. Il faut un moteur d’image côté serveur ; sans lui, la page le dit."
      />
    </LabPage>
  );
};

export default CinematicReconstructionPage;
