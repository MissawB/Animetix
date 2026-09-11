import React from 'react';
import { useTranslation } from 'react-i18next';
import { Link } from 'react-router-dom';
import { AnimatedPage } from '../../components/ui/AnimatedPage';

/**
 * Page "À propos" — page publique requise (AdSense : transparence & confiance).
 * Texte FR par défaut inline ; traductions EN dans `public/locales` (legal.about.*).
 *
 * La page est écrite comme le colophon (奥付) d'un magazine : un bloc de faits
 * datés — depuis quand, tenu par qui, à quel prix, d'où viennent les données —
 * et quatre rubriques qui reprennent la carte réelle du site (les verbes du
 * tiroir de navigation), chacune liée à son hub. Tout ce qu'elle affirme est
 * vérifiable dans le dépôt : premier commit novembre 2025, douze jeux au hub,
 * catalogue MyAnimeList (Jikan) + AniList. Elle ne cite plus Neo4j : la base
 * de graphe n'existe plus, la page ne doit rien promettre qui ne tourne pas.
 */
const AboutPage: React.FC = () => {
  const { t } = useTranslation();

  const verbs: { title: string; to: string; body: string }[] = [
    {
      title: t('legal.about.verbs.play.title', 'Jouer'),
      to: '/games/hub/',
      body: t(
        'legal.about.verbs.play.body',
        'Douze jeux au hub : deviner un personnage en vingt questions, reconnaître un opening, retrouver un titre derrière des emojis, se défier en duel. Les jeux de logique se jouent sans compte.',
      ),
    },
    {
      title: t('legal.about.verbs.read.title', 'Lire'),
      to: '/media/manga/library/',
      body: t(
        'legal.about.verbs.read.body',
        'Un lecteur de manga avec sa bibliothèque, et des chapitres qu’on garde sur l’appareil pour lire hors-ligne.',
      ),
    },
    {
      title: t('legal.about.verbs.create.title', 'Créer'),
      to: '/lab/',
      body: t(
        'legal.about.verbs.create.body',
        'Des ateliers qui produisent des images, des sons, des voix et des textes à partir du catalogue. Ils tournent sur GPU : il faut un compte et des Berrix.',
      ),
    },
    {
      title: t('legal.about.verbs.together.title', 'Ensemble'),
      to: '/social/dashboard/',
      body: t(
        'legal.about.verbs.together.body',
        'Des amis, un classement mondial, des duels et un défi renouvelé chaque jour.',
      ),
    },
  ];

  const colophon: { term: string; detail: React.ReactNode }[] = [
    { term: t('legal.about.colophon.title', 'Titre'), detail: 'Animetix' },
    {
      term: t('legal.about.colophon.subtitle', 'Sous-titre'),
      detail: 'Anime Archetype Engine',
    },
    {
      term: t('legal.about.colophon.since', 'Depuis'),
      detail: t('legal.about.colophon.since_value', 'novembre 2025'),
    },
    {
      term: t('legal.about.colophon.by', 'Tenu par'),
      detail: t('legal.about.colophon.by_value', 'un étudiant en ingénierie IA, seul'),
    },
    {
      term: t('legal.about.colophon.price', 'Prix'),
      detail: t('legal.about.colophon.price_value', '0 €, sans abonnement'),
    },
    {
      term: t('legal.about.colophon.credits', 'Crédits'),
      detail: t('legal.about.colophon.credits_value', 'Berrix, gagnés en jouant, jamais vendus'),
    },
    {
      term: t('legal.about.colophon.data', 'Données'),
      detail: 'MyAnimeList, AniList',
    },
    {
      term: t('legal.about.colophon.languages', 'Langues'),
      detail: t('legal.about.colophon.languages_value', 'français, anglais'),
    },
    {
      term: t('legal.about.colophon.contact', 'Contact'),
      detail: (
        <Link to="/contact/" className="text-accent-ink underline underline-offset-4">
          {t('legal.about.colophon.contact_value', 'écrire à l’auteur')}
        </Link>
      ),
    },
  ];

  const sectionTitle =
    'font-manga font-black italic uppercase tracking-tight text-xl md:text-2xl text-surface-text';
  const prose = 'text-[17px] leading-[1.65] text-surface-text max-w-[62ch]';
  const inlineLink = 'text-accent-ink underline underline-offset-4 decoration-1';

  return (
    <AnimatedPage>
      <div className="min-h-[calc(100vh-64px)] bg-surface-bg text-surface-text">
        <div className="max-w-5xl mx-auto px-6 py-14 md:py-20">
          <p className="mb-8 flex items-center gap-3">
            <span className="explore-stamp -rotate-2" aria-hidden>
              誌
            </span>
            <span className="text-[10px] font-black uppercase tracking-[0.3em] text-accent-ink">
              {t('legal.about.eyebrow', 'À propos')}
            </span>
          </p>

          {/* Deux colonnes dès `lg` : le texte à gauche, le colophon collé au
              défilement à droite. En dessous, l'ordre du DOM fait foi : titre,
              colophon, rubriques — le bloc de faits se lit avant le détail. */}
          <div className="lg:grid lg:grid-cols-[minmax(0,1fr)_19rem] lg:grid-rows-[auto_1fr] lg:gap-x-16">
            <header className="mb-10 lg:mb-12">
              <h1 className="font-manga font-black italic uppercase tracking-tighter text-4xl md:text-5xl lg:text-6xl leading-[0.95] max-w-[18ch] text-surface-text">
                {t(
                  'legal.about.title',
                  'Un magazine interactif sur l’anime, tenu par une seule personne.',
                )}
              </h1>
              <p
                className={`mt-6 ${prose} text-lg md:text-xl leading-[1.55] text-surface-muted font-medium`}
              >
                {t(
                  'legal.about.intro',
                  'Animetix réunit des jeux, un lecteur de manga et des ateliers de création autour d’un même catalogue d’animes et de mangas. Une partie se joue sans compte ; le reste demande un compte et des Berrix, des crédits qu’on gagne en jouant.',
                )}
              </p>
            </header>

            <section
              aria-labelledby="about-colophon"
              className="mb-12 lg:mb-0 lg:col-start-2 lg:row-start-1 lg:row-span-2 lg:sticky lg:top-24 lg:self-start border-2 border-shu rounded-[2px] bg-surface-card px-5 py-5"
            >
              <h2
                id="about-colophon"
                className="flex items-baseline justify-between mb-4 text-surface-text"
              >
                <span className="text-2xl font-black leading-none" aria-hidden>
                  奥付
                </span>
                <span className="text-[11px] font-black uppercase tracking-[0.25em]">
                  {t('legal.about.colophon.heading', 'Colophon')}
                </span>
              </h2>
              <dl className="grid grid-cols-[6rem_minmax(0,1fr)] gap-x-3 gap-y-2.5 text-[13px] leading-snug">
                {colophon.map((row) => (
                  <React.Fragment key={row.term}>
                    <dt className="text-surface-muted">{row.term}</dt>
                    <dd className="text-surface-text font-medium">{row.detail}</dd>
                  </React.Fragment>
                ))}
              </dl>
            </section>

            <div className="space-y-14 lg:col-start-1 lg:row-start-2">
              <section aria-labelledby="about-verbs">
                <h2 id="about-verbs" className={sectionTitle}>
                  {t('legal.about.verbs.heading', 'Ce qu’on y fait')}
                </h2>
                <div className="mt-6 space-y-6">
                  {verbs.map((verb) => (
                    <article
                      key={verb.to}
                      className="sm:grid sm:grid-cols-[8rem_minmax(0,1fr)] sm:gap-x-6"
                    >
                      <h3 className="font-manga font-black italic uppercase tracking-tight text-lg leading-tight text-surface-text">
                        <Link
                          to={verb.to}
                          className="no-underline hover:text-accent-ink focus-visible:text-accent-ink"
                        >
                          {verb.title}
                        </Link>
                      </h3>
                      <p className="mt-1 sm:mt-0 text-[15px] leading-relaxed text-surface-muted max-w-[58ch]">
                        {verb.body}
                      </p>
                    </article>
                  ))}
                </div>
              </section>

              <section aria-labelledby="about-money">
                <h2 id="about-money" className={sectionTitle}>
                  {t('legal.about.money.heading', 'Comment c’est payé')}
                </h2>
                <p className={`mt-4 ${prose}`}>
                  {t(
                    'legal.about.money.body',
                    'Rien n’est à vendre : pas d’abonnement, pas de boutique, et les Berrix ne s’achètent pas. Le site affiche de la publicité ; l’auteur paie le reste, les serveurs comme le GPU. Les jeux sans IA ne coûtent presque rien à faire tourner, c’est pour cela qu’ils restent ouverts à tous.',
                  )}
                </p>
              </section>

              <section aria-labelledby="about-data">
                <h2 id="about-data" className={sectionTitle}>
                  {t('legal.about.data.heading', 'D’où viennent les données')}
                </h2>
                <p className={`mt-4 ${prose}`}>
                  {t(
                    'legal.about.data.body',
                    'Le catalogue est construit à partir des données publiques de MyAnimeList (via Jikan) et d’AniList : fiches, personnages, studios, notes. Les modèles d’IA raisonnent sur ce catalogue.',
                  )}
                </p>
                <p className={`mt-4 ${prose}`}>
                  {t('legal.about.data.links_lead', 'Ce que la plateforme publie sur elle-même :')}{' '}
                  <Link to="/social/open-data/" className={inlineLink}>
                    {t('legal.about.data.open_data', 'les jeux de données')}
                  </Link>
                  {', '}
                  <Link to="/social/transparency/" className={inlineLink}>
                    {t(
                      'legal.about.data.transparency',
                      'les modèles utilisés et leurs biais mesurés',
                    )}
                  </Link>
                  {t('legal.about.data.links_and', ', et ')}
                  <Link to="/privacy/" className={inlineLink}>
                    {t('legal.about.data.privacy', 'ce qu’elle conserve de vous')}
                  </Link>
                  .
                </p>
              </section>

              <section aria-labelledby="about-author">
                <h2 id="about-author" className={sectionTitle}>
                  {t('legal.about.author.heading', 'Qui fait ça')}
                </h2>
                <p className={`mt-4 ${prose}`}>
                  {t(
                    'legal.about.author.body',
                    'Animetix est conçu, développé et hébergé par une seule personne : un étudiant en ingénierie IA, surtout intéressé par la recherche, qui cherche à en apprendre toujours plus sur l’intelligence artificielle. Ce site est sa façon de le faire. Il s’appuie énormément sur la recherche et sur l’usage de l’IA, pour la démystifier en la rendant intéressante, grâce à l’autre passion qui rythme sa vie : les animés et les mangas.',
                  )}
                </p>
                <p className={`mt-4 ${prose}`}>
                  {t(
                    'legal.about.author.body2',
                    'Il a un passé en développement web, mais ce n’est pas son métier : une grande part du site est « vibe-codée », écrite avec des assistants IA. Le projet a commencé en novembre 2025 et change chaque semaine : des jeux et des ateliers arrivent, d’autres sont retirés quand ils ne tiennent pas leurs promesses.',
                  )}
                </p>
                <p className={`mt-4 ${prose}`}>
                  {t('legal.about.author.contact_lead', 'Un bug, une question, une idée :')}{' '}
                  <Link to="/contact/" className={inlineLink}>
                    {t('legal.about.author.contact_link', 'écrivez sur la page contact')}
                  </Link>
                  .
                </p>
              </section>
            </div>
          </div>
        </div>
      </div>
    </AnimatedPage>
  );
};

export default AboutPage;
