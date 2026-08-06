import React from 'react';
import { useTranslation } from 'react-i18next';
import { Check, Crosshair, HelpCircle, Hourglass, MessageCircleQuestion, X } from 'lucide-react';

/**
 * Colonne d'action du duel « Qui est-ce ? ». Elle rend l'UN des cinq états
 * mutuellement exclusifs du tour : répondre à une question, attendre la réponse
 * adverse, spectateur, poser une question, ou attendre l'adversaire.
 *
 * Extraite de `QuizWhoDuelArenaPage` (audit dette 2026-08-06) : la page faisait
 * 667 lignes une fois formatée, au-dessus du plafond de 500.
 */

export interface QuizWhoPendingQuestion {
  name: string;
  text: string;
}

export interface QuizWhoPresetQuestion {
  attr: string;
  label: string;
}

export interface QuizWhoTurnControlsProps {
  /** Classes du panneau vitré, partagées avec le reste de l'arène. */
  panel: string;
  /** Vrai quand l'adversaire attend MA réponse à sa question. */
  awaitingMyAnswer: boolean;
  /** Question en vol, quel qu'en soit l'émetteur ; `null` si le tour est libre. */
  pending: QuizWhoPendingQuestion | null;
  isSpectator: boolean;
  yourTurn: boolean;
  questions: QuizWhoPresetQuestion[];
  customQ: string;
  onCustomQChange: (value: string) => void;
  onAsk: (attr: string) => void;
  onAskCustom: (e: React.FormEvent) => void;
  onAnswerCustom: (answer: 'OUI' | 'NON') => void;
  /** Nom de l'adversaire, absent tant qu'il n'a pas rejoint. */
  opponentName?: string;
  /** Carte de la dernière réponse, rendue par la page sous la colonne. */
  answerCard?: React.ReactNode;
}

export const QuizWhoTurnControls: React.FC<QuizWhoTurnControlsProps> = ({
  panel,
  awaitingMyAnswer,
  pending,
  isSpectator,
  yourTurn,
  questions,
  customQ,
  onCustomQChange,
  onAsk,
  onAskCustom,
  onAnswerCustom,
  opponentName,
  answerCard,
}) => {
  const { t } = useTranslation();

  return (
    <div className="lg:col-span-2 space-y-4">
      {awaitingMyAnswer && pending ? (
        <div className={`${panel} p-5 border-teal-400/50`}>
          <p className="text-[11px] font-black uppercase tracking-widest text-teal-300 mb-1 flex items-center gap-2">
            <MessageCircleQuestion className="w-4 h-4" />{' '}
            {t('games.quiz_who.asks_you', {
              defaultValue: '{{name}} te demande',
              name: pending.name,
            })}
          </p>
          <p className="text-xl font-black text-surface-text mb-4">« {pending.text} »</p>
          <div className="grid grid-cols-2 gap-3">
            <button
              onClick={() => onAnswerCustom('OUI')}
              className="py-3.5 rounded-xl bg-green-500 hover:bg-green-400 text-white font-black italic uppercase text-lg flex items-center justify-center gap-2"
            >
              <Check className="w-5 h-5" /> {t('games.quiz_who.yes', 'Oui')}
            </button>
            <button
              onClick={() => onAnswerCustom('NON')}
              className="py-3.5 rounded-xl bg-red-500 hover:bg-red-400 text-white font-black italic uppercase text-lg flex items-center justify-center gap-2"
            >
              <X className="w-5 h-5" /> {t('games.quiz_who.no', 'Non')}
            </button>
          </div>
          <p className="mt-2 text-[11px] text-surface-muted italic">
            {t('games.quiz_who.answer_honestly', "Réponds honnêtement d'après TON perso secret.")}
          </p>
        </div>
      ) : pending ? (
        <div className={`${panel} p-6 text-center`}>
          <Hourglass className="w-6 h-6 text-teal-300 mx-auto mb-2 animate-pulse" />
          <p className="text-sm font-bold text-surface-muted">
            {t('games.quiz_who.waiting_answer_from', {
              defaultValue: 'En attente de la réponse de {{name}}…',
              name: opponentName || t('games.quiz_who.the_opponent', "l'adversaire"),
            })}
          </p>
          <p className="text-[11px] text-surface-muted mt-1 italic">« {pending.text} »</p>
        </div>
      ) : isSpectator ? (
        <div
          className={`${panel} p-6 text-center text-surface-muted text-xs font-bold uppercase tracking-widest`}
        >
          {t('games.quiz_who.spectator_mode', 'Mode spectateur')}
        </div>
      ) : yourTurn ? (
        <div className={`${panel} p-4 space-y-3`}>
          <h3 className="text-[11px] font-black uppercase tracking-[0.2em] text-surface-muted flex items-center gap-2">
            <HelpCircle className="w-4 h-4" />{' '}
            {t('games.quiz_who.preset_questions', 'Questions préenregistrées')}
          </h3>
          <div className="grid sm:grid-cols-2 gap-2 max-h-52 overflow-y-auto pr-1 custom-scrollbar">
            {questions.map((q) => (
              <button
                key={q.attr}
                onClick={() => onAsk(q.attr)}
                className="text-left rounded-xl border-2 border-surface-text/10 hover:border-teal-400 hover:bg-teal-400/5 px-3 py-2 text-sm font-bold text-surface-text transition-all"
              >
                {q.label}
              </button>
            ))}
          </div>
          <form onSubmit={onAskCustom} className="flex gap-2 pt-2 border-t border-surface-text/5">
            <input
              value={customQ}
              onChange={(e) => onCustomQChange(e.target.value)}
              placeholder={t(
                'games.quiz_who.custom_q_placeholder',
                "Ta question perso — l'adversaire répond…",
              )}
              maxLength={120}
              aria-label={t('games.quiz_who.custom_q_aria', 'Question personnalisée')}
              className="flex-grow min-w-0 p-2.5 rounded-xl bg-surface-text/[0.04] border-2 border-surface-text/10 focus:border-teal-400 outline-none text-surface-text placeholder:text-surface-muted text-sm"
            />
            <button
              type="submit"
              disabled={!customQ.trim()}
              className="px-4 rounded-xl bg-teal-500 enabled:hover:bg-teal-400 text-white font-black uppercase text-xs disabled:opacity-40 disabled:cursor-not-allowed"
            >
              {t('games.quiz_who.ask', 'Demander')}
            </button>
          </form>
          <p className="text-[11px] text-surface-muted italic flex items-center gap-1 flex-wrap">
            {t('games.quiz_who.hint_click', 'Clique un portrait pour le')}{' '}
            <b className="text-surface-muted">{t('games.quiz_who.hint_cross', 'barrer')}</b>{' '}
            {t('games.quiz_who.hint_hover', '; survole puis')}{' '}
            <Crosshair className="inline w-3 h-3 text-teal-300" />{' '}
            {t('games.quiz_who.hint_for', 'pour')}{' '}
            <b className="text-surface-muted">{t('games.quiz_who.hint_accuse', 'accuser')}</b>.
          </p>
        </div>
      ) : (
        <div className={`${panel} p-6 text-center`}>
          <p className="text-xs font-bold uppercase tracking-widest text-surface-muted animate-pulse">
            {t('games.quiz_who.thinking', {
              defaultValue: '{{name}} réfléchit…',
              name: opponentName || t('games.quiz_who.the_opponent_cap', "L'adversaire"),
            })}
          </p>
        </div>
      )}
      {answerCard}
    </div>
  );
};
