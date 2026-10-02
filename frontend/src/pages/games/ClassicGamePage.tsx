import React, { useEffect, useMemo, useRef, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import {
  resolveTyped,
  suggestTitles,
  type TitleItem,
} from '../../features/games/classic/suggestTitles';
import {
  Search,
  Trophy,
  RotateCcw,
  Flame,
  Gauge,
  Sparkles,
  ChevronRight,
  SlidersHorizontal,
  Flag,
} from 'lucide-react';
import { useTranslation } from 'react-i18next';
import { useClassicGame } from '../../features/games/hooks/useClassicGame';
import { AnimatedPage } from '../../components/ui/AnimatedPage';
import { CardSkeleton } from '../../components/ui/Skeleton';
import { classicGameService } from '../../features/games/services/classicService';
import type { ClassicGuess, ClassicHintKey } from '../../types';
import { StatusPill } from './components/StatusPill';
import { ClassicGuessTrail } from './components/ClassicGuessTrail';
import { ClassicHintsPanel } from './components/ClassicHintsPanel';
import { ClassicHowToPanel } from './components/ClassicHowToPanel';

const ClassicGamePage: React.FC = () => {
  const { t } = useTranslation();
  const {
    gameState,
    loading,
    handleGuess,
    isGuessing,
    revealHint,
    revealingHint,
    startGame,
    starting,
    giveUp,
    givingUp,
  } = useClassicGame();
  const navigate = useNavigate();
  const [guess, setGuess] = useState('');
  const [titles, setTitles] = useState<TitleItem[]>([]);
  const [confirmGiveUp, setConfirmGiveUp] = useState(false);
  const [showSug, setShowSug] = useState(false);
  const inputRef = useRef<HTMLInputElement>(null);

  // Le backend renvoie un palier de couleur par tentative selon la proximité
  // (danger = brûlant … secondary = glacial). On le traduit en « chaleur ».
  const HEAT: Record<string, { label: string; bar: string; chip: string; glow: string }> = {
    danger: {
      label: t('games.classic.game.heat.danger', 'Brûlant'),
      bar: 'bg-shu',
      chip: 'text-accent-ink bg-shu/10',
      glow: 'shadow-[0_0_26px_-8px_rgba(232,68,43,0.75)]',
    },
    warning: {
      label: t('games.classic.game.heat.warning', 'Chaud'),
      bar: 'bg-kin',
      chip: 'text-warning-ink bg-kin/10',
      glow: '',
    },
    primary: {
      label: t('games.classic.game.heat.primary', 'Tiède'),
      bar: 'bg-surface-muted',
      // Gris sur gris : sous le seuil de contraste (axe, 2026-10-02).
      chip: 'text-surface-text border border-surface-text/20 bg-surface-bg',
      glow: '',
    },
    secondary: {
      label: t('games.classic.game.heat.secondary', 'Glacial'),
      bar: 'bg-surface-muted/50',
      chip: 'text-surface-text border border-surface-text/20 bg-surface-bg',
      glow: '',
    },
  };
  const heatOf = (g: ClassicGuess) => HEAT[g.color ?? 'secondary'] ?? HEAT.secondary;

  const HOW_TO = [
    {
      t: t('games.classic.game.how_to.step1.title', 'Devinez une œuvre'),
      d: t(
        'games.classic.game.how_to.step1.desc',
        "Tapez le titre d'un anime ou manga. L'autocomplétion vous aide à viser un titre valide du catalogue.",
      ),
    },
    {
      t: t('games.classic.game.how_to.step2.title', 'Lisez la chaleur'),
      d: t(
        'games.classic.game.how_to.step2.desc',
        'Chaque tentative révèle sa proximité avec l’œuvre mystère : plus c’est chaud, plus vous brûlez.',
      ),
    },
    {
      t: t('games.classic.game.how_to.step3.title', 'Débloquez des indices'),
      d: t(
        'games.classic.game.how_to.step3.desc',
        'Les indices que vous avez choisis se débloquent au fil de vos essais quand la piste se refroidit.',
      ),
    },
    {
      t: t('games.classic.game.how_to.step4.title', "Démasquez l'œuvre"),
      d: t(
        'games.classic.game.how_to.step4.desc',
        'Trouvez le titre exact pour remporter la manche et empocher l’XP.',
      ),
    },
  ];

  const HEAT_LEGEND: Array<{ key: keyof typeof HEAT; range: string }> = [
    { key: 'secondary', range: '0–40' },
    { key: 'primary', range: '40–70' },
    { key: 'warning', range: '70–90' },
    { key: 'danger', range: '90+' },
  ];

  // Catalogue des titres pour l'autocomplete (chargé une fois).
  useEffect(() => {
    let active = true;
    classicGameService
      .getTitles()
      .then((t) => {
        if (active) setTitles(t);
      })
      .catch(() => {});
    return () => {
      active = false;
    };
  }, []);

  // Dès la première lettre, dans les deux langues, sans les œuvres déjà
  // proposées (cf. `suggestTitles`, demande du 2026-10-02).
  // Dérivées, pas stockées : une saisie faite avant l'arrivée du catalogue
  // (ou avant le dernier essai) se met à jour sans attendre une autre touche.
  const guesses = gameState?.guesses;
  const suggestions = useMemo(
    () =>
      suggestTitles(
        titles,
        guess,
        (guesses ?? []).map((g) => g.title),
      ),
    [titles, guess, guesses],
  );
  const onChange = (val: string) => {
    setGuess(val);
    setShowSug(true);
  };

  const onGiveUp = async () => {
    setConfirmGiveUp(false);
    try {
      await giveUp();
    } catch {
      // Déjà signalé par un toast.
    }
  };

  const submit = async (value?: string) => {
    // Le titre anglais tapé en entier est ramené au titre du catalogue, le
    // seul que le serveur valide.
    const g = resolveTyped(titles, value ?? guess);
    if (!g || isGuessing) return;
    setShowSug(false);
    setGuess('');
    try {
      await handleGuess({ guess: g });
    } catch {
      // L'erreur (ex. titre hors catalogue) est déjà signalée par un toast.
    }
    inputRef.current?.focus();
  };

  const guessCount = gameState?.guesses?.length ?? 0;
  const hints = gameState?.hints;
  // The player picks which hints and in what order in the lobby; the backend
  // returns them already ordered, so we follow the object's key order.
  const hintKeys = (hints ? Object.keys(hints) : []) as ClassicHintKey[];
  const unlockedHints = hintKeys.filter((k) => hints?.[k]?.can_reveal).length;

  const replay = () =>
    startGame({
      mediaType: gameState?.mediaType,
      difficulty: gameState?.difficulty,
      // Pass the exact set (even empty, for Tryhard) so replays keep the config.
      hintConfig: hintKeys,
    });

  if (loading) {
    return (
      <div className="min-h-screen bg-surface-bg px-6 py-16">
        <div className="max-w-6xl mx-auto">
          <CardSkeleton />
        </div>
      </div>
    );
  }
  if (!gameState) return null;

  const over = gameState.gameOver;

  return (
    <AnimatedPage>
      <div className="min-h-screen bg-surface-bg text-surface-text px-6 py-12">
        <div className="max-w-6xl mx-auto">
          {/* ── Header ───────────────────────────────────────────── */}
          <header className="mb-10">
            <div className="flex items-center gap-3 mb-3">
              <span className="explore-stamp -rotate-2" aria-hidden>
                推
              </span>
              <span className="text-[11px] font-black uppercase tracking-[0.3em] text-accent-ink">
                {t('games.classic.game.badge', 'Déduction · Mode Classique')}
              </span>
            </div>
            <div className="flex flex-col lg:flex-row lg:items-end lg:justify-between gap-6">
              <div>
                <h1 className="text-5xl md:text-6xl font-black italic font-manga tracking-tighter uppercase leading-none text-surface-text">
                  {t('games.classic.game.title_part1', 'CLASSIC')}{' '}
                  <span className="text-accent-ink">
                    {t('games.classic.game.title_part2', 'QUEST')}
                  </span>
                </h1>
                <p className="mt-3 text-sm md:text-base font-bold text-surface-muted max-w-xl">
                  {t(
                    'games.classic.game.subtitle_prefix',
                    "Traquez l'œuvre mystère. Chaque tentative vous dit à quel point vous",
                  )}{' '}
                  <span className="text-accent-ink">
                    {t('games.classic.game.subtitle_highlight', 'brûlez')}
                  </span>
                  .
                </p>
              </div>
              {/* Status strip */}
              <div className="flex flex-wrap gap-2.5">
                <StatusPill
                  icon={Gauge}
                  label={t('games.classic.game.status_difficulty', 'Difficulté')}
                  value={gameState.difficulty ?? 'Normal'}
                />
                <StatusPill
                  icon={Search}
                  label={t('games.classic.game.status_attempts', 'Tentatives')}
                  value={String(guessCount)}
                />
                <StatusPill
                  icon={Sparkles}
                  label={t('games.classic.game.status_hints', 'Indices')}
                  value={`${unlockedHints}/${hintKeys.length}`}
                />
              </div>
            </div>
          </header>

          <div className="grid grid-cols-1 lg:grid-cols-3 gap-8">
            {/* ── Colonne jeu ────────────────────────────────────── */}
            <div className="lg:col-span-2 space-y-6">
              {!over ? (
                <div className="rounded-2xl border border-surface-text/10 bg-surface-card p-7 md:p-8">
                  <div className="flex items-center gap-2 text-[11px] font-black uppercase tracking-widest text-surface-muted mb-5">
                    <Flame className="w-4 h-4 text-warning-ink" />{' '}
                    {t('games.classic.game.launch_attempt', 'Lancez une tentative')}
                  </div>
                  <div className="relative">
                    <Search className="absolute left-5 top-1/2 -translate-y-1/2 w-5 h-5 text-surface-muted pointer-events-none" />
                    <input
                      ref={inputRef}
                      type="text"
                      value={guess}
                      onChange={(e) => onChange(e.target.value)}
                      onKeyDown={(e) => {
                        if (e.key === 'Enter') {
                          e.preventDefault();
                          submit();
                        }
                      }}
                      onFocus={() => {
                        setShowSug(true);
                      }}
                      onBlur={() => setTimeout(() => setShowSug(false), 150)}
                      placeholder={t('games.classic.game.input_placeholder', 'Entrez un titre…')}
                      aria-label={t('games.classic.game.input_aria', "Titre de l'œuvre à deviner")}
                      autoComplete="off"
                      disabled={isGuessing}
                      className="w-full pl-14 pr-4 py-4 md:py-5 rounded-xl bg-surface-bg border border-surface-text/15 focus:border-warning-ink outline-none font-bold text-base md:text-lg text-surface-text transition-colors placeholder:text-surface-muted disabled:opacity-50"
                    />
                    {showSug && suggestions.length > 0 && (
                      <ul
                        aria-label={t('games.classic.game.suggestions', 'Suggestions')}
                        className="absolute z-30 left-0 right-0 mt-2 bg-surface-card rounded-xl border border-surface-text/10 shadow-2xl overflow-hidden max-h-72 overflow-y-auto"
                      >
                        {suggestions.map((item) => (
                          <li key={item.title}>
                            <button
                              type="button"
                              onMouseDown={(e) => {
                                e.preventDefault();
                                submit(item.title);
                              }}
                              className="w-full text-left px-3 py-2 hover:bg-kin/10 text-surface-text transition-colors flex items-center gap-3"
                            >
                              {item.image ? (
                                <img
                                  src={item.image}
                                  alt=""
                                  loading="lazy"
                                  className="h-12 w-9 shrink-0 rounded-[3px] object-cover bg-surface-text/10"
                                />
                              ) : (
                                <span
                                  aria-hidden
                                  className="flex h-12 w-9 shrink-0 items-center justify-center rounded-[3px] bg-surface-text/10"
                                >
                                  <ChevronRight className="w-3.5 h-3.5 text-surface-muted" />
                                </span>
                              )}
                              <span className="min-w-0">
                                <span className="block truncate font-bold text-sm">
                                  {item.title}
                                </span>
                                {item.title_english && item.title_english !== item.title && (
                                  <span className="block truncate text-xs text-surface-muted">
                                    {item.title_english}
                                  </span>
                                )}
                              </span>
                            </button>
                          </li>
                        ))}
                      </ul>
                    )}
                  </div>
                  <button
                    type="button"
                    onClick={() => submit()}
                    disabled={!guess.trim() || isGuessing}
                    className="mt-4 w-full py-4 rounded-xl bg-shu hover:bg-shu-bright text-on-accent font-black italic font-manga uppercase tracking-wide transition-colors disabled:opacity-40 flex items-center justify-center gap-2 focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-warning-ink"
                  >
                    <Search className="w-5 h-5" />{' '}
                    {isGuessing
                      ? t('games.classic.game.submitting', 'ANALYSE…')
                      : t('games.classic.game.submit', 'ENVOYER')}
                  </button>
                  {/* Abandonner : rien ne le permettait avant le 2026-10-02. */}
                  <div className="mt-4 text-center text-sm">
                    {confirmGiveUp ? (
                      <p className="flex flex-wrap items-center justify-center gap-3">
                        <span className="text-surface-muted">
                          {t(
                            'games.classic.game.give_up_confirm',
                            'Abandonner et voir la réponse ?',
                          )}
                        </span>
                        <button
                          type="button"
                          onClick={onGiveUp}
                          disabled={givingUp}
                          className="font-black uppercase tracking-widest text-accent-ink underline underline-offset-4 disabled:opacity-50"
                        >
                          {t('games.classic.game.give_up_yes', 'Oui, abandonner')}
                        </button>
                        <button
                          type="button"
                          onClick={() => setConfirmGiveUp(false)}
                          className="font-black uppercase tracking-widest text-surface-muted underline underline-offset-4 hover:text-surface-text"
                        >
                          {t('games.classic.game.give_up_no', 'Continuer')}
                        </button>
                      </p>
                    ) : (
                      <button
                        type="button"
                        onClick={() => setConfirmGiveUp(true)}
                        className="inline-flex items-center gap-2 font-black uppercase tracking-widest text-surface-muted hover:text-accent-ink transition-colors"
                      >
                        <Flag className="w-4 h-4" />
                        {t('games.classic.game.give_up', 'Abandonner')}
                      </button>
                    )}
                  </div>
                </div>
              ) : gameState.gave_up ? (
                <div className="rounded-2xl border border-surface-text/15 bg-surface-card p-10 text-center">
                  {typeof gameState.secret_data?.image === 'string' && (
                    <img
                      src={gameState.secret_data.image}
                      alt={gameState.secret_title ?? ''}
                      className="mx-auto mb-5 h-44 w-auto rounded-md border-4 border-surface-text/80 object-cover shadow-xl"
                    />
                  )}
                  <h2 className="text-3xl font-black italic font-manga uppercase text-surface-text">
                    {t('games.classic.game.gave_up_title', 'Tu as abandonné')}
                  </h2>
                  <p className="mt-3 text-lg font-bold text-surface-text">
                    {t('games.classic.game.win_it_was', "C'était")}{' '}
                    <span className="text-accent-ink">{gameState.secret_title}</span>
                  </p>
                  <p className="mt-1 text-xs font-black uppercase tracking-widest text-surface-muted">
                    {t('games.classic.game.gave_up_after', {
                      defaultValue: 'Après {{count}} tentative{{plural}}',
                      count: guessCount,
                      plural: guessCount > 1 ? 's' : '',
                    })}
                  </p>
                  <div className="mt-7 flex flex-wrap items-center justify-center gap-3">
                    <button
                      type="button"
                      onClick={() => replay()}
                      disabled={starting}
                      className="inline-flex items-center gap-2 px-7 py-3.5 rounded-xl bg-shu hover:bg-shu-bright text-on-accent font-black italic font-manga uppercase tracking-wide transition-colors disabled:opacity-60 focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-warning-ink"
                    >
                      <RotateCcw className="w-5 h-5" />{' '}
                      {starting
                        ? t('games.classic.game.replay_loading', 'Nouvelle œuvre…')
                        : t('games.classic.game.replay', 'Rejouer')}
                    </button>
                    <button
                      type="button"
                      onClick={() => navigate('/game/classic/')}
                      className="inline-flex items-center gap-2 px-6 py-3.5 rounded-xl border border-surface-text/15 text-surface-text font-black italic font-manga uppercase tracking-wide hover:border-warning-ink hover:text-surface-text transition-colors"
                    >
                      <SlidersHorizontal className="w-5 h-5" />{' '}
                      {t('games.classic.game.settings', 'Réglages')}
                    </button>
                  </div>
                </div>
              ) : (
                <div className="rounded-2xl border border-warning-ink/50 bg-kin/[0.07] p-10 text-center">
                  <div className="w-20 h-20 mx-auto mb-5 rounded-2xl bg-kin flex items-center justify-center">
                    <Trophy className="w-11 h-11 text-on-accent" />
                  </div>
                  <h2 className="text-3xl font-black italic font-manga uppercase text-warning-ink">
                    {t('games.classic.game.win_title', 'Œuvre démasquée')}
                  </h2>
                  <p className="mt-3 text-lg font-bold text-surface-text">
                    {t('games.classic.game.win_it_was', "C'était")}{' '}
                    <span className="text-warning-ink">{gameState.secret_title}</span>
                  </p>
                  <p className="mt-1 text-xs font-black uppercase tracking-widest text-surface-muted">
                    {t('games.classic.game.win_solved_in', {
                      defaultValue: 'Résolu en {{count}} tentative{{plural}}',
                      count: guessCount,
                      plural: guessCount > 1 ? 's' : '',
                    })}
                  </p>
                  <div className="mt-7 flex flex-wrap items-center justify-center gap-3">
                    <button
                      type="button"
                      onClick={() => replay()}
                      disabled={starting}
                      className="inline-flex items-center gap-2 px-7 py-3.5 rounded-xl bg-shu hover:bg-shu-bright text-on-accent font-black italic font-manga uppercase tracking-wide transition-colors disabled:opacity-60 focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-warning-ink"
                    >
                      <RotateCcw className="w-5 h-5" />{' '}
                      {starting
                        ? t('games.classic.game.replay_loading', 'Nouvelle œuvre…')
                        : t('games.classic.game.replay', 'Rejouer')}
                    </button>
                    <button
                      type="button"
                      onClick={() => navigate('/game/classic/')}
                      className="inline-flex items-center gap-2 px-6 py-3.5 rounded-xl border border-surface-text/15 text-surface-text font-black italic font-manga uppercase tracking-wide hover:border-warning-ink hover:text-surface-text transition-colors"
                    >
                      <SlidersHorizontal className="w-5 h-5" />{' '}
                      {t('games.classic.game.settings', 'Réglages')}
                    </button>
                  </div>
                </div>
              )}

              {/* ── La piste (tentatives) ────────────────────────── */}
              <ClassicGuessTrail guesses={gameState.guesses} heatOf={heatOf} />
            </div>

            {/* ── Colonne latérale ───────────────────────────────── */}
            <div className="space-y-6">
              {/* Indices */}
              <ClassicHintsPanel
                hintKeys={hintKeys}
                hints={hints}
                guessCount={guessCount}
                onReveal={revealHint}
                revealing={revealingHint}
              />

              {/* Comment jouer */}
              <ClassicHowToPanel howTo={HOW_TO} heat={HEAT} heatLegend={HEAT_LEGEND} />
            </div>
          </div>
        </div>
      </div>
    </AnimatedPage>
  );
};

export default ClassicGamePage;
