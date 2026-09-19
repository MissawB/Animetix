import React, { useState, useRef } from 'react';
import { useTranslation } from 'react-i18next';
import { motion, AnimatePresence } from 'framer-motion';
import { Mic, Upload, CheckCircle, AlertCircle, ChevronRight } from 'lucide-react';
import { WaveformVisualizer } from '../../features/labs/components/WaveformVisualizer';
import { useVoiceCloning } from '../../features/labs/hooks/useVoiceCloning';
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
  LAB_BTN_GHOST,
  LabWait,
} from './components/shared/LabKit';

const VoiceLabPage: React.FC = () => {
  const { t } = useTranslation();
  const { data: availability } = useLabsAvailability();
  const unavailable = isLabUnavailable(availability, 'voice-lab');
  const [text, setText] = useState('');
  const [audioFile, setAudioFile] = useState<File | null>(null);
  const [isRecording, setIsRecording] = useState(false);
  const [stream, setStream] = useState<MediaStream | null>(null);
  const mediaRecorderRef = useRef<MediaRecorder | null>(null);
  const chunksRef = useRef<Blob[]>([]);

  const { clone, loading, result, error } = useVoiceCloning();

  const startRecording = async () => {
    try {
      const s = await navigator.mediaDevices.getUserMedia({ audio: true });
      setStream(s);
      setIsRecording(true);
      const mediaRecorder = new MediaRecorder(s);
      mediaRecorderRef.current = mediaRecorder;
      chunksRef.current = [];

      mediaRecorder.ondataavailable = (e) => {
        if (e.data.size > 0) {
          chunksRef.current.push(e.data);
        }
      };

      mediaRecorder.onstop = () => {
        const blob = new Blob(chunksRef.current, { type: 'audio/wav' });
        const file = new File([blob], 'recording.wav', { type: 'audio/wav' });
        setAudioFile(file);
        s.getTracks().forEach((track) => track.stop());
        setStream(null);
      };

      mediaRecorder.start();
    } catch (err) {
      console.error('Error accessing microphone:', err);
    }
  };

  const stopRecording = () => {
    if (mediaRecorderRef.current && isRecording) {
      mediaRecorderRef.current.stop();
      setIsRecording(false);
    }
  };

  const handleFileUpload = (e: React.ChangeEvent<HTMLInputElement>) => {
    if (e.target.files?.[0]) {
      setAudioFile(e.target.files[0]);
    }
  };

  const handleClone = async () => {
    if (!audioFile || !text) return;
    await clone({ text, audioFile, pitch: 0 });
  };

  return (
    <LabPage>
      <LabHeader
        code="Protocole · Voice"
        title="Clonage"
        accent="vocal"
        lede="Enregistre ou importe une voix de référence, écris un texte, et le moteur le prononce avec ce timbre. Rien d'autre à régler."
      />

      <div className="grid grid-cols-1 gap-8 lg:grid-cols-2">
        {/* Left Side: Source */}
        <section className="space-y-6">
          <LabPanel title="Source audio">
            <div className="relative flex aspect-video flex-col items-center justify-center overflow-hidden border-2 border-dotted border-surface-text/40 bg-surface-bg">
              <WaveformVisualizer stream={stream} isActive={isRecording} />

              {!isRecording && !audioFile && (
                <div className="p-6 text-center">
                  <div className="mx-auto mb-4 flex h-16 w-16 items-center justify-center rounded-[2px] border-2 border-surface-text">
                    <Mic className="h-8 w-8 text-accent-ink" aria-hidden="true" />
                  </div>
                  <p className="text-sm text-surface-muted">
                    Enregistre ou importe une voix de référence
                  </p>
                </div>
              )}

              {audioFile && !isRecording && (
                <div className="absolute inset-0 flex items-center justify-center bg-surface-bg/80 backdrop-blur-sm">
                  <div className="text-center">
                    <p className="mb-2 font-medium text-warning-ink">{audioFile.name}</p>
                    <button
                      onClick={() => setAudioFile(null)}
                      className="cursor-pointer border-none bg-transparent text-xs text-surface-muted underline hover:text-surface-text"
                    >
                      Retirer le fichier
                    </button>
                  </div>
                </div>
              )}
            </div>

            <div className="mt-6 grid grid-cols-2 gap-4">
              <button
                onClick={isRecording ? stopRecording : startRecording}
                className={
                  isRecording
                    ? 'inline-flex cursor-pointer animate-pulse items-center justify-center gap-2 rounded-[2px] border-none bg-shu p-4 font-manga text-sm font-black uppercase italic text-on-accent transition-colors'
                    : `${LAB_BTN_GHOST} justify-center p-4`
                }
              >
                <Mic className="h-4 w-4" aria-hidden="true" />
                {isRecording ? "Arrêter l'enregistrement" : "Démarrer l'enregistrement"}
              </button>

              <label htmlFor="audio-upload" className={`${LAB_BTN_GHOST} justify-center p-4`}>
                <Upload className="h-4 w-4" aria-hidden="true" />
                Importer un fichier
                <input
                  id="audio-upload"
                  aria-label="Importer un fichier audio"
                  type="file"
                  accept="audio/*"
                  onChange={handleFileUpload}
                  className="hidden"
                />
              </label>
            </div>
          </LabPanel>
        </section>

        {/* Right Side: Synthesis */}
        <section className="space-y-6">
          {unavailable ? (
            <LabPanel title="Réglages de synthèse">
              <LabEmpty
                icon={<Mic className="h-16 w-16" aria-hidden="true" />}
                title={t('labs.voice_lab.unavailable_title', 'Clonage vocal — indisponible')}
                hint={
                  availability?.['voice-lab']?.reason ??
                  "Aucun moteur d'inférence configuré ne sert ce laboratoire."
                }
              />
            </LabPanel>
          ) : (
            <LabPanel title="Le texte" corner="XTTS, sans réglage">
              <div className="space-y-6">
                <div>
                  <label htmlFor="target-text" className={`${LAB_LABEL} mb-2 block`}>
                    Texte cible
                  </label>
                  <textarea
                    id="target-text"
                    aria-label="Texte cible à synthétiser"
                    value={text}
                    onChange={(e) => setText(e.target.value)}
                    placeholder="Écris le texte à synthétiser…"
                    className={`${LAB_INPUT} h-32 resize-none`}
                  />
                </div>

                <button
                  onClick={handleClone}
                  disabled={loading || !audioFile || !text}
                  className={LAB_CTA}
                >
                  {loading ? (
                    <div className="h-6 w-6 animate-spin rounded-full border-2 border-surface-text/50 border-t-transparent" />
                  ) : (
                    <>
                      Synthétiser
                      <ChevronRight className="h-5 w-5" aria-hidden="true" />
                    </>
                  )}
                </button>
                <LabWait active={loading} />
              </div>
            </LabPanel>
          )}

          {/* Result Area */}
          {!unavailable && (
            <AnimatePresence>
              {(result || error) && (
                <motion.div
                  initial={{ opacity: 0, scale: 0.95 }}
                  animate={{ opacity: 1, scale: 1 }}
                  exit={{ opacity: 0, scale: 0.95 }}
                  className={`border-l-[3px] pl-6 py-2 ${error ? 'border-shu' : 'border-warning-ink'}`}
                >
                  {error ? (
                    <div className="flex items-center gap-4 text-accent-ink">
                      <AlertCircle className="h-8 w-8" aria-hidden="true" />
                      <div>
                        <h3 className="font-bold">Échec de la synthèse</h3>
                        <p className="text-sm text-surface-muted">
                          Consulte les journaux du serveur pour le détail.
                        </p>
                      </div>
                    </div>
                  ) : (
                    <div className="flex items-center justify-between">
                      <div className="flex items-center gap-4 text-warning-ink">
                        <CheckCircle className="h-8 w-8" aria-hidden="true" />
                        <div>
                          <h3 className="font-bold">Synthèse prête</h3>
                          <p className="text-sm text-surface-muted">Écoute le résultat ci-contre</p>
                        </div>
                      </div>
                      <audio
                        controls
                        aria-label="Audio synthétisé"
                        className="h-10"
                        src={result?.audio_data}
                      >
                        <track kind="captions" />
                      </audio>
                    </div>
                  )}
                </motion.div>
              )}
            </AnimatePresence>
          )}
        </section>
      </div>

      <LabGuide
        steps={[
          {
            title: 'La référence',
            body: 'Enregistre ta voix au micro ou importe un fichier audio. Cet extrait sert de modèle de timbre pour la synthèse.',
          },
          {
            title: 'Le texte',
            body: "Écris ce que la voix doit dire, puis clique sur Synthétiser : l'IA prononce ton texte avec la voix de référence.",
          },
          {
            title: 'Le résultat',
            body: 'Écoute la synthèse dans le lecteur. Aucun réglage n’est exposé : le moteur prend le timbre tel quel.',
          },
        ]}
        note="Le moteur de synthèse (XTTS) prononce le texte en conditionnant sa voix sur l’extrait de référence, sans entraînement. Les anciens réglages de hauteur, de modèle et de taux d’index n’atteignaient pas le moteur : ils ont été retirés plutôt que laissés inertes."
      />
    </LabPage>
  );
};

export default VoiceLabPage;
