import React from 'react';
import { Link } from 'react-router-dom';
import { useTranslation } from 'react-i18next';
import { AnimatedPage } from '../../components/ui/AnimatedPage';
import { labs, creativeLabs, cognitionLabs, type LabEntry, type Shelf } from './labHubData';
import { SEAL_INKS, type SealInk } from './components/shared/LabKit';
import {
  useLabsAvailability,
  isLabUnavailable,
} from '../../features/labs/hooks/useLabsAvailability';

/**
 * Les labs (研) — la seule porte vers les ateliers d'IA du site.
 *
 * Trois registres : Création (image, son), Recherche (des moteurs à regarder
 * fonctionner) et Cognition (ce que le site comprend de vous et des œuvres).
 * Chaque lab est une fiche : un rectangle de papier à filet plein, le sceau du
 * lab en hanko dans l'encre de sa famille — shu pour la recherche, kin pour la
 * création, ai pour la cognition, les trois encres d'imprimeur du kit — et le
 * même kanji imprimé en filigrane, qui déborde du bord. Le nom, une phrase
 * reprise de la page du lab, et un tampon d'état quand il y a lieu :
 * « Indisponible » quand l'API de disponibilité dit qu'aucun moteur ne le
 * porte, « bientôt » quand sa matière n'existe pas encore. Rien d'inventé.
 *
 * Elle remplace les trois hubs d'avant (« Research Labs » en cartes vitrées,
 * « Creative Labs » en reliques flottantes, « Insight Labs » en constellation),
 * dont les adresses redirigent ici.
 */

const prose = 'text-[17px] leading-[1.65] text-surface-text max-w-[62ch]';
const sectionTitle =
  'font-manga font-black italic uppercase tracking-tight text-xl md:text-2xl text-surface-text';
const inlineLink = 'text-accent-ink underline underline-offset-4 decoration-1';

type T = ReturnType<typeof useTranslation>['t'];

/** La fiche d'un lab : hanko, nom, une phrase, filigrane, tampon d'état. */
const Card: React.FC<{ lab: LabEntry; ink: SealInk; t: T; word: string | null }> = ({
  lab,
  ink,
  t,
  word,
}) => {
  const color = SEAL_INKS[ink];
  return (
    <li className="flex flex-col">
      <Link
        to={lab.url}
        style={{ '--ink': color } as React.CSSProperties}
        className="relative flex flex-1 flex-col overflow-hidden rounded-[2px] border-2 border-surface-text bg-surface-card p-5 no-underline transition-colors hover:border-[var(--ink)] focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[var(--ink)]"
      >
        {/* Le filigrane : le sceau, grand, qui déborde du coin. */}
        <span
          aria-hidden
          className="pointer-events-none absolute -bottom-6 -right-3 select-none font-manga text-[6.5rem] font-black italic leading-none opacity-[0.09]"
          style={{ color }}
        >
          {lab.glyph}
        </span>
        {/* Le hanko : le sceau, petit, encré. */}
        <span
          aria-hidden
          className="inline-flex h-8 min-w-8 -rotate-3 items-center justify-center self-start rounded-[2px] border-2 px-1.5 font-manga text-sm font-black italic leading-none"
          style={{ borderColor: color, color }}
        >
          {lab.glyph}
        </span>
        {word && (
          <span className="absolute right-4 top-4 rotate-6 rounded-[2px] border-2 border-shu px-1.5 py-0.5 text-[11px] font-bold uppercase tracking-[0.1em] text-accent-ink">
            {word}
          </span>
        )}
        <span className="relative mt-5 font-manga text-xl font-black uppercase italic leading-none tracking-tight text-surface-text">
          {t(`lab_hub.labs.${lab.id}.title`, lab.title)}
        </span>
        <span className="relative mt-3 text-[15px] leading-snug text-surface-muted">
          {t(`lab_hub.labs.${lab.id}.desc`, lab.desc)}
        </span>
      </Link>
      {lab.catalogUrl && (
        <p className="mt-2 text-[15px]">
          <Link to={lab.catalogUrl} className={inlineLink}>
            {t('lab_hub.catalog_link', 'Le catalogue des univers')}
          </Link>
        </p>
      )}
    </li>
  );
};

/** Un registre : les fiches d'une famille, sur sa grille. */
const Register: React.FC<{
  entries: LabEntry[];
  ink: SealInk;
  t: T;
  state: (lab: LabEntry) => string | null;
}> = ({ entries, ink, t, state }) => (
  <ul className="mt-6 grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
    {entries.map((lab) => (
      <Card key={lab.id} lab={lab} ink={ink} t={t} word={state(lab)} />
    ))}
  </ul>
);

const LabHubPage: React.FC = () => {
  const { t } = useTranslation();
  const { data: availability } = useLabsAvailability();

  const state = (lab: LabEntry): string | null => {
    if (lab.soon) return t('lab_hub.state_soon', 'bientôt');
    if (isLabUnavailable(availability, lab.id))
      return t('lab_hub.state_unavailable', 'Indisponible');
    return null;
  };

  const shelves: { id: Shelf; label: string }[] = [
    { id: 'image', label: t('lab_hub.shelf_image', 'L’image') },
    { id: 'sound', label: t('lab_hub.shelf_sound', 'Le son') },
  ];

  return (
    <AnimatedPage>
      <div className="min-h-[calc(100vh-64px)] bg-surface-bg text-surface-text">
        <div className="max-w-5xl mx-auto px-6 py-14 md:py-20">
          <header className="mb-12">
            <div className="flex items-start gap-4">
              <span className="explore-stamp -rotate-2 mt-2 shrink-0" aria-hidden>
                研
              </span>
              <h1 className="font-manga font-black italic uppercase tracking-tighter text-4xl md:text-5xl lg:text-6xl leading-[0.95] max-w-[18ch] text-surface-text">
                {t('lab_hub.title', 'Les labs.')}
              </h1>
            </div>
            <p
              className={`mt-6 ${prose} text-lg md:text-xl leading-[1.55] text-surface-muted font-medium`}
            >
              {t(
                'lab_hub.intro',
                'Une trentaine d’ateliers d’IA, à essayer dans le navigateur. Chaque fiche dit ce que le lab fait ; quand un moteur manque, elle le dit aussi.',
              )}
            </p>
          </header>

          <div className="space-y-16">
            <section aria-labelledby="labs-creation">
              <h2 id="labs-creation" className={sectionTitle}>
                {t('lab_hub.creation.heading', 'Création')}
              </h2>
              <p className={`mt-3 ${prose} text-surface-muted`}>
                {t(
                  'lab_hub.creation.lede',
                  'Des moteurs qui transforment ce que vous apportez : une page, une image, une voix, un clip.',
                )}
              </p>
              {shelves.map((shelf) => (
                <div key={shelf.id} className="mt-8">
                  <h3 className="border-b border-dotted border-surface-text/40 pb-2 text-[15px] font-semibold text-surface-text">
                    {shelf.label}
                  </h3>
                  <Register
                    entries={creativeLabs.filter((lab) => lab.shelf === shelf.id)}
                    ink="kin"
                    t={t}
                    state={state}
                  />
                </div>
              ))}
            </section>

            <section aria-labelledby="labs-research">
              <h2 id="labs-research" className={sectionTitle}>
                {t('lab_hub.research.heading', 'Recherche')}
              </h2>
              <p className={`mt-3 ${prose} text-surface-muted`}>
                {t(
                  'lab_hub.research.lede',
                  'Des moteurs à regarder fonctionner, réglages en main.',
                )}
              </p>
              <Register entries={labs} ink="shu" t={t} state={state} />
            </section>

            <section aria-labelledby="labs-cognition">
              <h2 id="labs-cognition" className={sectionTitle}>
                {t('lab_hub.cognition.heading', 'Cognition')}
              </h2>
              <p className={`mt-3 ${prose} text-surface-muted`}>
                {t(
                  'lab_hub.cognition.lede',
                  'Ce que le site comprend de vous et des œuvres, et comment il le montre.',
                )}
              </p>
              <Register entries={cognitionLabs} ink="ai" t={t} state={state} />
            </section>

            <p className={`${prose} text-surface-muted`}>
              {t(
                'lab_hub.note',
                'Quand un moteur tourne pour vous, l’essai se paie en Berrix ; les prix sont sur la page qui leur est consacrée.',
              )}{' '}
              <Link to="/pricing/" className={inlineLink}>
                {t('lab_hub.note_link', 'Les Berrix')}
              </Link>
            </p>
          </div>
        </div>
      </div>
    </AnimatedPage>
  );
};

export default LabHubPage;
