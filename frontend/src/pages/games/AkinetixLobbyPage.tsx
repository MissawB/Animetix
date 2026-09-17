import React, { useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { useTranslation } from 'react-i18next';

/**
 * Akinetix, le lobby (読) : trois choix dans l'ordre — le mode, l'univers, la
 * difficulté — puis la partie. C'est une vraie séquence, d'où les numéros.
 * Même grammaire que la partie : tampon, titre-phrase, registre, tokens seuls.
 */

type Universe = 'Anime' | 'Manga' | 'Character';
type Mode = 'classique' | 'animinator' | 'quiz-who';
type Difficulty = 'Easy' | 'Normal' | 'Hard' | 'Impossible';

const prose = 'text-[17px] leading-[1.65] text-surface-text max-w-[62ch]';
const primaryButton =
  'inline-flex items-center justify-center rounded-[2px] bg-shu px-6 py-3.5 font-manga text-lg font-black uppercase italic text-on-accent hover:bg-shu-bright focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-accent-ink';
const chip = (on: boolean) =>
  `rounded-[2px] border-2 px-4 py-2 text-left text-[15px] font-semibold transition-colors ${
    on
      ? 'border-shu bg-shu text-on-accent'
      : 'border-surface-text/30 text-surface-text hover:border-surface-text'
  }`;

const Step: React.FC<{ n: number; title: string; children: React.ReactNode }> = ({
  n,
  title,
  children,
}) => (
  <section
    aria-labelledby={`akinetix-step-${n}`}
    className="grid gap-4 md:grid-cols-[11rem_minmax(0,1fr)]"
  >
    <h2
      id={`akinetix-step-${n}`}
      className="font-manga text-xl font-black uppercase italic tracking-tight text-surface-text"
    >
      <span className="mr-2 text-accent-ink">{n}</span>
      {title}
    </h2>
    <div>{children}</div>
  </section>
);

const AkinetixLobbyPage: React.FC = () => {
  const { t } = useTranslation();
  const navigate = useNavigate();
  const [mode, setMode] = useState<Mode>('classique');
  const [universe, setUniverse] = useState<Universe>('Anime');
  const [difficulty, setDifficulty] = useState<Difficulty>('Normal');

  const MODES: { key: Mode; label: string; desc: string; route: string }[] = [
    {
      key: 'classique',
      label: t('games.akinetix.lobby.mode_classic_label', 'L’IA devine'),
      desc: t(
        'games.akinetix.lobby.mode_classic_desc',
        'Pensez à une œuvre ou un personnage ; l’IA pose ses questions et tranche.',
      ),
      route: '/akinetix/play/',
    },
    {
      key: 'animinator',
      label: t('games.akinetix.lobby.mode_animinator_sub', 'Vous interrogez le génie'),
      desc: t(
        'games.akinetix.lobby.mode_animinator_desc',
        'Le génie a une œuvre en tête : posez vos questions librement pour la démasquer.',
      ),
      route: '/animinator/',
    },
    {
      key: 'quiz-who',
      label: t('games.akinetix.lobby.mode_quiz_who_label', 'Qui est-ce ?'),
      desc: t(
        'games.akinetix.lobby.mode_quiz_who_desc',
        'Un plateau de portraits, un secret : éliminez les têtes jusqu’à la bonne.',
      ),
      route: '/quiz-who/',
    },
  ];
  const UNIVERSES: { key: Universe; label: string }[] = [
    { key: 'Anime', label: 'Anime' },
    { key: 'Manga', label: 'Manga' },
    { key: 'Character', label: t('games.akinetix.lobby.universe_characters', 'Personnages') },
  ];
  const DIFFICULTIES: { key: Difficulty; label: string; sub: string }[] = [
    {
      key: 'Easy',
      label: t('games.akinetix.lobby.diff_easy', 'Facile'),
      sub: t('games.akinetix.lobby.diff_easy_sub', 'les très connus'),
    },
    {
      key: 'Normal',
      label: t('games.akinetix.lobby.diff_normal', 'Normal'),
      sub: t('games.akinetix.lobby.diff_normal_sub', 'grand public'),
    },
    {
      key: 'Hard',
      label: t('games.akinetix.lobby.diff_hard', 'Difficile'),
      sub: t('games.akinetix.lobby.diff_hard_sub', 'pour connaisseurs'),
    },
    {
      key: 'Impossible',
      label: t('games.akinetix.lobby.diff_impossible', 'Impossible'),
      sub: t('games.akinetix.lobby.diff_impossible_sub', 'pépites obscures'),
    },
  ];

  const launch = () => {
    const target = MODES.find((m) => m.key === mode);
    if (target) navigate(target.route, { state: { mediaType: universe, difficulty } });
  };

  const chosen = {
    mode: MODES.find((m) => m.key === mode)?.label ?? '',
    universe: UNIVERSES.find((u) => u.key === universe)?.label ?? '',
    difficulty: DIFFICULTIES.find((d) => d.key === difficulty)?.label ?? '',
  };

  return (
    <div className="min-h-[calc(100vh-64px)] bg-surface-bg text-surface-text">
      <div className="max-w-5xl mx-auto px-6 py-14 md:py-20">
        <header className="mb-12">
          <div className="flex items-start gap-4">
            <span className="explore-stamp -rotate-2 mt-2 shrink-0" aria-hidden>
              読
            </span>
            <h1 className="font-manga font-black italic uppercase tracking-tighter text-4xl md:text-5xl lg:text-6xl leading-[0.95] max-w-[18ch] text-surface-text">
              {t('games.akinetix.lobby.title', 'Akinetix.')}
            </h1>
          </div>
          <p
            className={`mt-6 ${prose} text-lg md:text-xl leading-[1.55] text-surface-muted font-medium`}
          >
            {t(
              'games.akinetix.lobby.subtitle',
              'Pensez à une œuvre ou à un personnage. L’IA pose ses questions et le devine — ou c’est vous qui interrogez le génie.',
            )}
          </p>
        </header>

        <div className="space-y-12">
          <Step n={1} title={t('games.akinetix.lobby.step_mode', 'Le mode')}>
            <ol className="max-w-3xl border-t-2 border-surface-text">
              {MODES.map((m) => (
                <li key={m.key} className="border-b border-dotted border-surface-text/40">
                  <button
                    type="button"
                    aria-pressed={mode === m.key}
                    aria-label={m.label}
                    onClick={() => setMode(m.key)}
                    className="grid w-full grid-cols-[1.5rem_minmax(0,1fr)] items-baseline gap-3 py-3 text-left"
                  >
                    <span
                      aria-hidden
                      className={`mt-1 h-4 w-4 rounded-full border-2 ${
                        mode === m.key ? 'border-shu bg-shu' : 'border-surface-text/50'
                      }`}
                    />
                    <span>
                      <span className="block text-[17px] font-semibold text-surface-text">
                        {m.label}
                      </span>
                      <span className="block text-[15px] text-surface-muted">{m.desc}</span>
                    </span>
                  </button>
                </li>
              ))}
            </ol>
          </Step>

          <Step n={2} title={t('games.akinetix.lobby.step_universe', 'L’univers')}>
            <div
              className="flex flex-wrap gap-3"
              role="group"
              aria-label={t('games.akinetix.lobby.step_universe', 'L’univers')}
            >
              {UNIVERSES.map((u) => (
                <button
                  key={u.key}
                  type="button"
                  aria-pressed={universe === u.key}
                  onClick={() => setUniverse(u.key)}
                  className={chip(universe === u.key)}
                >
                  {u.label}
                </button>
              ))}
            </div>
          </Step>

          <Step n={3} title={t('games.akinetix.lobby.step_difficulty', 'La difficulté')}>
            <div
              className="flex flex-wrap gap-3"
              role="group"
              aria-label={t('games.akinetix.lobby.step_difficulty', 'La difficulté')}
            >
              {DIFFICULTIES.map((d) => (
                <button
                  key={d.key}
                  type="button"
                  aria-pressed={difficulty === d.key}
                  onClick={() => setDifficulty(d.key)}
                  className={chip(difficulty === d.key)}
                >
                  {d.label}
                  <span
                    className={`ml-2 text-[13px] font-normal ${
                      difficulty === d.key ? 'text-on-accent' : 'text-surface-muted'
                    }`}
                  >
                    {d.sub}
                  </span>
                </button>
              ))}
            </div>
          </Step>

          <div className="flex flex-wrap items-center gap-6 border-t-2 border-surface-text pt-8">
            <button type="button" onClick={launch} className={primaryButton}>
              {t('games.akinetix.lobby.launch', 'Lancer la partie')}
            </button>
            <p className="text-[15px] text-surface-muted">
              {t('games.akinetix.lobby.summary', '{{mode}}, {{universe}}, {{difficulty}}.', {
                mode: chosen.mode,
                universe: chosen.universe.toLowerCase(),
                difficulty: chosen.difficulty.toLowerCase(),
              })}
            </p>
          </div>
        </div>
      </div>
    </div>
  );
};

export default AkinetixLobbyPage;
