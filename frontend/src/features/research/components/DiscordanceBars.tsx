import React from 'react';
import type { DossierDiscordance } from '../data/eigDossier';

/**
 * Les paires discordantes, à l'échelle vraie, divergeant depuis l'axe.
 *
 * Un test de McNemar ne regarde QUE les parties qu'un seul des deux bras gagne :
 * les autres, gagnées ou perdues des deux côtés, ne portent aucune information.
 * Ce sont donc ces paires-là qu'on montre, en effectif brut et non en
 * pourcentage — et de part et d'autre d'un axe, parce que ce qui compte est le
 * SENS dans lequel elles tombent.
 *
 * L'état le plus important de ce graphique est celui où il ne dessine rien.
 * Quand les deux bras gagnent et perdent exactement les mêmes parties, l'axe
 * reste nu : c'est la forme visible de « aucune différence », et c'est le
 * résultat principal de ce dossier.
 */

/**
 * Échelle commune à toutes les comparaisons, pour qu'elles restent comparables
 * entre elles. Doit rester au-dessus du plus gros effectif publié (86), sans
 * quoi la barre déborde de sa moitié d'axe et se fait rogner.
 */
export const SCALE = 90;

const DiscordanceRow: React.FC<{ item: DossierDiscordance; delay: number }> = ({ item, delay }) => {
  const empty = item.onlyA === 0 && item.onlyB === 0;
  const leftWidth = (item.onlyA / SCALE) * 50;
  const rightWidth = (item.onlyB / SCALE) * 50;

  return (
    <li
      className="animate-register-rise border-t border-surface-text/10 py-6 first:border-t-0"
      style={{ animationDelay: `${delay}ms` }}
    >
      <div className="flex flex-wrap items-baseline justify-between gap-x-6 gap-y-1">
        <p className="font-mono text-[11px] uppercase tracking-[0.16em] text-[#6B7280] dark:text-[#767C8C]">
          {item.context}
        </p>
        <p className="font-mono text-[11px] tabular-nums text-[#6B7280] dark:text-[#767C8C]">
          McNemar exact · p = {item.pValue}
        </p>
      </div>

      {/* Les deux bras, nommés de part et d'autre comme les bornes de l'axe. */}
      <div className="mt-4 flex items-baseline justify-between gap-4 text-sm">
        <span className="font-semibold text-accent-ink">{item.armA}</span>
        <span className="text-right font-semibold text-info-ink">{item.armB}</span>
      </div>

      <div
        className="relative mt-2 h-6"
        role="img"
        aria-label={`${item.context} : ${item.onlyA} partie${item.onlyA > 1 ? 's' : ''} gagnée${
          item.onlyA > 1 ? 's' : ''
        } par « ${item.armA} » seul, ${item.onlyB} par « ${item.armB} » seul.`}
      >
        {/* La règle de fond : elle rend le vide lisible comme un vide, et non
            comme un graphique qui n'aurait pas chargé. */}
        <div className="absolute inset-x-0 top-1/2 h-px -translate-y-1/2 bg-surface-text/10" />

        <div
          className="absolute right-1/2 top-0 h-full rounded-l-[2px] bg-shu transition-[width] duration-700 ease-out"
          style={{ width: `${leftWidth}%` }}
        />
        <div
          className="absolute left-1/2 top-0 h-full rounded-r-[2px] bg-kon transition-[width] duration-700 ease-out"
          style={{ width: `${rightWidth}%` }}
        />

        {/* L'axe : le seul trait qui subsiste quand rien ne bascule. */}
        <div className="absolute left-1/2 top-0 h-full w-px -translate-x-1/2 bg-surface-text/40" />
      </div>

      {/* Les effectifs se lisent contre l'AXE, d'où les barres partent — collés
          aux bords de la page, le 20 d'une barre courte se retrouvait à dix
          centimètres de la barre qu'il chiffre. */}
      <div className="mt-1.5 flex items-baseline font-mono text-sm tabular-nums">
        <span className="w-1/2 pr-2 text-right text-accent-ink">{item.onlyA}</span>
        <span className="w-1/2 pl-2 text-info-ink">{item.onlyB}</span>
      </div>

      {empty && (
        <p className="mt-1 text-center font-mono text-[11px] uppercase tracking-[0.16em] text-[#6B7280] dark:text-[#767C8C]">
          aucune paire discordante
        </p>
      )}

      <p className="mt-3 max-w-2xl text-sm leading-relaxed text-[#6B7280] dark:text-[#767C8C]">
        {item.reading}
      </p>
    </li>
  );
};

export const DiscordanceBars: React.FC<{ items: DossierDiscordance[] }> = ({ items }) => (
  <ol>
    {items.map((item, index) => (
      <DiscordanceRow key={item.id} item={item} delay={Math.min(index * 90, 300)} />
    ))}
  </ol>
);

export default DiscordanceBars;
