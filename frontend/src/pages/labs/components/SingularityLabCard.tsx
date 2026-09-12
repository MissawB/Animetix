import React from 'react';
import { useTranslation } from 'react-i18next';
import { Link } from 'react-router-dom';
import { ArrowRight } from 'lucide-react';
import { SEAL_INKS, type SealInk } from './shared/LabKit';
import type { LabEntry } from '../labHubData';

/** Carte « vitrée » d'un protocole, posée sur le vide de la scène Singularity :
 *  fond translucide + flou, sceau kanji encré, filigrane géant, point de statut
 *  vivant, lueur or au survol. Le lien principal est étiré sur toute la carte ;
 *  le lien catalogue reste un frère (jamais imbriqué). `featured` = « une ». */
export const SingularityLabCard: React.FC<{
  lab: LabEntry;
  index: number;
  featured?: boolean;
  ink?: SealInk;
  /** Vrai quand `/api/v1/labs/availability/` dit ce protocole indisponible :
   *  la carte reste un lien (le formulaire lui-même refuse déjà), mais porte
   *  un badge honnête au lieu de laisser croire à un moteur prêt. */
  unavailable?: boolean;
}> = ({ lab, index, featured = false, ink = 'shu', unavailable = false }) => {
  const { t } = useTranslation();
  const inkColor = SEAL_INKS[ink];
  const operational = /oper/i.test(lab.status ?? '');

  return (
    <article
      className={`group relative flex h-full flex-col justify-between overflow-hidden rounded-2xl border border-surface-text/10 bg-surface-card p-7 transition-all duration-300 hover:-translate-y-1.5 hover:border-warning-ink/60 hover:bg-surface-text/[0.04] hover:shadow-[0_24px_70px_-24px_rgb(var(--color-warning-ink)/0.25)] ${
        featured ? 'lg:col-span-2' : ''
      }`}
    >
      {/* Filet supérieur qui s'allume au survol. */}
      <span
        aria-hidden
        className="pointer-events-none absolute inset-x-0 top-0 h-px bg-gradient-to-r from-transparent via-[#FDB913]/0 to-transparent transition-all duration-500 group-hover:via-[#FDB913]/60"
      />
      {/* Sceau kanji géant en filigrane. */}
      <span
        aria-hidden
        className={`pointer-events-none absolute -bottom-6 -right-3 select-none font-black leading-none text-surface-text/[0.05] transition-colors duration-500 group-hover:text-warning-ink/[0.09] ${
          featured ? 'text-[12rem]' : 'text-[7.5rem]'
        }`}
      >
        {lab.glyph}
      </span>

      <Link
        to={lab.url}
        className="block no-underline after:absolute after:inset-0 after:content-['']"
      >
        <div className="mb-7 flex items-start justify-between gap-3">
          <div className="flex items-center gap-3">
            <span
              className={`-rotate-2 inline-block select-none rounded-[2px] border-2 px-1.5 py-0.5 font-bold not-italic leading-none ${
                featured ? 'text-2xl' : 'text-lg'
              }`}
              style={{ borderColor: inkColor, color: inkColor }}
              aria-hidden
            >
              {lab.glyph}
            </span>
            <span className="font-mono text-[10px] font-black tracking-widest text-surface-muted">
              {String(index + 1).padStart(2, '0')}
            </span>
          </div>
          <span className="flex items-center gap-2">
            <span className="text-[9px] font-black uppercase tracking-widest text-surface-muted">
              {lab.badge}
            </span>
            {unavailable && (
              <span className="rounded-full bg-surface-text/10 px-2 py-0.5 text-[8px] font-black tracking-widest text-surface-muted">
                Indisponible
              </span>
            )}
          </span>
        </div>
        <h3
          className={`font-manga font-black uppercase italic tracking-tight text-surface-text ${
            featured ? 'text-3xl md:text-4xl' : 'text-2xl'
          }`}
        >
          {lab.title}
        </h3>
        <p
          className={`mt-3 text-sm leading-relaxed text-surface-muted ${featured ? 'max-w-xl' : ''}`}
        >
          {lab.desc}
        </p>
      </Link>

      <div className="mt-7 flex items-center justify-between gap-3 border-t border-surface-text/10 pt-5">
        <span className="text-[10px] font-black uppercase tracking-[0.2em] text-warning-ink opacity-0 transition-opacity duration-300 group-hover:opacity-100">
          Ouvrir <ArrowRight className="ml-1 inline h-3 w-3" aria-hidden="true" />
        </span>
        <div className="flex items-center gap-3">
          {lab.catalogUrl && (
            <Link
              to={lab.catalogUrl}
              className="relative z-10 text-[9px] font-black uppercase tracking-widest text-warning-ink no-underline transition-colors hover:text-surface-text"
              onClick={(e) => e.stopPropagation()}
            >
              {t('lab_hub.catalog_link', 'Catalogue →')}
            </Link>
          )}
          {lab.status && (
            <span className="flex items-center gap-1.5 text-[9px] font-bold uppercase tracking-widest text-surface-muted">
              <span
                className={`h-1.5 w-1.5 rounded-full motion-safe:animate-pulse ${
                  operational ? 'bg-[#34D399]' : 'bg-[#FDB913]'
                }`}
                aria-hidden
              />
              {lab.status}
            </span>
          )}
        </div>
      </div>
    </article>
  );
};
