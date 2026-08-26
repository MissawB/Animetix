import { useState } from 'react';

interface Props {
  pkg: string;
  name: string;
  /** `sm` pour une ligne de liste, `md` pour la source en cours de lecture. */
  size?: 'sm' | 'md';
}

const TAILLE = {
  sm: 'h-5 w-5 text-[9px]',
  md: 'h-6 w-6 text-[10px]',
} as const;

const CADRE = 'flex-none overflow-hidden rounded border border-surface-text/15';

/** Les initiales d'une source, pour le repli.
 *
 *  « Mangas-Origines.fr » donne MO, « Bbato » donne BB : deux caractères se
 *  distinguent là où un seul confondrait la moitié des sources françaises. */
function initiales(name: string): string {
  const mots = name
    .replace(/[^\p{L}\p{N}\s.-]/gu, ' ')
    .split(/[\s.-]+/u)
    .filter(Boolean);
  if (mots.length === 0) return '??';
  if (mots.length === 1) return mots[0].slice(0, 2).toUpperCase();
  return (mots[0][0] + mots[1][0]).toUpperCase();
}

/**
 * Le logo d'une extension, servi par NOTRE cache.
 *
 * Jamais par Suwayomi : son chemin d'icônes réveillerait la VM à chaque
 * ouverture de fiche. Une icône jamais capturée — extension découverte avant la
 * mise en cache, ou logo absent du dépôt — dégrade en initiales plutôt que de
 * laisser une image cassée.
 */
export function ExtensionIcon({ pkg, name, size = 'sm' }: Props) {
  // On retient le PAQUET qui a échoué, pas un booléen : une ligne recyclée par
  // React pour une autre extension re-tente alors d'elle-même, sans effet de
  // remise à zéro.
  const [pkgCasse, setPkgCasse] = useState<string | null>(null);

  if (!pkg || pkgCasse === pkg) {
    return (
      <span
        aria-hidden="true"
        className={`${CADRE} ${TAILLE[size]} grid place-items-center bg-info-ink/10 font-manga font-black uppercase text-info-ink`}
      >
        {initiales(name)}
      </span>
    );
  }

  return (
    <img
      src={`/api/v1/manga/extensions/${encodeURIComponent(pkg)}/icon/`}
      alt=""
      aria-hidden="true"
      loading="lazy"
      decoding="async"
      onError={() => setPkgCasse(pkg)}
      className={`${CADRE} ${TAILLE[size]} bg-surface-card object-contain`}
    />
  );
}
