import React from 'react';
import { useTranslation } from 'react-i18next';
import { Check, Radio, RotateCcw, Skull } from 'lucide-react';
import type { CCard, CClue, SendAction } from './codeMangaTypes';

/**
 * Plateau de Code Manga : bandeau de tour/indice, saisie d'indice de l'espion,
 * grille 5×5 et bouton de relance.
 *
 * Extrait de `CodeMangaRoom` (audit dette 2026-08-06) : la page faisait 670
 * lignes une fois formatée, au-dessus du plafond de 500. Les tables de style de
 * carte descendent ici avec la grille, elles ne servaient qu'à elle.
 */

export interface CodeMangaBoardProps {
  /** Classes du panneau vitré, partagées avec le reste de la salle. */
  panel: string;
  grid: CCard[];
  turn: string;
  winner: string | null;
  clue: CClue | null;
  /** Libellé traduit de chaque équipe, indexé par sa clé. */
  teamLabel: Record<string, string>;
  myRole: string | null;
  isHost: boolean;
  /** Vrai quand c'est à cet espion de donner un indice. */
  iAmClueGiver: boolean;
  /** Vrai quand cet agent peut cliquer une carte. */
  iCanGuess: boolean;
  clueWord: string;
  onClueWordChange: (value: string) => void;
  clueNum: number;
  onClueNumChange: (value: number) => void;
  onGiveClue: (e: React.FormEvent) => void;
  onClickCard: (index: number) => void;
  sendAction: SendAction;
}

export const CodeMangaBoard: React.FC<CodeMangaBoardProps> = ({
  panel,
  grid,
  turn,
  winner,
  clue,
  teamLabel,
  myRole,
  isHost,
  iAmClueGiver,
  iCanGuess,
  clueWord,
  onClueWordChange,
  clueNum,
  onClueNumChange,
  onGiveClue,
  onClickCard,
  sendAction,
}) => {
  const { t } = useTranslation();

  // ── Card styling ────────────────────────────────────────────────────────
  const revealedBg: Record<string, string> = {
    blue: 'bg-blue-600 border-blue-300',
    red: 'bg-red-600 border-red-300',
    neutral: 'bg-amber-200/90 border-amber-100',
    assassin: 'bg-zinc-950 border-zinc-600',
  };
  const spyTint: Record<string, string> = {
    blue: 'border-blue-500/70 ring-1 ring-inset ring-blue-500/40',
    red: 'border-red-500/70 ring-1 ring-inset ring-red-500/40',
    neutral: 'border-amber-400/50',
    assassin: 'border-surface-text/60 ring-2 ring-inset ring-red-500/60',
  };
  const cardCls = (c: CCard) => {
    if (c.revealed || winner)
      return `${revealedBg[c.role] || 'bg-surface-text/10 border-surface-text/10'}`;
    if (myRole === 'spymaster' && c.role !== 'unknown')
      return `bg-surface-text/[0.03] ${spyTint[c.role] || 'border-surface-text/10'}`;
    return 'bg-surface-text/[0.04] border-surface-text/10';
  };

  return (
    <>
      {/* Turn / clue bar */}
      <div className={`${panel} p-4`}>
        {winner ? (
          <div
            className={`text-center rounded-xl py-3 border-2 ${winner === 'blue' ? 'border-blue-400 bg-blue-500/15 text-blue-200' : 'border-red-400 bg-red-500/15 text-red-200'}`}
          >
            <p className="font-black text-xl italic manga-font">
              {t('games.codemanga.room.winner_banner', {
                defaultValue: '🏆 Équipe {{name}} gagne !',
                name: teamLabel[winner],
              })}
            </p>
          </div>
        ) : (
          <div className="flex flex-wrap items-center justify-between gap-3">
            <span
              className={`inline-flex items-center gap-2 px-3 py-1.5 rounded-xl font-black uppercase text-xs tracking-widest ${turn === 'blue' ? 'bg-blue-500/20 text-blue-300' : 'bg-red-500/20 text-red-300'}`}
            >
              <Radio className="w-4 h-4 animate-pulse" />{' '}
              {t('games.codemanga.room.turn_badge', {
                defaultValue: 'Tour · Équipe {{name}}',
                name: teamLabel[turn],
              })}
            </span>
            {clue ? (
              <span className="text-surface-text font-bold">
                {t('games.codemanga.room.clue_label', 'Indice :')}{' '}
                <span className="text-indigo-300 font-black text-lg">{clue.word}</span> ·{' '}
                {clue.number}{' '}
                <span className="text-surface-muted text-xs">
                  (
                  {clue.guesses_left > 1
                    ? t('games.codemanga.room.guesses_left_plural', {
                        defaultValue: '{{count}} essais',
                        count: clue.guesses_left,
                      })
                    : t('games.codemanga.room.guesses_left', {
                        defaultValue: '{{count}} essai',
                        count: clue.guesses_left,
                      })}
                  )
                </span>
              </span>
            ) : (
              <span className="text-surface-muted text-xs italic">
                {t('games.codemanga.room.waiting_clue', "En attente de l'indice de l'espion…")}
              </span>
            )}
          </div>
        )}
      </div>

      {/* Clue input for the current spymaster */}
      {iAmClueGiver && (
        <form onSubmit={onGiveClue} className={`${panel} p-4 flex gap-2 items-center`}>
          <input
            value={clueWord}
            onChange={(e) => onClueWordChange(e.target.value)}
            placeholder={t('games.codemanga.room.clue_placeholder', 'Mot-indice…')}
            maxLength={24}
            aria-label={t('games.codemanga.room.clue_aria', 'Mot-indice')}
            className="flex-grow min-w-0 p-3 rounded-xl bg-surface-text/[0.04] border-2 border-indigo-500/40 focus:border-indigo-400 outline-none font-bold text-surface-text placeholder:text-surface-muted"
          />
          <select
            value={clueNum}
            onChange={(e) => onClueNumChange(Number(e.target.value))}
            aria-label={t('games.codemanga.room.number_aria', 'Nombre')}
            className="p-3 rounded-xl bg-surface-text/[0.06] border-2 border-surface-text/10 text-surface-text font-black"
          >
            {[1, 2, 3, 4, 5, 6, 7, 8, 9].map((n) => (
              <option key={n} value={n} className="bg-surface-card">
                {n}
              </option>
            ))}
          </select>
          <button
            type="submit"
            className="px-5 py-3 rounded-xl bg-indigo-500 hover:bg-indigo-400 text-white font-black italic uppercase text-sm"
          >
            {t('games.codemanga.room.clue_button', 'Indice')}
          </button>
        </form>
      )}
      {iCanGuess && (
        <p className="text-center text-[11px] font-bold uppercase tracking-widest text-indigo-300/70 -mt-1">
          {t('games.codemanga.room.your_turn_hint', 'À toi de deviner — clique une carte')}
        </p>
      )}
      {myRole === 'spymaster' && !winner && (
        <p className="text-center text-[11px] font-bold uppercase tracking-widest text-surface-muted -mt-1">
          {t(
            'games.codemanga.room.spymaster_hint',
            'Tu es espion — tu vois les couleurs (ne clique pas)',
          )}
        </p>
      )}

      {/* 5×5 grid */}
      <div className="grid grid-cols-5 gap-2">
        {grid.map((c, i) => {
          const clickable = iCanGuess && !c.revealed;
          return (
            <button
              key={i}
              onClick={() => onClickCard(i)}
              disabled={!clickable}
              className={`relative aspect-[4/3] rounded-xl border-2 overflow-hidden transition-all ${cardCls(c)} ${clickable ? 'cursor-pointer hover:scale-[1.03] hover:z-10' : 'cursor-default'} ${c.revealed ? '' : 'shadow-lg'}`}
            >
              {c.image && (
                <img
                  src={c.image}
                  alt=""
                  loading="lazy"
                  className={`absolute inset-0 w-full h-full object-cover ${c.revealed || winner ? 'opacity-25' : 'opacity-40'}`}
                />
              )}
              <div className="absolute inset-0 bg-gradient-to-t from-black/85 via-black/30 to-transparent" />
              <div className="relative h-full flex flex-col justify-end p-1.5">
                <span
                  className={`text-[9px] sm:text-[11px] font-black leading-tight line-clamp-3 ${(c.revealed || winner) && c.role === 'neutral' ? 'text-black' : 'text-surface-text'}`}
                >
                  {c.title}
                </span>
              </div>
              {(c.revealed || winner) && c.role === 'assassin' && (
                <Skull className="absolute top-1 right-1 w-4 h-4 text-red-500" />
              )}
              {c.revealed && (
                <Check className="absolute top-1 left-1 w-3.5 h-3.5 text-surface-text/80" />
              )}
            </button>
          );
        })}
      </div>

      {winner && isHost && (
        <button
          onClick={() => sendAction('back_to_lobby')}
          className="w-full py-3.5 rounded-2xl bg-indigo-500 hover:bg-indigo-400 text-white font-black italic uppercase tracking-wide flex items-center justify-center gap-2"
        >
          <RotateCcw className="w-5 h-5" /> {t('games.codemanga.room.replay_button', 'Rejouer')}
        </button>
      )}
    </>
  );
};
