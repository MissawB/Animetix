import React from 'react';
import { Link } from 'react-router-dom';
import { useTranslation } from 'react-i18next';
import { BrandLogo } from '../ui/BrandLogo';

interface FooterLink {
  to: string;
  label: string;
}
interface FooterColumn {
  title: string;
  glyph: string;
  links: FooterLink[];
}

const Footer: React.FC = () => {
  const { t } = useTranslation();
  const year = new Date().getFullYear();

  const columns: FooterColumn[] = [
    {
      title: t('footer.col_play', 'Jouer'),
      glyph: '遊',
      links: [
        { to: '/games/hub/', label: t('nav.games', 'Jeux') },
        { to: '/daily-challenge/', label: t('nav.daily', 'Défi Quotidien') },
        { to: '/leaderboard/', label: t('nav.leaderboard', 'Classement') },
      ],
    },
    {
      title: t('footer.col_explore', 'Explorer'),
      glyph: '探',
      links: [
        { to: '/search/', label: t('nav.search', 'Recherche') },
        { to: '/explore/', label: t('nav.explore', 'Explorer') },
        { to: '/media/manga/library/', label: t('nav.library', 'Ma Bibliothèque') },
        { to: '/media/manga/offline/', label: t('nav.offline_manga', 'Manga Hors-ligne') },
      ],
    },
    {
      title: t('footer.col_create', 'Créer'),
      glyph: '創',
      links: [
        { to: '/lab/forge-hub/', label: t('nav.forge', 'Creative Labs') },
        { to: '/lab/', label: t('nav.labs_hub', 'Research Labs') },
        { to: '/lab/cognition-hub/', label: t('nav.cognition', 'Insight Labs') },
        { to: '/research/papers/', label: t('nav.research', 'Papiers de recherche') },
      ],
    },
    {
      title: t('footer.col_community', 'Communauté'),
      glyph: '会',
      links: [
        { to: '/social/dashboard/', label: t('nav.community', 'Communauté') },
        { to: '/social/friends/', label: t('nav.friends', 'Amis') },
        { to: '/social/sync/', label: t('nav.offline_sync', 'Sync Hors-ligne') },
        { to: '/social/nexus/', label: t('nav.nexus', 'Nexus Pro') },
        { to: '/social/transparency/', label: t('navbar.transparency', 'Transparence') },
        { to: '/social/open-data/', label: t('nav.open_data', 'Portail Open Data') },
      ],
    },
  ];

  return (
    <footer className="relative mt-auto overflow-hidden border-t border-surface-text/10 bg-surface-bg text-surface-text">
      {/* Filet éditorial shu — la signature de l'édition de nuit */}
      <div className="h-px w-full bg-gradient-to-r from-[#E8442B] via-[#E8442B]/30 to-transparent" />
      {/* Trame halftone en tête de colophon */}
      <div
        className="explore-halftone pointer-events-none absolute inset-x-0 top-0 h-40"
        aria-hidden
      />
      {/* Sceau « okuzuke » (colophon), en filigrane */}
      <span
        className="font-manga pointer-events-none absolute -bottom-16 right-2 select-none text-[13rem] font-black italic leading-none text-surface-text/[0.03]"
        aria-hidden
      >
        奥付
      </span>

      <div className="relative max-w-7xl mx-auto px-6 lg:px-10 pt-14 pb-8">
        <div className="grid grid-cols-2 md:grid-cols-3 lg:grid-cols-6 gap-x-8 gap-y-10">
          {/* Bloc marque */}
          <div className="col-span-2 lg:col-span-2 pr-4">
            <Link to="/" className="inline-flex items-center gap-2.5 no-underline group">
              <BrandLogo
                alt="Animetix"
                className="w-9 h-9 object-contain transition-transform group-hover:rotate-6"
              />
              <span className="font-manga text-2xl font-black italic uppercase tracking-tighter text-surface-text">
                ANIME<span className="text-accent-ink">TIX</span>
              </span>
            </Link>
            <p className="mt-4 max-w-xs text-sm leading-relaxed text-surface-muted">
              {t(
                'footer.tagline',
                "Le terrain de jeu ultime pour fans d'anime & manga — quiz, déduction et création propulsés par l'IA.",
              )}
            </p>
          </div>

          {/* Colonnes de liens */}
          {columns.map((col) => (
            <nav key={col.title} aria-label={col.title} className="min-w-0">
              <h3 className="mb-4 flex items-center gap-2 text-[11px] font-black uppercase tracking-[0.18em] text-surface-muted">
                <span
                  className="text-base font-black not-italic leading-none text-accent-ink"
                  aria-hidden
                >
                  {col.glyph}
                </span>
                {col.title}
              </h3>
              <ul className="space-y-2.5">
                {col.links.map((link) => (
                  <li key={link.to}>
                    <Link
                      to={link.to}
                      className="group inline-flex items-center gap-2 text-sm font-medium text-surface-muted no-underline transition-colors hover:text-surface-text"
                    >
                      <span className="h-1 w-1 rounded-[1px] bg-shu opacity-0 transition-opacity group-hover:opacity-100" />
                      {link.label}
                    </Link>
                  </li>
                ))}
              </ul>
            </nav>
          ))}
        </div>

        {/* Barre de pied */}
        <div className="mt-14 flex flex-col items-center justify-between gap-4 border-t border-surface-text/10 pt-6 sm:flex-row">
          <p className="order-3 text-xs font-medium text-surface-muted sm:order-1">
            &copy; {year} Animetix Team. {t('footer.rights', 'Tous droits réservés.')}
          </p>
          <nav className="order-2 flex flex-wrap items-center justify-center gap-x-5 gap-y-2">
            <Link
              to="/about/"
              className="text-xs font-medium text-surface-muted no-underline transition-colors hover:text-surface-text"
            >
              {t('nav.about', 'À propos')}
            </Link>
            <Link
              to="/privacy/"
              className="text-xs font-medium text-surface-muted no-underline transition-colors hover:text-surface-text"
            >
              {t('nav.privacy', 'Politique de confidentialité')}
            </Link>
            <Link
              to="/contact/"
              className="text-xs font-medium text-surface-muted no-underline transition-colors hover:text-surface-text"
            >
              {t('nav.contact', 'Contact')}
            </Link>
          </nav>
          <div className="order-1 flex items-center gap-2 sm:order-3">
            <span className="relative flex h-2 w-2" aria-hidden>
              <span className="absolute inline-flex h-full w-full rounded-full bg-[#FDB913] opacity-60 animate-ping" />
              <span className="relative inline-flex h-2 w-2 rounded-full bg-[#FDB913]" />
            </span>
            <p className="font-manga text-[10px] font-black uppercase tracking-[0.28em] text-surface-muted">
              {t('footer.powered_by', 'Powered by Animetix IA & React 19')}
            </p>
          </div>
        </div>
      </div>
    </footer>
  );
};

export default React.memo(Footer);
