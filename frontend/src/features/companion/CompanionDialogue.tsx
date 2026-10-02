import React, { useEffect, useRef, useState } from 'react';
import { useTranslation } from 'react-i18next';
import { useNavigate } from 'react-router-dom';
import { Maximize2, Send, Trash2 } from 'lucide-react';
import { useCompanionStore } from './companionStore';
import { MENTOR_IDS, isMentorId, mentorDesc, mentorName } from './mentors';

/** Au-delà, on prévient que le réveil du moteur peut prendre des minutes. */
const SLOW_AFTER_MS = 15_000;

/** Monté le temps de l'attente seulement : le délai repart de zéro à chaque
 *  message, sans état à remettre à zéro. */
const ThinkingNotice: React.FC<{ name: string }> = ({ name }) => {
  const { t } = useTranslation();
  const [slow, setSlow] = useState(false);

  useEffect(() => {
    const timer = setTimeout(() => setSlow(true), SLOW_AFTER_MS);
    return () => clearTimeout(timer);
  }, []);

  return (
    <div role="status" className="flex flex-col items-start gap-1">
      <p className="flex items-center gap-2 rounded-2xl rounded-tl-sm border border-surface-text/10 bg-surface-bg px-3.5 py-2.5 text-sm text-surface-muted">
        <span aria-hidden className="flex gap-1">
          <span className="h-1.5 w-1.5 animate-bounce rounded-full bg-shu" />
          <span className="h-1.5 w-1.5 animate-bounce rounded-full bg-shu [animation-delay:0.15s]" />
          <span className="h-1.5 w-1.5 animate-bounce rounded-full bg-shu [animation-delay:0.3s]" />
        </span>
        {t('companion.thinking', '{{name}} réfléchit…', { name })}
      </p>
      {slow && (
        <p className="px-1 text-xs text-surface-muted">
          {t(
            'companion.slow',
            'Au réveil du moteur, une réponse peut prendre jusqu’à trois minutes.',
          )}
        </p>
      )}
    </div>
  );
};

const iconButton =
  'rounded-lg p-2 text-surface-muted transition-colors hover:bg-surface-text/5 hover:text-surface-text focus-visible:outline focus-visible:outline-2 focus-visible:outline-warning-ink';

/**
 * Le panneau du mentor flottant, dans la grammaire de la page Nexus
 * Companion (sceau, tokens du thème : lisible en édition matin comme nuit).
 * Il remplace un panneau `slate`/`indigo` en dur, en anglais, qui offrait
 * quatre mentors dont un inconnu du backend et taisait les erreurs.
 */
const CompanionDialogue: React.FC = () => {
  const { t } = useTranslation();
  const navigate = useNavigate();
  const {
    history,
    isLoading,
    error,
    sendMessage,
    clearHistory,
    activeMentor,
    setMentor,
    customPersona,
    toggleOpen,
  } = useCompanionStore();
  const [input, setInput] = useState('');
  const endRef = useRef<HTMLDivElement>(null);

  const name = mentorName(t, activeMentor);
  // « Personnalisé » sans personnalité : le backend refuse (400). On le dit
  // ici et on renvoie vers la page où elle se définit.
  const needsPersona = activeMentor === 'custom' && !customPersona.trim();

  useEffect(() => {
    endRef.current?.scrollIntoView?.({ behavior: 'smooth', block: 'end' });
  }, [history, isLoading, error]);

  const openHub = () => {
    toggleOpen();
    navigate('/companion/chat/');
  };

  const handleSend = async (e: React.FormEvent) => {
    e.preventDefault();
    const message = input.trim();
    if (!message || isLoading || needsPersona) return;
    setInput('');
    await sendMessage(message);
  };

  return (
    <section
      aria-label={t('companion.kicker', 'Mentor')}
      className="flex h-full flex-col overflow-hidden rounded-2xl border border-surface-text/15 bg-surface-card text-surface-text shadow-2xl"
    >
      {/* En-tête : sceau, mentor actif, actions */}
      <header className="flex items-start gap-3 border-b border-surface-text/10 px-4 pb-3 pt-4">
        <span aria-hidden className="explore-stamp -rotate-2 shrink-0 text-base">
          伴
        </span>
        <div className="min-w-0 flex-1">
          <p className="text-[10px] font-black uppercase tracking-[0.3em] text-accent-ink">
            {t('companion.kicker', 'Mentor')}
          </p>
          <h2 className="truncate font-manga text-lg font-black uppercase italic leading-tight">
            {name}
          </h2>
          <p className="truncate text-xs text-surface-muted">{mentorDesc(t, activeMentor)}</p>
        </div>
        <div className="flex shrink-0">
          <button
            type="button"
            onClick={openHub}
            className={iconButton}
            aria-label={t('companion.open_hub', 'Ouvrir le Nexus Companion')}
            title={t('companion.open_hub', 'Ouvrir le Nexus Companion')}
          >
            <Maximize2 className="h-4 w-4" />
          </button>
          <button
            type="button"
            onClick={clearHistory}
            className={iconButton}
            aria-label={t('companion.clear', 'Effacer la conversation')}
            title={t('companion.clear', 'Effacer la conversation')}
          >
            <Trash2 className="h-4 w-4" />
          </button>
        </div>
      </header>

      {/* Choix du mentor */}
      <div className="border-b border-surface-text/10 px-4 py-2">
        <label className="flex items-center gap-3 text-[10px] font-black uppercase tracking-widest text-surface-muted">
          <span className="shrink-0">{t('companion.choose', 'Changer de mentor')}</span>
          <select
            value={activeMentor}
            onChange={(e) => isMentorId(e.target.value) && setMentor(e.target.value)}
            className="min-w-0 flex-1 rounded-lg border border-surface-text/15 bg-surface-bg px-2 py-1.5 text-xs font-bold normal-case tracking-normal text-surface-text outline-none transition-colors focus:border-warning-ink"
          >
            {MENTOR_IDS.map((id) => (
              <option key={id} value={id}>
                {mentorName(t, id)}
              </option>
            ))}
          </select>
        </label>
      </div>

      {/* Fil de la conversation */}
      <div
        className="custom-scrollbar flex-1 space-y-3 overflow-y-auto px-4 py-4"
        aria-live="polite"
      >
        {history.length === 0 && !isLoading && !error && (
          <p className="px-2 py-8 text-center text-sm text-surface-muted">
            {t('companion.empty', '{{name}} voit la page où tu es. Pose ta question.', { name })}
          </p>
        )}

        {history.map((msg, i) => (
          <div key={i} className={`flex ${msg.role === 'user' ? 'justify-end' : 'justify-start'}`}>
            <p
              className={`max-w-[85%] whitespace-pre-wrap rounded-2xl px-3.5 py-2.5 text-sm leading-relaxed ${
                msg.role === 'user'
                  ? 'rounded-tr-sm border border-surface-text/10 bg-surface-bg text-surface-text'
                  : 'rounded-tl-sm border border-shu/30 bg-surface-bg text-surface-text'
              }`}
            >
              <span className="sr-only">
                {msg.role === 'user' ? t('companion.you', 'Toi') : name} :{' '}
              </span>
              {msg.content}
            </p>
          </div>
        ))}

        {isLoading && <ThinkingNotice name={name} />}

        {error && !isLoading && (
          <p
            role="alert"
            className="rounded-xl border border-shu/30 bg-shu/10 px-3.5 py-2.5 text-xs font-bold text-accent-ink"
          >
            {error}
          </p>
        )}
        <div ref={endRef} />
      </div>

      {/* Saisie */}
      {needsPersona ? (
        <div className="border-t border-surface-text/10 px-4 py-3 text-xs text-surface-muted">
          <p>{t('companion.custom_needs_persona', 'Ce mentor n’a pas encore de personnalité.')}</p>
          <button
            type="button"
            onClick={openHub}
            className="mt-1 font-black uppercase tracking-widest text-accent-ink underline-offset-4 hover:underline"
          >
            {t('companion.custom_define', 'La définir dans le Nexus Companion')}
          </button>
        </div>
      ) : (
        <form onSubmit={handleSend} className="flex gap-2 border-t border-surface-text/10 p-3">
          <input
            type="text"
            value={input}
            onChange={(e) => setInput(e.target.value)}
            placeholder={t('companion.placeholder', 'Écrire à {{name}}…', { name })}
            aria-label={t('companion.placeholder', 'Écrire à {{name}}…', { name })}
            disabled={isLoading}
            className="min-w-0 flex-1 rounded-xl border border-surface-text/15 bg-surface-bg px-3 py-2.5 text-sm text-surface-text outline-none transition-colors placeholder:text-surface-muted focus:border-warning-ink disabled:opacity-60"
          />
          <button
            type="submit"
            disabled={isLoading || !input.trim()}
            aria-label={t('companion.send', 'Envoyer')}
            className="flex h-11 w-11 shrink-0 items-center justify-center rounded-xl bg-shu text-on-accent transition-colors hover:bg-shu-bright disabled:cursor-not-allowed disabled:opacity-50 focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-warning-ink"
          >
            <Send className="h-5 w-5" />
          </button>
        </form>
      )}
    </section>
  );
};

export default CompanionDialogue;
