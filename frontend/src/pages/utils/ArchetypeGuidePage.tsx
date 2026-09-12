import React from 'react';
import { Link } from 'react-router-dom';
import { useTranslation } from 'react-i18next';
import { AnimatedPage } from '../../components/ui/AnimatedPage';
import { Backdrop, GROUND, SKY_W, Silhouette } from './guide/TokyoSkyline';
import { buildTowers } from './guide/gameTowers';

/**
 * « Comment marchent les jeux » — le skyline de Tokyo, une tour par jeu.
 *
 * Douze silhouettes dessinées à l'encre, posées sur l'eau de la baie. Survoler,
 * toucher ou tabuler jusqu'à une tour l'allume ; sa fiche — ce que vous faites,
 * ce que la machine fait, sur quoi ça tourne, ce que ça coûte — apparaît dans
 * le reflet, sous la ligne d'eau. Chaque ligne vient du code :
 *   - Akinetix / Expert : moteur classique par gain d'information, CPU, gratuit
 *     (`api/games/akinetix.py` ; `akinetix_rl.py` sert le MÊME moteur) ;
 *   - le Paradoxe : LLM + logique (Z3 absent en prod → comparaison simple) ;
 *   - la Forge : LLM + FLUX.1-schnell + XTTS-v2 ;
 *   - Vision Quest : CLIP compare votre proposition à l'image, en Berrix ;
 *   - Versus Battle : le modèle raconte le combat, en Berrix ;
 *   - Blindtest, Emoji, Défi du jour, Duel, Code Manga, Undercover : le
 *     catalogue et de la logique, sans IA (emojis calculés hors ligne).
 * Rien n'ondule sous `prefers-reduced-motion`.
 */

const prose = 'text-[17px] leading-[1.65] text-surface-text max-w-[62ch]';
const sectionTitle =
  'font-manga font-black italic uppercase tracking-tight text-xl md:text-2xl text-surface-text';
const inlineLink = 'text-accent-ink underline underline-offset-4 decoration-1';

const ArchetypeGuidePage: React.FC = () => {
  const { t } = useTranslation();
  const [active, setActive] = React.useState('akinetix');
  const [still] = React.useState(() =>
    Boolean(window.matchMedia?.('(prefers-reduced-motion: reduce)')?.matches),
  );

  const towers = buildTowers(t);

  const current = towers.find((tw) => tw.key === active) ?? towers[1];
  const ink = 'rgb(var(--color-text))';
  const paper = 'rgb(var(--color-bg))';
  const shu = 'rgb(var(--color-accent-ink))';
  const glow = 'rgb(var(--color-warning-ink))';

  const skyline = (interactive: boolean) => (
    <svg
      viewBox={`0 0 ${SKY_W} ${GROUND}`}
      className="block h-auto w-full min-w-[900px]"
      role={interactive ? 'group' : undefined}
      aria-label={
        interactive ? t('guide.games.skyline_label', 'Le skyline : une tour par jeu') : undefined
      }
      aria-hidden={interactive ? undefined : true}
    >
      <defs>
        <pattern id="guide-grid" width="8" height="10" patternUnits="userSpaceOnUse">
          <rect x="2" y="2" width="3" height="4" fill={ink} />
        </pattern>
        <pattern id="guide-windows" width="8" height="10" patternUnits="userSpaceOnUse">
          <rect x="2" y="2" width="3" height="4" fill={glow} />
        </pattern>
      </defs>
      <Backdrop ink={ink} paper={paper} />
      {towers.map((tw) =>
        interactive ? (
          <g
            key={tw.key}
            role="button"
            tabIndex={0}
            aria-label={tw.name}
            aria-pressed={active === tw.key}
            className="cursor-pointer outline-none"
            onMouseEnter={() => setActive(tw.key)}
            onFocus={() => setActive(tw.key)}
            onClick={() => setActive(tw.key)}
            onKeyDown={(e) => {
              if (e.key === 'Enter' || e.key === ' ') {
                e.preventDefault();
                setActive(tw.key);
              }
            }}
            style={{ opacity: active === tw.key ? 1 : 0.82 }}
          >
            <Silhouette tower={tw} lit={active === tw.key} ink={ink} paper={paper} shu={shu} />
          </g>
        ) : (
          <g key={tw.key} style={{ opacity: active === tw.key ? 1 : 0.5 }}>
            <Silhouette tower={tw} lit={active === tw.key} ink={ink} paper={paper} shu={shu} />
          </g>
        ),
      )}
      <line
        x1="0"
        y1={GROUND - 0.75}
        x2={SKY_W}
        y2={GROUND - 0.75}
        stroke={ink}
        strokeWidth="1.5"
      />
    </svg>
  );

  return (
    <AnimatedPage>
      <div className="min-h-[calc(100vh-64px)] bg-surface-bg text-surface-text">
        <div className="max-w-5xl mx-auto px-6 pt-14 md:pt-20">
          <header className="mb-10">
            <div className="flex items-start gap-4">
              <span className="explore-stamp -rotate-2 mt-2 shrink-0" aria-hidden>
                型
              </span>
              <h1 className="font-manga font-black italic uppercase tracking-tighter text-4xl md:text-5xl lg:text-6xl leading-[0.95] max-w-[18ch] text-surface-text">
                {t('guide.games.title', 'Comment marchent les jeux.')}
              </h1>
            </div>
            <p
              className={`mt-6 ${prose} text-lg md:text-xl leading-[1.55] text-surface-muted font-medium`}
            >
              {t(
                'guide.games.intro',
                'Une tour par jeu. Survolez-en une : ce qu’elle fait s’écrit dans son reflet.',
              )}
            </p>
          </header>
        </div>

        {/* Le panorama, pleine largeur : le skyline, l'eau, le reflet et la fiche. */}
        <div className="overflow-x-auto">{skyline(true)}</div>

        <div
          className="relative overflow-hidden md:min-h-[34rem]"
          style={{
            background:
              'linear-gradient(to bottom, rgb(var(--color-text) / 0.10), rgb(var(--color-text) / 0.03) 45%, transparent)',
          }}
        >
          {/* Le reflet : le même skyline, renversé, estompé, qui ondule. */}
          <div
            aria-hidden
            className={`pointer-events-none hidden overflow-hidden md:block ${still ? '' : 'guide-ripple'}`}
            style={{
              transform: 'scaleY(-1)',
              transformOrigin: 'center',
              opacity: 0.22,
              filter: 'blur(1px)',
              // Le masque vit dans le repère local, donc renversé avec lui :
              // « vers le haut » = opaque à la ligne d'eau, effacé vers le bas.
              maskImage: 'linear-gradient(to top, black, transparent 90%)',
              WebkitMaskImage: 'linear-gradient(to top, black, transparent 90%)',
            }}
          >
            {skyline(false)}
          </div>

          {/* La fiche du jeu, à l'endroit, posée sur l'eau. */}
          <div className="relative md:absolute md:inset-x-0 md:top-8">
            <div className="max-w-5xl mx-auto px-6 py-6">
              <section
                aria-live="polite"
                className="max-w-[48ch] px-4 py-4 [text-shadow:0_1px_0_rgb(var(--color-bg))]"
                style={{
                  background:
                    'radial-gradient(ellipse 80% 100% at 35% 50%, rgb(var(--color-bg) / 0.78), rgb(var(--color-bg) / 0.35) 55%, transparent 80%)',
                }}
              >
                <div className="flex items-start gap-3">
                  <span className="explore-stamp -rotate-2 mt-0.5 shrink-0" aria-hidden>
                    {current.stamp}
                  </span>
                  <h2 className={sectionTitle}>
                    <Link to={current.to} className="no-underline hover:text-accent-ink">
                      {current.name}
                    </Link>
                  </h2>
                </div>
                <p className="mt-3 text-[15px] leading-[1.6] text-surface-text">{current.lede}</p>
                <dl className="mt-4 border-t-2 border-surface-text text-[14px] leading-snug">
                  {current.rows.map((row) => (
                    <div
                      key={row.term}
                      className="flex items-baseline justify-between gap-6 border-b border-dotted border-surface-text/40 py-2"
                    >
                      <dt className="shrink-0 text-surface-muted">{row.term}</dt>
                      <dd className="text-right text-surface-text">{row.detail}</dd>
                    </div>
                  ))}
                </dl>
                <p className="mt-4 text-[15px]">
                  <Link to={current.to} className={inlineLink}>
                    {t('guide.games.play', 'Jouer')}
                  </Link>
                </p>
              </section>
            </div>
          </div>
        </div>

        <div className="max-w-5xl mx-auto px-6 pb-20 pt-10 md:pt-16">
          <div className="space-y-14">
            <section aria-labelledby="game-unwired">
              <h2 id="game-unwired" className={sectionTitle}>
                {t('guide.games.unwired.heading', 'Ce qui n’est pas encore branché')}
              </h2>
              <ul className={`mt-4 ${prose} list-disc space-y-3 pl-5`}>
                <li>
                  {t(
                    'guide.games.unwired.rl',
                    'Un agent par apprentissage par renforcement pour Akinetix existe dans le code, mais il n’est relié à rien : le mode « Expert » joue avec le moteur classique.',
                  )}
                </li>
                <li>
                  {t(
                    'guide.games.unwired.z3',
                    'Le solveur Z3 n’est pas installé sur le serveur : le Paradoxe se prouve par comparaison simple.',
                  )}
                </li>
                <li>
                  {t(
                    'guide.games.unwired.index',
                    'La recherche sémantique sur les textes n’a pas d’index en production ; seules les images et les couvertures en ont un.',
                  )}
                </li>
              </ul>
            </section>

            <p className={`${prose} text-[15px] text-surface-muted`}>
              {t('guide.games.links.lead', 'Pour jouer :')}{' '}
              <Link to="/games/hub/" className={inlineLink}>
                {t('guide.games.links.hub', 'le hub des jeux')}
              </Link>
              {t('guide.games.links.mid', ' ; pour ce que l’IA mesure d’elle-même :')}{' '}
              <Link to="/social/transparency/" className={inlineLink}>
                {t('guide.games.links.transparency', 'la page Transparence')}
              </Link>
              .
            </p>
          </div>
        </div>
      </div>

      <style>{`
        .guide-grid { opacity: 0.16; }
        .dark .guide-grid, [data-bs-theme="dark"] .guide-grid { opacity: 0.12; }
        .guide-win { opacity: 0; }
        .dark .guide-win, [data-bs-theme="dark"] .guide-win { opacity: 0.22; }
        .guide-win-lit, .dark .guide-win-lit, [data-bs-theme="dark"] .guide-win-lit { opacity: 0.95; }
        @keyframes guide-ripple {
          0% { transform: scaleY(-1) skewX(0deg); }
          50% { transform: scaleY(-1.02) skewX(0.5deg); }
          100% { transform: scaleY(-1) skewX(0deg); }
        }
        .guide-ripple { animation: guide-ripple 7s ease-in-out infinite; }
      `}</style>
    </AnimatedPage>
  );
};

export default ArchetypeGuidePage;
