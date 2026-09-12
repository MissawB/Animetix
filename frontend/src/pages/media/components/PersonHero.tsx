import React from 'react';
import { Link } from 'react-router-dom';
import { ArrowLeft } from 'lucide-react';
import { useTranslation } from 'react-i18next';

/**
 * En-tête d'une fiche de personne — personnage ou acteur — dans la grammaire
 * de la fiche d'œuvre (`DetailHero`) : le portrait en fond flouté, le cadre
 * décalé en shu, le tampon, le nom en Montserrat. Ce qui change : le tampon
 * dit qui c'est (人物 / 俳優), et la ligne sous le nom dit d'où vient la
 * personne — l'œuvre d'un personnage — plutôt qu'une note ou une année qu'une
 * personne n'a pas.
 */

export type PersonKind = 'character' | 'actor';

const STAMPS: Record<PersonKind, { label: string; jp: string }> = {
  character: { label: 'PERSONNAGE', jp: '人物' },
  actor: { label: 'ACTEUR', jp: '俳優' },
};

interface PersonHeroProps {
  kind: PersonKind;
  name: string;
  nativeName?: string | null;
  image?: string | null;
  /** D'où vient la personne : l'œuvre d'un personnage, liée. */
  origin?: { title: string; to: string } | null;
  /** Une ligne de faits sous le nom (favoris, etc.). */
  facts?: React.ReactNode;
}

export const PersonHero: React.FC<PersonHeroProps> = ({
  kind,
  name,
  nativeName,
  image,
  origin,
  facts,
}) => {
  const { t } = useTranslation();
  const stamp = STAMPS[kind];
  const stampLabel =
    kind === 'character'
      ? t('media.person.stamp_character', 'PERSONNAGE')
      : t('media.person.stamp_actor', 'ACTEUR');

  return (
    <header className="relative w-full overflow-hidden border-b border-surface-text/10 bg-surface-bg text-surface-text">
      {image && (
        <div className="pointer-events-none absolute inset-0" aria-hidden>
          <img
            src={image}
            className="h-full w-full scale-110 object-cover opacity-20 blur-2xl"
            alt=""
            fetchPriority="high"
            decoding="async"
          />
          <div className="absolute inset-0 bg-gradient-to-b from-surface-bg/60 via-surface-bg/85 to-surface-bg" />
          <div className="explore-halftone absolute inset-0" />
        </div>
      )}
      <div className="relative z-10 mx-auto flex w-full max-w-7xl flex-col px-4 pt-10 sm:px-6">
        <Link
          to="/explore/"
          className="group inline-flex items-center gap-2 self-start text-[10px] font-black uppercase tracking-widest text-surface-muted no-underline transition-colors hover:text-surface-text focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-4 focus-visible:outline-warning-ink"
        >
          <ArrowLeft className="h-3 w-3 transition-transform group-hover:-translate-x-1" />{' '}
          {t('media.person.back', 'Explorer')}
        </Link>
        <div className="flex flex-col items-start gap-8 pb-10 pt-10 md:flex-row md:items-end">
          <div className="relative flex-none">
            <span
              className="absolute -inset-1.5 translate-x-3 translate-y-3 rounded-sm border-2 border-shu/60"
              aria-hidden
            />
            {image ? (
              <img
                src={image}
                className={`relative w-44 rounded-sm object-cover shadow-[0_24px_60px_-12px_rgba(0,0,0,0.5)] ring-1 ring-surface-text/15 md:w-52 ${
                  kind === 'character' ? 'aspect-[2/3]' : 'aspect-[3/4]'
                }`}
                alt={name}
                fetchPriority="high"
                decoding="async"
              />
            ) : (
              <span
                className={`relative flex w-44 items-center justify-center rounded-sm bg-surface-card font-manga text-6xl font-black text-surface-text/20 ring-1 ring-surface-text/15 md:w-52 ${
                  kind === 'character' ? 'aspect-[2/3]' : 'aspect-[3/4]'
                }`}
                aria-hidden
              >
                {name.charAt(0)}
              </span>
            )}
            <span className="explore-stamp absolute -left-2 -top-2 -rotate-3 bg-surface-bg/90">
              {stampLabel}
              <span aria-hidden className="ml-1.5 font-normal">
                {stamp.jp}
              </span>
            </span>
          </div>
          <div className="min-w-0 space-y-4">
            <h1 className="font-manga text-4xl font-black uppercase italic leading-none tracking-tighter text-surface-text md:text-6xl">
              {name}
            </h1>
            {nativeName && (
              <p className="text-sm font-bold uppercase tracking-[0.2em] text-surface-muted md:text-base">
                {nativeName}
              </p>
            )}
            {origin && (
              <p className="text-lg font-medium text-surface-muted md:text-xl">
                {t('media.person.from', 'dans')}{' '}
                <Link
                  to={origin.to}
                  className="font-bold text-surface-text underline decoration-shu/60 decoration-2 underline-offset-4 hover:decoration-shu"
                >
                  {origin.title}
                </Link>
              </p>
            )}
            {facts && (
              <div className="flex flex-wrap items-center gap-6 text-sm font-bold text-surface-muted">
                {facts}
              </div>
            )}
          </div>
        </div>
      </div>
    </header>
  );
};
