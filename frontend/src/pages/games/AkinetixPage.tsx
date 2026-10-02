import React, { useState, useEffect, useRef } from 'react';
import { useLocation } from 'react-router-dom';
import { useTranslation } from 'react-i18next';
import { useAkinetixStore } from '../../features/games/stores/akinetixStore';
import { CardSkeleton } from '../../components/ui/Skeleton';
import AkinetixResultScreen from '../../features/games/akinetix/AkinetixResultScreen';

/**
 * Akinetix, la partie — l'interrogatoire (読). Une grande carte porte la
 * question du moteur ; deux sceaux ronds répondent oui / non, trois mots
 * plus bas nuancent ; à côté, le registre de ce que vous avez répondu. La
 * jauge « l'IA se rapproche » est la progression réelle du moteur (entropie
 * réduite, probabilité du meilleur candidat). Rien d'autre : ni journal
 * d'analyse, ni noyau à réinitialiser, ni cible qui tourne en fond.
 */

const prose = 'text-[17px] leading-[1.65] text-surface-text max-w-[62ch]';
const primaryButton =
  'inline-flex items-center justify-center rounded-[2px] bg-shu px-5 py-3 font-manga text-base font-black uppercase italic text-on-accent hover:bg-shu-bright focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-accent-ink disabled:cursor-not-allowed disabled:opacity-50';
const quietButton =
  'inline-flex items-center justify-center rounded-[2px] border-2 border-surface-text px-5 py-3 font-manga text-base font-black uppercase italic text-surface-text hover:bg-surface-text hover:text-surface-bg focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-accent-ink';
const wordButton =
  'text-accent-ink underline underline-offset-4 decoration-1 hover:text-surface-text';
const field =
  'w-full border-0 border-b-[3px] border-surface-text bg-transparent px-1 py-2 text-center text-xl font-semibold text-surface-text placeholder:text-surface-muted focus:border-accent-ink focus:outline-none';

const SEGMENTS = 8;

/** Les trois nuances : des sceaux d'encre, plus petits que oui / non. */
const NUANCES = [
  { key: 'PROBABLEMENT', jp: 'たぶん' },
  { key: 'PROBABLEMENT PAS', jp: 'たぶん違う' },
  { key: 'JE NE SAIS PAS', jp: 'わからない' },
] as const;

/** Le sceau d'une réponse, tel qu'il apparaît dans le registre. */
const answerMark = (a: string) => {
  if (a === 'OUI') return { glyph: '○', tone: 'text-warning-ink' };
  if (a === 'NON') return { glyph: '×', tone: 'text-accent-ink' };
  return { glyph: '~', tone: 'text-surface-muted' };
};

const AkinetixPage: React.FC = () => {
  const { t } = useTranslation();
  const {
    gameState,
    isLoading,
    error,
    loadGame,
    restartGame,
    submitAnswer,
    submitConfirmation,
    rejectGuess,
    result,
    playAgain,
  } = useAkinetixStore();
  const location = useLocation();
  const navState = location.state as { mediaType?: string; difficulty?: string } | null;
  const mediaType = navState?.mediaType;
  const difficulty = navState?.difficulty;
  const [naming, setNaming] = useState(false);
  const [actualTarget, setActualTarget] = useState('');
  const registerRef = useRef<HTMLOListElement>(null);

  useEffect(() => {
    // Arrivé depuis le lobby avec un univers choisi → nouvelle partie dans cet
    // univers ; sinon on reprend/charge la partie courante.
    if (mediaType) {
      restartGame(mediaType, difficulty);
    } else {
      loadGame();
    }
  }, [mediaType, difficulty, restartGame, loadGame]);

  // Le registre reste défilé sur la dernière réponse, sans bouger la page.
  useEffect(() => {
    const el = registerRef.current;
    if (el && typeof el.scrollTo === 'function') {
      el.scrollTo({ top: el.scrollHeight, behavior: 'smooth' });
    }
  }, [gameState?.history]);

  const answerLabel = (a: string) => {
    if (a === 'OUI') return t('games.akinetix.yes', 'Oui');
    if (a === 'NON') return t('games.akinetix.no', 'Non');
    if (a === 'PROBABLEMENT') return t('games.akinetix.probably', 'Plutôt oui');
    if (a === 'PROBABLEMENT PAS') return t('games.akinetix.probably_not', 'Plutôt non');
    return t('games.akinetix.dont_know', 'Je ne sais pas');
  };

  // La partie est finie et confirmée : l'écran de fin, jusqu'à « Rejouer ».
  if (result)
    return (
      <AkinetixResultScreen result={result} onPlayAgain={playAgain} answerLabel={answerLabel} />
    );

  if (isLoading)
    return (
      <div className="min-h-[calc(100vh-64px)] bg-surface-bg">
        <div className="max-w-5xl mx-auto px-6 py-14 md:py-20">
          <CardSkeleton />
        </div>
      </div>
    );

  if (error)
    return (
      <div className="min-h-[calc(100vh-64px)] bg-surface-bg text-surface-text">
        <div className="max-w-5xl mx-auto px-6 py-14 md:py-20">
          <div className="flex items-start gap-4">
            <span className="explore-stamp -rotate-2 mt-2 shrink-0" aria-hidden>
              読
            </span>
            <h1 className="font-manga font-black italic uppercase tracking-tighter text-4xl md:text-5xl leading-[0.95] max-w-[18ch] text-surface-text">
              {t('games.akinetix.failed_title', 'La partie n’a pas pu démarrer.')}
            </h1>
          </div>
          <p className={`mt-6 ${prose}`}>{error}</p>
          <button type="button" className={`mt-8 ${primaryButton}`} onClick={() => restartGame()}>
            {t('games.akinetix.restart', 'Recommencer')}
          </button>
        </div>
      </div>
    );

  if (!gameState) return null;

  const progress = Math.min(1, Math.max(0, gameState.confidence ?? 0));
  const lit = Math.round(progress * SEGMENTS);
  const questionNumber = gameState.history.length + 1;

  return (
    <div className="min-h-[calc(100vh-64px)] bg-surface-bg text-surface-text">
      <div className="max-w-5xl mx-auto px-6 py-14 md:py-20">
        <header className="mb-10 flex flex-wrap items-end justify-between gap-6">
          <div className="flex items-start gap-4">
            <span className="explore-stamp -rotate-2 mt-2 shrink-0" aria-hidden>
              読
            </span>
            <h1 className="font-manga font-black italic uppercase tracking-tighter text-4xl md:text-5xl leading-[0.95] text-surface-text">
              {gameState.gameOver
                ? t('games.akinetix.verdict_title', 'L’IA tranche.')
                : t('games.akinetix.question_num', 'Question {{num}}', { num: questionNumber })}
            </h1>
          </div>
          {!naming && (
            <div className="min-w-[14rem]">
              <div className="flex items-baseline justify-between text-[13px] text-surface-muted">
                <span>{t('games.akinetix.closing_in', 'L’IA se rapproche')}</span>
                <span className="tabular-nums font-semibold text-surface-text">
                  {Math.round(progress * 100)} %
                </span>
              </div>
              <div
                className="mt-1.5 flex gap-1"
                role="progressbar"
                aria-valuemin={0}
                aria-valuemax={100}
                aria-valuenow={Math.round(progress * 100)}
                aria-label={t('games.akinetix.closing_in', 'L’IA se rapproche')}
              >
                {Array.from({ length: SEGMENTS }, (_, i) => (
                  <span
                    key={i}
                    className={`h-3 flex-1 ${i < lit ? 'bg-warning-ink' : 'bg-surface-text/10'}`}
                  />
                ))}
              </div>
            </div>
          )}
        </header>

        <div className="grid gap-10 md:grid-cols-[minmax(0,1fr)_16rem] md:items-start">
          <div>
            <div className="flex min-h-[15rem] items-center justify-center border-[3px] border-double border-surface-text px-6 py-10 text-center md:px-12 md:py-14">
              {gameState.gameOver && !naming ? (
                <p className="font-manga text-4xl font-black italic uppercase leading-none tracking-tighter text-surface-text md:text-6xl">
                  {gameState.aiGuess}
                </p>
              ) : naming ? (
                <p className="text-2xl font-semibold leading-tight md:text-3xl">
                  {t('games.akinetix.who_really', 'À qui pensiez-vous, en vrai ?')}
                </p>
              ) : (
                <p className="text-2xl font-semibold leading-tight md:text-4xl">
                  «&nbsp;{gameState.currentQuestion}&nbsp;»
                </p>
              )}
            </div>

            {!gameState.gameOver && gameState.rejectedGuesses.length > 0 && (
              <p className={`mt-4 ${prose} text-surface-muted`}>
                {t('games.akinetix.ruled_out', 'Écarté :')}{' '}
                <span className="font-semibold text-surface-text">
                  {gameState.rejectedGuesses.join(', ')}
                </span>
                {typeof gameState.guessesLeft === 'number' && (
                  <>
                    {' — '}
                    {t('games.akinetix.guesses_left', {
                      count: gameState.guessesLeft,
                      defaultValue: '{{count}} proposition restante',
                      defaultValue_other: '{{count}} propositions restantes',
                    })}
                  </>
                )}
              </p>
            )}

            {!gameState.gameOver ? (
              <div className="mt-10">
                <div className="flex items-center justify-center gap-8 md:gap-14">
                  <button
                    type="button"
                    onClick={() => submitAnswer('OUI')}
                    className="flex h-32 w-32 -rotate-3 flex-col items-center justify-center rounded-full border-[6px] border-warning-ink text-warning-ink transition-colors hover:bg-warning-ink hover:text-surface-bg focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-4 focus-visible:outline-warning-ink md:h-40 md:w-40"
                  >
                    <span aria-hidden className="text-sm font-semibold">
                      はい
                    </span>
                    <span className="font-manga text-2xl font-black uppercase italic leading-none md:text-3xl">
                      {t('games.akinetix.yes', 'Oui')}
                    </span>
                  </button>
                  <button
                    type="button"
                    onClick={() => submitAnswer('NON')}
                    className="flex h-32 w-32 rotate-2 flex-col items-center justify-center rounded-full border-[6px] border-shu text-accent-ink transition-colors hover:bg-shu hover:text-on-accent focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-4 focus-visible:outline-accent-ink md:h-40 md:w-40"
                  >
                    <span aria-hidden className="text-sm font-semibold">
                      いいえ
                    </span>
                    <span className="font-manga text-2xl font-black uppercase italic leading-none md:text-3xl">
                      {t('games.akinetix.no', 'Non')}
                    </span>
                  </button>
                </div>
                <div className="mt-8 flex flex-wrap items-center justify-center gap-4 md:gap-6">
                  {NUANCES.map((n) => (
                    <button
                      key={n.key}
                      type="button"
                      onClick={() => submitAnswer(n.key)}
                      className="flex h-16 min-w-[9.5rem] flex-col items-center justify-center rounded-full border-[3px] border-surface-text px-6 text-surface-text transition-colors hover:bg-surface-text hover:text-surface-bg focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-4 focus-visible:outline-accent-ink"
                    >
                      <span aria-hidden className="text-[11px] font-semibold leading-none">
                        {n.jp}
                      </span>
                      <span className="mt-1 font-manga text-base font-black uppercase italic leading-none">
                        {answerLabel(n.key)}
                      </span>
                    </button>
                  ))}
                </div>
              </div>
            ) : naming ? (
              <form
                className="mx-auto mt-8 flex max-w-xl flex-col gap-6"
                onSubmit={(e) => {
                  e.preventDefault();
                  if (actualTarget.trim()) submitConfirmation(false, actualTarget);
                }}
              >
                <label id="akinetix-target-label" htmlFor="akinetix-target" className="sr-only">
                  {t('games.akinetix.target_aria', 'Le titre ou le nom exact')}
                </label>
                <input
                  id="akinetix-target"
                  aria-labelledby="akinetix-target-label"
                  type="text"
                  value={actualTarget}
                  onChange={(e) => setActualTarget(e.target.value)}
                  className={field}
                  placeholder={t('games.akinetix.target_placeholder', 'Le titre ou le nom exact…')}
                  autoFocus
                />
                <div className="flex flex-wrap items-center justify-center gap-4">
                  <button type="submit" className={primaryButton} disabled={!actualTarget.trim()}>
                    {t('games.akinetix.confirm_victory', 'Je le note')}
                  </button>
                  <button type="button" className={quietButton} onClick={() => setNaming(false)}>
                    {t('common.cancel', 'Annuler')}
                  </button>
                </div>
              </form>
            ) : (
              <div className="mt-8 flex flex-wrap items-center justify-center gap-4">
                <button
                  type="button"
                  className={primaryButton}
                  onClick={() => submitConfirmation(true)}
                >
                  {t('games.akinetix.its_right', 'C’est ça')}
                </button>
                <button
                  type="button"
                  className={quietButton}
                  onClick={async () => {
                    // Refuser relance le questionnement tant que le moteur a
                    // du budget ; on ne demande la cible qu'ensuite.
                    const resumed = await rejectGuess();
                    if (!resumed) setNaming(true);
                  }}
                >
                  {t('games.akinetix.ai_wrong', 'Non, l’IA se trompe')}
                </button>
              </div>
            )}
          </div>

          <aside aria-labelledby="akinetix-register">
            <h2
              id="akinetix-register"
              className="font-manga text-lg font-black uppercase italic tracking-tight text-surface-text"
            >
              {t('games.akinetix.register', 'Ce que vous avez répondu')}
            </h2>
            {gameState.history.length === 0 ? (
              <p className="mt-3 text-[15px] text-surface-muted">
                {t('games.akinetix.nothing_yet', 'Rien encore.')}
              </p>
            ) : (
              <ol
                ref={registerRef}
                className="mt-3 max-h-[26rem] overflow-y-auto border-t-2 border-surface-text text-[14px] leading-snug"
              >
                {gameState.history.map((item, i) => {
                  const mark = answerMark(item.a);
                  return (
                    <li
                      key={i}
                      className="grid grid-cols-[1.25rem_minmax(0,1fr)] gap-2 border-b border-dotted border-surface-text/40 py-2"
                    >
                      <span aria-hidden className={`font-black ${mark.tone}`}>
                        {mark.glyph}
                      </span>
                      <span>
                        <span className="text-surface-text">{item.q}</span>
                        <span className="ml-1.5 text-surface-muted">{answerLabel(item.a)}</span>
                      </span>
                    </li>
                  );
                })}
              </ol>
            )}
            <p className="mt-6 text-[15px]">
              <button type="button" className={wordButton} onClick={() => restartGame()}>
                {t('games.akinetix.restart_game', 'Recommencer une partie')}
              </button>
            </p>
          </aside>
        </div>
      </div>
    </div>
  );
};

export default AkinetixPage;
