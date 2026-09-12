import React from 'react';
import { useTranslation } from 'react-i18next';
import { BrandLogo } from '../../components/ui/BrandLogo';

interface MaintenancePageProps {
  message?: string | null;
  until?: string | null;
  onRetry?: () => void;
}

/** Une petite rafale : angle et flottement tirés au hasard, atteints en douceur. */
interface Gust {
  angle: number;
  dy: number;
  duration: number;
}

const randomBetween = (min: number, max: number) => min + Math.random() * (max - min);

/**
 * Page plein écran affichée aux visiteurs quand le mode maintenance est actif.
 * Rendue HORS du Layout (pas de navbar/footer).
 *
 * La scène : un magasin fermé. Un store à lames baissé, une affiche scotchée
 * dessus — papier le matin, noire la nuit, par les tokens, sans une couleur
 * en dur — et une lanterne 提灯 qui se balance au vent. Le vent est tiré au
 * hasard (angle, flottement, durée) à chaque rafale : jamais deux balancements
 * identiques, et rien ne bouge sous `prefers-reduced-motion`. Le « 503 »
 * reste, petit et en clair — c'est le vrai code HTTP, pas un décor.
 */
const MaintenancePage: React.FC<MaintenancePageProps> = ({ message, until, onRetry }) => {
  const { t, i18n } = useTranslation();
  const [gust, setGust] = React.useState<Gust>({ angle: 0, dy: 0, duration: 2000 });

  React.useEffect(() => {
    const reduced =
      typeof window !== 'undefined' &&
      window.matchMedia?.('(prefers-reduced-motion: reduce)')?.matches;
    if (reduced) return undefined;

    let timer: ReturnType<typeof setTimeout>;
    const blow = () => {
      const duration = randomBetween(1500, 3500);
      setGust({ angle: randomBetween(-4, 4), dy: randomBetween(-3, 3), duration });
      timer = setTimeout(blow, duration);
    };
    timer = setTimeout(blow, 600);
    return () => clearTimeout(timer);
  }, []);

  const untilLabel = React.useMemo(() => {
    if (!until) return null;
    const date = new Date(until);
    if (Number.isNaN(date.getTime())) return null;
    return new Intl.DateTimeFormat(i18n.language, {
      day: 'numeric',
      month: 'long',
      hour: '2-digit',
      minute: '2-digit',
    }).format(date);
  }, [until, i18n.language]);

  const swing: React.CSSProperties = {
    transform: `rotate(${gust.angle}deg) translateY(${gust.dy}px)`,
    transition: `transform ${gust.duration}ms cubic-bezier(0.45, 0, 0.55, 1)`,
    transformOrigin: 'top center',
  };

  return (
    <div className="relative min-h-screen overflow-hidden bg-surface-bg text-surface-text">
      {/* Le store : lames horizontales, une ombre d'encre entre chaque. */}
      <div
        aria-hidden
        className="absolute inset-0"
        style={{
          backgroundImage:
            'repeating-linear-gradient(to bottom, transparent 0 22px, rgb(var(--color-text) / 0.10) 22px 24px, rgb(var(--color-card) / 0.5) 24px 26px, transparent 26px 30px)',
        }}
      />
      {/* Le rail du bas. */}
      <div
        aria-hidden
        className="absolute inset-x-0 bottom-0 h-6 border-t-2"
        style={{
          backgroundColor: 'rgb(var(--color-text) / 0.12)',
          borderColor: 'rgb(var(--color-text) / 0.35)',
        }}
      />

      {/* La lanterne, suspendue en haut à droite, et sa lumière. */}
      <div
        aria-hidden
        className="pointer-events-none absolute right-[8%] top-0 select-none md:right-[14%]"
        style={swing}
      >
        {/* Sur petit écran la lanterne rétrécit et l'affiche descend sous elle. */}
        <div className="origin-top scale-[0.7] md:scale-100">
          <div
            className="mx-auto h-16 w-px md:h-24"
            style={{ backgroundColor: 'rgb(var(--color-text) / 0.6)' }}
          />
          <div
            className="absolute left-1/2 top-16 -z-10 h-[26rem] w-[26rem] -translate-x-1/2 -translate-y-1/3 rounded-full blur-3xl md:top-24"
            style={{
              background:
                'radial-gradient(closest-side, rgb(var(--color-warning-ink) / 0.35), rgb(var(--color-warning-ink) / 0.12) 45%, transparent 70%)',
            }}
          />
          <div className="mx-auto h-3 w-12 rounded-sm bg-surface-text" />
          <div
            className="relative mx-auto flex h-36 w-24 items-center justify-center rounded-[48%/22%] bg-shu shadow-xl"
            style={{
              backgroundImage:
                'repeating-linear-gradient(to bottom, transparent 0 13px, rgb(var(--color-bg) / 0.28) 13px 14px)',
            }}
          >
            <span className="text-5xl font-black leading-none text-on-accent">休</span>
          </div>
          <div className="mx-auto h-3 w-12 rounded-sm bg-surface-text" />
          <div
            className="mx-auto h-8 w-px"
            style={{ backgroundColor: 'rgb(var(--color-text) / 0.6)' }}
          />
        </div>
      </div>

      {/* L'affiche, scotchée de travers sur le store. */}
      <div className="relative flex min-h-screen items-start px-6 pb-20 pt-64 md:items-center md:py-20">
        <div
          className="relative mx-auto flex w-full max-w-[42ch] min-h-[34rem] -rotate-[1.5deg] flex-col bg-surface-card px-8 pb-8 pt-7 shadow-2xl md:min-h-[38rem]"
          style={{
            backgroundImage:
              'linear-gradient(160deg, rgb(var(--color-text) / 0.035), transparent 40%, rgb(var(--color-text) / 0.05))',
          }}
        >
          {/* Le filet imprimé, en retrait du bord comme sur une affiche. */}
          <span
            aria-hidden
            className="pointer-events-none absolute inset-2 border-2 border-surface-text"
          />
          {[
            '-left-3 -top-3 -rotate-45',
            '-right-3 -top-3 rotate-45',
            '-left-3 -bottom-3 rotate-45',
            '-right-3 -bottom-3 -rotate-45',
          ].map((pos) => (
            <span
              key={pos}
              aria-hidden
              className={`absolute h-4 w-12 ${pos}`}
              style={{ backgroundColor: 'rgb(var(--color-text) / 0.18)' }}
            />
          ))}

          <div className="relative border-b-[3px] border-surface-text pb-4">
            <p
              className="whitespace-nowrap text-3xl font-black leading-none tracking-[0.08em] text-surface-text md:text-4xl"
              aria-hidden
            >
              休業のお知らせ
            </p>
            <p className="mt-2 text-[12px] font-semibold uppercase tracking-[0.22em] text-surface-muted">
              {t('maintenance.notice_kind', 'Avis de fermeture temporaire')}
            </p>
          </div>

          <h1 className="relative mt-6 font-manga font-black italic uppercase tracking-tighter text-2xl md:text-3xl leading-[0.95] text-surface-text">
            {t('maintenance.title', 'Animetix ne paraît pas pour le moment.')}
          </h1>

          <p className="mt-6 text-[17px] leading-[1.65] text-surface-text">
            {message?.trim()
              ? message
              : t(
                  'maintenance.default_desc',
                  'Une pause technique est en cours ; vos parties, vos Berrix et vos créations restent en place.',
                )}
          </p>

          {untilLabel && (
            <p className="mt-4 text-[17px] leading-[1.65] text-surface-text">
              {t('maintenance.eta', {
                defaultValue: 'Retour estimé : {{date}}.',
                date: untilLabel,
              })}
            </p>
          )}

          {onRetry && (
            <button
              type="button"
              onClick={onRetry}
              className="mt-8 inline-flex self-start items-center justify-center rounded-[2px] border-2 border-surface-text px-5 py-2.5 font-manga text-sm font-black uppercase italic text-surface-text hover:bg-surface-text hover:text-surface-card focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-accent-ink"
            >
              {t('maintenance.retry', 'Réessayer')}
            </button>
          )}

          <div className="relative mt-auto flex items-end justify-between gap-4 pt-10">
            <p className="text-[13px] text-surface-muted">
              {t('maintenance.code_lead', 'Code')} <span>503</span>
              {t('maintenance.code_end', ' : service indisponible.')}
            </p>
            <div className="flex items-center gap-3">
              <BrandLogo className="h-7 w-auto" />
              <span
                aria-hidden
                className="flex h-12 w-12 -rotate-6 items-center justify-center rounded-full border-2 border-accent-ink text-xl font-black text-accent-ink"
              >
                休
              </span>
            </div>
          </div>
        </div>
      </div>
    </div>
  );
};

export default MaintenancePage;
