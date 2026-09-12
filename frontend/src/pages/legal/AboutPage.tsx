import React from 'react';
import { useTranslation } from 'react-i18next';
import { Link } from 'react-router-dom';
import { AnimatedPage } from '../../components/ui/AnimatedPage';
import { BrandLogo } from '../../components/ui/BrandLogo';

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
      detail: t('legal.about.colophon.price_value', '0 €'),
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
          <div className="lg:grid lg:grid-cols-[minmax(0,1fr)_24rem] lg:grid-rows-[auto_1fr] lg:gap-x-16">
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

            {/* Un 奥付 de tankōbon : cadre à filet double, lignes de faits à
                pointillés, et dans le coin la case 検印 — celle où l'auteur
                tamponnait son sceau ; ici, le logo tient lieu de sceau. */}
            <section
              aria-labelledby="about-colophon"
              className="mb-12 lg:mb-0 lg:col-start-2 lg:row-start-1 lg:row-span-2 lg:sticky lg:top-24 lg:self-start border-[3px] border-double border-surface-text bg-surface-card px-6 pt-5 pb-6"
            >
              <div className="mb-5 flex items-start justify-between">
                <h2 id="about-colophon" className="pt-1 text-surface-text">
                  <span className="text-4xl font-black leading-none" aria-hidden>
                    奥付
                  </span>
                  <span className="sr-only">
                    {t('legal.about.colophon.heading', 'Fiche du site')}
                  </span>
                </h2>
                <div
                  className="flex flex-col items-center border border-surface-text/50 px-2 pt-1 pb-1.5"
                  aria-hidden
                >
                  <span className="text-[10px] leading-none tracking-[0.2em] text-surface-muted">
                    検印
                  </span>
                  <BrandLogo className="mt-1 h-10 w-10 object-contain" />
                </div>
              </div>
              <dl className="text-[15px] leading-snug">
                {colophon.map((row) => (
                  <div
                    key={row.term}
                    className="flex items-baseline justify-between gap-4 border-b border-dotted border-surface-text/30 py-2.5"
                  >
                    <dt className="shrink-0 text-surface-muted">{row.term}</dt>
                    <dd className="text-right font-medium text-surface-text">{row.detail}</dd>
                  </div>
                ))}
                <div className="mt-2 flex items-baseline justify-between gap-4 border-t border-surface-text pt-4">
                  <dt className="shrink-0 text-surface-muted">
                    {t('legal.about.colophon.contact', 'Contact')}
                  </dt>
                  <dd className="text-right font-medium">
                    <Link
                      to="/contact/"
                      className="text-accent-ink underline decoration-1 underline-offset-4"
                    >
                      {t('legal.about.colophon.contact_value', 'écrire à l’auteur')}
                    </Link>
                  </dd>
                </div>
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
