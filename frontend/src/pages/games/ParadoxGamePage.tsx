import React, { useEffect } from 'react';
import { Link } from 'react-router-dom';
import { useTranslation } from 'react-i18next';
import { Target, Trophy, RotateCcw, AlertTriangle, Lock, Zap } from 'lucide-react';
import { useParadoxStore } from '../../features/games/stores/paradoxStore';

const PANEL = 'rounded-2xl border border-surface-text/10 bg-surface-card';
const SHU_CTA =
  'inline-flex items-center justify-center gap-2 rounded-xl bg-shu px-6 py-4 font-manga text-base font-black uppercase italic text-on-accent transition-colors hover:bg-shu-bright disabled:cursor-not-allowed disabled:opacity-50 focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-warning-ink cursor-pointer';
const GHOST_BTN =
  'inline-flex items-center justify-center gap-2 rounded-xl border border-surface-text/15 px-6 py-4 font-black uppercase tracking-widest text-sm text-surface-muted transition-colors hover:border-warning-ink hover:text-surface-text cursor-pointer';

const ParadoxGamePage: React.FC = () => {
  const { t } = useTranslation();
  const { gameState, isLoading, error, errorKind, loadGame, submitGuess } = useParadoxStore();

  useEffect(() => {
    loadGame();
  }, [loadGame]);

  if (isLoading)
    return (
      <div className="min-h-screen bg-surface-bg text-center py-20 text-surface-text font-black animate-pulse uppercase tracking-[0.3em]">
        {t('games.paradox.loading', "Ouverture d'une faille temporelle...")}
      </div>
    );

  if (error && errorKind === 'auth') {
    return (
      <div className="min-h-screen bg-surface-bg flex justify-center items-center py-20 px-6">
        <div className={`${PANEL} border-warning-ink/40 text-center p-8 md:p-10 max-w-md`}>
          <Lock className="w-16 h-16 text-warning-ink mx-auto mb-6" />
          <h2 className="font-manga text-2xl font-black italic uppercase text-surface-text mb-4">
            {t('games.paradox.auth_required', 'CONNEXION REQUISE')}
          </h2>
          <p className="mb-8 font-bold text-surface-muted">{error}</p>
          <Link to="/auth/login/" className={`${SHU_CTA} mx-auto`}>
            {t('games.paradox.login', 'Se connecter')}
          </Link>
        </div>
      </div>
    );
  }

  if (error && errorKind === 'payment') {
    return (
      <div className="min-h-screen bg-surface-bg flex justify-center items-center py-20 px-6">
        <div className={`${PANEL} border-warning-ink/40 text-center p-8 md:p-10 max-w-md`}>
          <Zap className="w-16 h-16 text-warning-ink mx-auto mb-6" />
          <h2 className="font-manga text-2xl font-black italic uppercase text-surface-text mb-4">
            {t('games.paradox.insufficient_berrix', 'BERRIX INSUFFISANTS')}
          </h2>
          <p className="mb-8 font-bold text-surface-muted">{error}</p>
          <div className="flex gap-3 justify-center">
            <Link to="/power-station/" className={`${SHU_CTA} mx-auto`}>
              {t('games.paradox.recharge_berrix', 'Recharger des Berrix')}
            </Link>
            <button className={GHOST_BTN} onClick={loadGame}>
              {t('common.retry', 'Réessayer')}
            </button>
          </div>
        </div>
      </div>
    );
  }

  if (error) {
    return (
      <div className="min-h-screen bg-surface-bg flex justify-center items-center py-20 px-6">
        <div className={`${PANEL} border-shu/40 text-center p-8 md:p-10 max-w-md`}>
          <AlertTriangle className="w-16 h-16 text-accent-ink mx-auto mb-6" />
          <h2 className="font-manga text-2xl font-black italic uppercase text-accent-ink mb-4">
            {t('games.paradox.unstable_title', 'PARADOXE INSTABLE')}
          </h2>
          <p className="mb-8 font-bold text-surface-muted">{error}</p>
          <button className={SHU_CTA} onClick={loadGame}>
            {t('games.paradox.reset_flux', 'RÉINITIALISER LE FLUX')}
          </button>
        </div>
      </div>
    );
  }

  if (!gameState) return null;

  return (
    <div className="min-h-screen bg-surface-bg text-surface-text">
      <div className="max-w-7xl mx-auto px-6 py-16">
        <h1 className="font-manga text-5xl font-black italic uppercase mb-4 text-center tracking-tighter flex items-center justify-center gap-3 text-surface-text">
          <span className="explore-stamp -rotate-2" aria-hidden>
            逆
          </span>
          PARADOX <span className="text-accent-ink">INTRUDER</span>
        </h1>
        <p className="text-center text-surface-muted font-bold uppercase tracking-widest mb-12">
          {t('games.paradox.subtitle', 'Trois œuvres, un intrus : désignez-le')}
        </p>

        {gameState.gameOver ? (
          <div className="max-w-2xl mx-auto text-center">
            <div
              className={`${PANEL} ${gameState.isCorrect ? 'border-warning-ink/40' : 'border-shu/40'} p-8 md:p-10`}
            >
              {gameState.isCorrect ? (
                <Trophy className="w-20 h-20 text-warning-ink mx-auto mb-6 animate-bounce" />
              ) : (
                <AlertTriangle className="w-20 h-20 text-accent-ink mx-auto mb-6" />
              )}
              <h2 className="font-manga text-4xl font-black italic uppercase mb-4 text-surface-text">
                {gameState.isCorrect
                  ? t('games.paradox.solved_title', 'ANOMALIE RÉSOLUE !')
                  : t('games.paradox.lost_title', 'ANOMALIE INTACTE')}
              </h2>
              <p className="text-xl mb-6 text-surface-muted">
                {gameState.isCorrect
                  ? t(
                      'games.paradox.solved_desc',
                      "Vous avez démasqué l'intrus avec une précision chirurgicale.",
                    )
                  : t(
                      'games.paradox.lost_desc',
                      "Ce n'était pas l'anomalie. Elle se cachait ailleurs.",
                    )}
              </p>
              {gameState.answer && (
                <p className="mb-2 text-xs font-black uppercase tracking-widest text-surface-muted">
                  {t('games.paradox.intruder_was', "L'intrus était")}
                </p>
              )}
              {gameState.answer && (
                <p className="font-manga text-2xl font-black italic uppercase text-accent-ink mb-6">
                  {gameState.answer}
                </p>
              )}
              {gameState.reasoning && (
                <p className="mb-8 text-sm text-surface-muted border-l-2 border-surface-text/15 pl-4 text-left">
                  <span className="block text-[10px] font-black uppercase tracking-widest mb-1">
                    {t('games.paradox.reasoning_label', 'Raisonnement')}
                  </span>
                  {gameState.reasoning}
                </p>
              )}
              <button className={`${SHU_CTA} mx-auto`} onClick={loadGame}>
                <RotateCcw className="w-5 h-5" /> {t('games.paradox.replay', 'REJOUER')}
              </button>
            </div>
          </div>
        ) : (
          <>
            {gameState.scenario && (
              <div className={`${PANEL} max-w-3xl mx-auto mb-12 p-6 md:p-8`}>
                <p className="text-[10px] font-black uppercase tracking-[0.3em] text-accent-ink mb-3">
                  {t('games.paradox.scenario_label', 'Le paradoxe')}
                </p>
                <p className="text-lg leading-relaxed text-surface-text">{gameState.scenario}</p>
              </div>
            )}
            <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-4 gap-8">
              {gameState.items.map((item) => (
                <div
                  key={item.id}
                  onClick={() => submitGuess(item.id)}
                  onKeyDown={(e) => {
                    if (e.key === 'Enter' || e.key === ' ') {
                      submitGuess(item.id);
                    }
                  }}
                  role="button"
                  tabIndex={0}
                  aria-label={t('games.paradox.select_item', {
                    defaultValue: 'Sélectionner {{title}}',
                    title: item.title,
                  })}
                  className="group relative bg-surface-card rounded-2xl overflow-hidden shadow-xl cursor-pointer transition-all hover:scale-[1.03] border border-surface-text/10 hover:border-shu/60 focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-warning-ink"
                >
                  <img
                    src={item.image}
                    className="w-full h-80 object-cover grayscale group-hover:grayscale-0 transition-all duration-700"
                    alt={item.title}
                    loading="lazy"
                    decoding="async"
                  />
                  <div className="absolute inset-0 bg-gradient-to-t from-black via-transparent to-transparent opacity-60 group-hover:opacity-80 transition-opacity"></div>
                  <div className="absolute bottom-6 left-6 right-6 text-center">
                    <h3 className="font-manga text-surface-text font-black italic uppercase text-xl leading-none mb-2">
                      {item.title}
                    </h3>
                    <div className="flex items-center justify-center gap-2 text-accent-ink opacity-0 group-hover:opacity-100 transition-opacity">
                      <Target className="w-4 h-4" />
                      <span className="text-[10px] font-black uppercase">
                        {t('games.paradox.eliminate', "ÉLIMINER L'ANOMALIE")}
                      </span>
                    </div>
                  </div>
                </div>
              ))}
            </div>
          </>
        )}
      </div>
    </div>
  );
};

export default ParadoxGamePage;
