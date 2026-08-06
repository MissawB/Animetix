import React from 'react';
import { useTranslation } from 'react-i18next';
import { RotateCcw, ArrowRight, ImageIcon, Loader2 } from 'lucide-react';
import { CardSkeleton } from '../../components/ui/Skeleton';
import { useCovertestGame } from './hooks/useCovertestGame';
import { CovertestSessionSummary } from './components/CovertestSessionSummary';
import { CovertestAttemptsLog } from './components/CovertestAttemptsLog';
import { CovertestGuessInput } from './components/CovertestGuessInput';

const PANEL = 'rounded-2xl border border-surface-text/10 bg-surface-card';
const SHU_CTA =
  'inline-flex items-center justify-center gap-2 rounded-xl bg-shu px-7 py-4 font-manga text-base font-black uppercase italic text-on-accent transition-colors hover:bg-shu-bright disabled:cursor-not-allowed disabled:opacity-50 focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-warning-ink cursor-pointer';

const CovertestPage: React.FC = () => {
  const { t } = useTranslation();
  const {
    gameState,
    loading,
    isGuessing,
    initializing,
    isSession,
    sessionLength,
    maxAttempts,
    round,
    totalScore,
    results,
    sessionOver,
    lastRound,
    guess,
    suggestions,
    showSug,
    setShowSug,
    guessValid,
    guesses,
    attemptsUsed,
    won,
    over,
    winningIdx,
    baseScore,
    roundScore,
    coverLoaded,
    setLoadedUrl,
    coverFilter,
    volumeOn,
    authorOn,
    bonusActive,
    bonusPending,
    bonusDone,
    volumeCorrect,
    authorCorrect,
    volumeGuess,
    setVolumeGuess,
    authorGuess,
    setAuthorGuess,
    advancing,
    onChange,
    submit,
    validateBonus,
    advance,
    navigate,
  } = useCovertestGame();

  if (initializing || (loading && !gameState)) {
    return (
      <div className="min-h-screen bg-surface-bg">
        <div className="max-w-3xl mx-auto px-6 py-16">
          <CardSkeleton />
        </div>
      </div>
    );
  }

  if (sessionOver) {
    return (
      <CovertestSessionSummary
        sessionLength={sessionLength}
        results={results}
        totalScore={totalScore}
        onNewSession={() => navigate('/covertest/')}
      />
    );
  }

  if (!gameState) return null;

  return (
    <div className="min-h-screen bg-surface-bg text-surface-text">
      <div className="max-w-6xl mx-auto px-6 py-12">
        {isSession && (
          <div className="mb-8 flex items-center justify-between gap-4">
            <span className="text-[11px] font-black uppercase tracking-widest text-surface-muted">
              {t('games.covertest.round_progress', {
                defaultValue: 'Manche {{round}}/{{total}}',
                round,
                total: sessionLength,
              })}
            </span>
            <div className="flex-1 h-2 rounded-full bg-surface-text/10 overflow-hidden">
              <div
                className="h-full rounded-full bg-[#FDB913] transition-all duration-500"
                style={{ width: `${((round - 1) / sessionLength) * 100}%` }}
              />
            </div>
            <span className="text-[11px] font-black uppercase tracking-widest text-warning-ink">
              {t('games.covertest.points_abbr', {
                defaultValue: '{{points}} pts',
                points: totalScore,
              })}
            </span>
          </div>
        )}

        <div className="grid grid-cols-1 lg:grid-cols-2 gap-12 items-center">
          {/* Cover */}
          <div className="relative group">
            <div className="relative rounded-2xl overflow-hidden shadow-2xl aspect-[2/3] bg-surface-card border border-surface-text/10">
              {/* eslint-disable-next-line jsx-a11y/no-noninteractive-element-interactions */}
              <img
                key={gameState.cover_url}
                src={gameState.cover_url}
                alt={t('games.covertest.cover_alt', 'Couverture mystère')}
                onLoad={() => setLoadedUrl(gameState.cover_url)}
                className={`w-full h-full object-cover transition-all duration-700 ${coverLoaded ? 'opacity-100' : 'opacity-0'}`}
                style={{ filter: coverFilter, transform: over ? 'scale(1.03)' : 'scale(1.08)' }}
                decoding="async"
              />
              {!coverLoaded && (
                <div className="absolute inset-0 grid place-items-center">
                  <Loader2 className="w-10 h-10 text-surface-muted animate-spin" />
                </div>
              )}
              {!over && coverLoaded && (
                <div className="absolute inset-0 flex items-center justify-center pointer-events-none">
                  <div className="bg-surface-bg/60 backdrop-blur-md px-5 py-3 rounded-full border border-surface-text/15 flex items-center gap-2 text-surface-text/80">
                    <ImageIcon className="w-5 h-5" />
                    <span className="text-xs font-black uppercase tracking-widest">
                      {t('games.covertest.blurred_cover', 'Couverture floutée')}
                    </span>
                  </div>
                </div>
              )}
            </div>
          </div>

          {/* Game */}
          <div className={`${PANEL} p-8 md:p-10`}>
            <h2 className="font-manga text-4xl font-black italic uppercase mb-2 tracking-tighter flex items-center gap-3 text-surface-text">
              <span className="explore-stamp -rotate-2" aria-hidden>
                隠
              </span>
              COVER <span className="text-accent-ink">QUEST</span>
            </h2>

            <div className="flex items-center gap-2 mb-8">
              {Array.from({ length: maxAttempts }).map((_, i) => (
                <span
                  key={i}
                  className={`h-2 flex-1 rounded-full transition-colors ${
                    i < attemptsUsed
                      ? won && i === winningIdx
                        ? 'bg-[#FDB913]'
                        : 'bg-shu/70'
                      : 'bg-surface-text/10'
                  }`}
                />
              ))}
            </div>

            {!over ? (
              <CovertestGuessInput
                guess={guess}
                onChange={onChange}
                submit={submit}
                suggestions={suggestions}
                showSug={showSug}
                setShowSug={setShowSug}
                guessValid={guessValid}
                isGuessing={isGuessing}
                maxAttempts={maxAttempts}
                attemptsUsed={attemptsUsed}
              />
            ) : bonusPending ? (
              <div className="p-6 rounded-2xl text-center border-2 bg-[#FDB913]/[0.06] border-warning-ink/40">
                <p className="font-manga font-black text-2xl italic text-warning-ink">
                  {t('games.covertest.found_points', {
                    defaultValue: '🎉 Trouvé ! +{{points}} pts',
                    points: baseScore,
                  })}
                </p>
                <p className="text-lg font-bold mt-2 text-surface-text">
                  {t('games.covertest.it_was', "C'était :")}{' '}
                  <span className="text-warning-ink">{gameState.secret_title}</span>
                </p>
                <div className="mt-5 pt-5 border-t border-surface-text/10 space-y-3 max-w-xs mx-auto text-left">
                  <p className="text-[11px] font-black uppercase tracking-widest text-warning-ink text-center">
                    {t('games.covertest.bonus_header', 'Bonus (+30 pts chacun)')}
                  </p>
                  {volumeOn && (
                    <input
                      type="number"
                      value={volumeGuess}
                      onChange={(e) => setVolumeGuess(e.target.value)}
                      placeholder={t('games.covertest.volume_placeholder', 'Numéro de tome')}
                      aria-label={t('games.covertest.volume_placeholder', 'Numéro de tome')}
                      className="w-full p-3 rounded-xl bg-surface-bg border border-surface-text/15 focus:border-warning-ink outline-none font-bold text-surface-text transition-colors placeholder:text-surface-muted/60"
                    />
                  )}
                  {authorOn && (
                    <input
                      value={authorGuess}
                      onChange={(e) => setAuthorGuess(e.target.value)}
                      placeholder={t('games.covertest.author_placeholder', 'Mangaka / auteur…')}
                      aria-label={t('games.covertest.author_aria', 'Mangaka')}
                      className="w-full p-3 rounded-xl bg-surface-bg border border-surface-text/15 focus:border-warning-ink outline-none font-bold text-surface-text transition-colors placeholder:text-surface-muted/60"
                    />
                  )}
                  <button onClick={validateBonus} className={`${SHU_CTA} w-full`}>
                    {t('games.covertest.validate_bonus', 'VALIDER LE BONUS')}
                  </button>
                </div>
              </div>
            ) : (
              <div
                className={`p-6 rounded-2xl text-center border-2 ${won ? 'bg-[#FDB913]/[0.06] border-warning-ink/40' : 'bg-shu/[0.06] border-shu/40'}`}
              >
                <p
                  className={`font-manga font-black text-2xl italic ${won ? 'text-warning-ink' : 'text-accent-ink'}`}
                >
                  {won
                    ? t('games.covertest.found_points', {
                        defaultValue: '🎉 Trouvé ! +{{points}} pts',
                        points: roundScore,
                      })
                    : t('games.covertest.missed', '😵 Raté !')}
                </p>
                <p className="text-lg font-bold mt-2 text-surface-text">
                  {t('games.covertest.it_was', "C'était :")}{' '}
                  <span className="text-warning-ink">{gameState.secret_title}</span>
                </p>
                {bonusActive && bonusDone && (
                  <div className="mt-2 space-y-1 text-sm font-black uppercase tracking-wide">
                    {volumeOn && (
                      <p className={volumeCorrect ? 'text-warning-ink' : 'text-accent-ink'}>
                        {volumeCorrect
                          ? t('games.covertest.volume_correct', 'Bon tome ! +30')
                          : t('games.covertest.volume_answer', {
                              defaultValue: 'Tome : n°{{volume}}',
                              volume: gameState.volume,
                            })}
                      </p>
                    )}
                    {authorOn && (
                      <p className={authorCorrect ? 'text-warning-ink' : 'text-accent-ink'}>
                        {authorCorrect
                          ? t('games.covertest.author_correct', 'Bon mangaka ! +30')
                          : t('games.covertest.author_answer', {
                              defaultValue: 'Mangaka : {{author}}',
                              author: gameState.author,
                            })}
                      </p>
                    )}
                  </div>
                )}
                <button onClick={advance} disabled={advancing} className={`${SHU_CTA} mt-6`}>
                  {isSession ? (
                    <>
                      {lastRound
                        ? t('games.covertest.see_result', 'Voir le résultat')
                        : t('games.covertest.next_round', 'Manche suivante')}{' '}
                      <ArrowRight className="w-5 h-5" />
                    </>
                  ) : (
                    <>
                      <RotateCcw className="w-5 h-5" /> {t('games.covertest.replay', 'Rejouer')}
                    </>
                  )}
                </button>
              </div>
            )}

            <CovertestAttemptsLog guesses={guesses} />
          </div>
        </div>
      </div>
    </div>
  );
};

export default CovertestPage;
