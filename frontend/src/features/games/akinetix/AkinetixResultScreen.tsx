import React, { Suspense, lazy, useRef, useState } from 'react';
import { useTranslation } from 'react-i18next';
import { Link } from 'react-router-dom';
import { useReducedMotion } from 'framer-motion';
import { useThemeInk } from '../../../hooks/useThemeInk';
import type { AkinetixResult } from '../../../types';
import { largeCover } from './cover';

// three.js (~590 Ko) n'est chargé qu'à l'écran de fin, comme `GLBViewer`.
const ResultScene = lazy(() => import('./ResultScene'));

interface Props {
  result: AkinetixResult;
  onPlayAgain: () => void;
  /** Libellé d'une réponse (« Oui », « Plutôt non »…), celui de la partie. */
  answerLabel: (answer: string) => string;
}

const primaryButton =
  'inline-flex items-center justify-center rounded-[2px] bg-shu px-5 py-3 font-manga text-base font-black uppercase italic text-on-accent hover:bg-shu-bright focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-accent-ink';
const quietButton =
  'inline-flex items-center justify-center rounded-[2px] border-2 border-surface-text px-5 py-3 font-manga text-base font-black uppercase italic text-surface-text hover:bg-surface-text hover:text-surface-bg focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-accent-ink';

/** L'affiche en image simple : pendant le chargement de three.js, sans WebGL. */
const Poster: React.FC<{ image: string | null; title: string; seal: string }> = ({
  image,
  title,
  seal,
}) =>
  image ? (
    <img
      src={largeCover(image)}
      alt={title}
      className="mx-auto h-full max-h-[26rem] w-auto rounded-[2px] border-[6px] border-shu object-cover shadow-2xl"
    />
  ) : (
    <div
      aria-hidden
      className="mx-auto flex aspect-[230/325] h-full max-h-[26rem] items-center justify-center rounded-[2px] border-[6px] border-shu bg-surface-text font-manga text-7xl font-black text-shu"
    >
      {seal}
    </div>
  );

/**
 * L'écran de fin d'Akinetix. Avant le 2026-10-02, « C'est ça » relançait
 * aussitôt une partie : rien ne disait que l'IA avait trouvé. Deux sens :
 * l'IA a trouvé (見, « vu ») ou le joueur l'a battue (勝, « victoire »).
 */
const AkinetixResultScreen: React.FC<Props> = ({ result, onPlayAgain, answerLabel }) => {
  const { t } = useTranslation();
  const hostRef = useRef<HTMLDivElement>(null);
  const ink = useThemeInk(hostRef);
  const reducedMotion = !!useReducedMotion();
  const [webgl, setWebgl] = useState(true);

  const aiWon = result.winner === 'ai';
  const seal = aiWon ? '見' : '勝';
  const title = result.found?.title ?? result.target ?? '';
  const meta = [
    result.found?.year,
    result.found?.format,
    ...(result.found?.studios ?? []).slice(0, 2),
  ].filter(Boolean);

  return (
    <div ref={hostRef} className="min-h-[calc(100vh-64px)] bg-surface-bg text-surface-text">
      <div className="mx-auto grid max-w-6xl items-center gap-10 px-6 py-12 md:grid-cols-[minmax(0,1fr)_minmax(0,1fr)] md:py-16">
        {/* La scène */}
        <div className="relative h-[24rem] md:h-[34rem]">
          {webgl ? (
            <Suspense
              fallback={<Poster image={result.found?.image ?? null} title={title} seal={seal} />}
            >
              <ResultScene
                className="absolute inset-0 cursor-grab"
                image={result.found?.image ?? null}
                seal={seal}
                accent={ink.channels('accentInk')}
                gold={ink.channels('warningInk')}
                ink={ink.channels('text')}
                reducedMotion={reducedMotion}
                onUnavailable={() => setWebgl(false)}
              />
            </Suspense>
          ) : (
            <Poster image={result.found?.image ?? null} title={title} seal={seal} />
          )}
        </div>

        {/* Le texte */}
        <div>
          <div className="flex items-center gap-3">
            <span className="explore-stamp -rotate-2" aria-hidden>
              {seal}
            </span>
            <p className="text-[11px] font-black uppercase tracking-[0.3em] text-accent-ink">
              {aiWon
                ? t('games.akinetix.result.ai_kicker', 'L’IA a trouvé')
                : t('games.akinetix.result.player_kicker', 'Tu as battu l’IA')}
            </p>
          </div>

          <h1 className="mt-4 font-manga text-4xl font-black uppercase italic leading-[0.95] tracking-tighter md:text-6xl">
            {aiWon
              ? title
              : t('games.akinetix.result.player_title', 'L’IA donne sa langue au chat.')}
          </h1>

          {!aiWon && title && (
            <p className="mt-4 text-lg">
              {t('games.akinetix.result.player_target', 'Tu pensais à {{title}}.', { title })}
            </p>
          )}

          {meta.length > 0 && (
            <p className="mt-3 text-sm font-bold uppercase tracking-widest text-surface-muted">
              {meta.join(' · ')}
            </p>
          )}

          <p className="mt-6 text-[17px] leading-relaxed">
            {aiWon
              ? t('games.akinetix.result.ai_count', 'Trouvé en {{count}} questions.', {
                  count: result.questions,
                })
              : t('games.akinetix.result.player_count', 'Elle a séché après {{count}} questions.', {
                  count: result.questions,
                })}
            {result.rejected > 0 && (
              <>
                {' '}
                {t(
                  'games.akinetix.result.rejected',
                  '{{count}} proposition(s) refusée(s) en chemin.',
                  {
                    count: result.rejected,
                  },
                )}
              </>
            )}
          </p>

          {result.history.length > 0 && (
            <details className="mt-6 border-t-2 border-surface-text pt-3">
              <summary className="cursor-pointer text-[13px] font-black uppercase tracking-widest text-surface-muted hover:text-surface-text">
                {t('games.akinetix.result.trail', 'Le chemin des réponses')}
              </summary>
              <ol className="mt-3 max-h-60 overflow-y-auto text-[14px] leading-snug">
                {result.history.map((item, i) => (
                  <li
                    key={i}
                    className="grid grid-cols-[2rem_minmax(0,1fr)] gap-2 border-b border-dotted border-surface-text/40 py-2"
                  >
                    <span className="font-black text-surface-muted">{i + 1}.</span>
                    <span>
                      {item.q} <span className="text-accent-ink">{answerLabel(item.a)}</span>
                    </span>
                  </li>
                ))}
              </ol>
            </details>
          )}

          <div className="mt-8 flex flex-wrap gap-3">
            <button type="button" className={primaryButton} onClick={onPlayAgain}>
              {t('games.akinetix.result.play_again', 'Rejouer')}
            </button>
            {result.found?.detailPath && (
              <Link to={result.found.detailPath} className={quietButton}>
                {t('games.akinetix.result.see_card', 'Voir la fiche')}
              </Link>
            )}
          </div>
        </div>
      </div>
    </div>
  );
};

export default AkinetixResultScreen;
