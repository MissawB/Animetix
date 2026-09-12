import React from 'react';

interface ProfileSectionTitleProps {
  title: string;
  /** Effectif de la section (succès débloqués, fusions…), affiché en regard. */
  count?: number;
  /** Mention discrète à droite du filet — « visible par vous seul » par ex. */
  aside?: React.ReactNode;
  id?: string;
}

/** Titre de section du dossier : barre shu, titre manga, filet jusqu'au bord.
 *  Même motif que les fiches d'œuvre (TrackerLinkCard) — les sections du
 *  profil ne sont pas des cartes empilées mais les rubriques d'une seule
 *  feuille. */
export const ProfileSectionTitle: React.FC<ProfileSectionTitleProps> = ({
  title,
  count,
  aside,
  id,
}) => (
  <h2
    id={id}
    className="mb-6 flex items-center gap-4 font-manga text-lg font-black uppercase italic tracking-wide text-surface-text md:text-xl"
  >
    <span className="h-5 w-1.5 flex-none bg-shu" aria-hidden="true" />
    <span className="flex items-baseline gap-2">
      {title}
      {typeof count === 'number' && (
        <span className="font-sans text-sm font-semibold not-italic tabular-nums tracking-normal text-surface-muted">
          {count}
        </span>
      )}
    </span>
    <span className="h-px flex-1 bg-surface-text/10" aria-hidden="true" />
    {aside && (
      <span className="hidden font-sans text-xs font-medium normal-case not-italic tracking-normal text-surface-muted sm:inline">
        {aside}
      </span>
    )}
  </h2>
);
