import React from 'react';
import type { DossierCeilingRow, DossierResultRow } from '../data/eigDossier';

/**
 * Les deux tableaux du dossier, en une grille plutôt qu'en <table>.
 *
 * Un vrai tableau HTML ne se replie pas : sous ~700 px, sept colonnes de
 * chiffres deviennent illisibles ou forcent un défilement horizontal de toute
 * la page. Chaque ligne est donc une carte sur mobile et une rangée sur
 * desktop, avec les intitulés répétés en petit — c'est la seule façon qu'un
 * chiffre reste attaché à sa colonne quand la colonne disparaît.
 */

const Cell: React.FC<{ label: string; children: React.ReactNode; emphasis?: boolean }> = ({
  label,
  children,
  emphasis,
}) => (
  <div className="min-w-0">
    <p className="font-mono text-[10px] uppercase tracking-[0.14em] text-[#6B7280] dark:text-[#767C8C] md:hidden">
      {label}
    </p>
    <p
      className={`font-mono text-sm tabular-nums ${
        emphasis ? 'font-semibold text-surface-text' : 'text-[#6B7280] dark:text-[#767C8C]'
      }`}
    >
      {children}
    </p>
  </div>
);

/* Six colonnes : les trois moteurs, puis les DEUX comparaisons. Sans la
   seconde — pool entier contre gain d'information — le tableau montrerait un
   écart sans montrer ce qui le produit, c'est-à-dire l'argument entier. */
const GRID = 'md:grid-cols-[7rem_1fr_1fr_1fr_6.5rem_5rem]';
const HEAD = `hidden md:grid ${GRID} md:gap-x-4 md:border-b md:border-surface-text/15 md:pb-2`;
const ROW = `grid grid-cols-2 gap-x-4 gap-y-2 border-t border-surface-text/10 py-4 ${GRID} md:items-baseline md:gap-y-0`;

export const ResultsTable: React.FC<{ rows: DossierResultRow[] }> = ({ rows }) => (
  <div>
    <div className={HEAD}>
      {[
        'Catalogue',
        'Tronqué à 200',
        'Pool entier',
        'Gain d’info.',
        'Tronqué vs EIG',
        'Pool vs EIG',
      ].map((label) => (
        <p
          key={label}
          className="font-mono text-[10px] uppercase tracking-[0.14em] text-[#6B7280] dark:text-[#767C8C]"
        >
          {label}
        </p>
      ))}
    </div>
    {rows.map((row) => (
      <div key={row.id} className={ROW}>
        <div className="col-span-2 md:col-span-1">
          <p className="font-semibold">{row.catalogue}</p>
          <p className="font-mono text-[10px] uppercase leading-snug tracking-[0.14em] text-[#6B7280] dark:text-[#767C8C]">
            {row.attributes} attributs
            <br />
            {row.seenByLegacy} vus par l’ancienne
          </p>
        </div>
        <Cell label="Tronqué à 200">{row.legacy}</Cell>
        <Cell label="Pool entier" emphasis>
          {row.full}
        </Cell>
        <Cell label="Gain d’information" emphasis>
          {row.eig}
        </Cell>
        <Cell label="Tronqué vs EIG" emphasis={row.decisive}>
          {row.legacyVsEig}
        </Cell>
        <Cell label="Pool entier vs EIG">{row.fullVsEig}</Cell>
      </div>
    ))}
  </div>
);

export const CeilingTable: React.FC<{ rows: DossierCeilingRow[] }> = ({ rows }) => (
  <div>
    <div className="hidden md:grid md:grid-cols-[5.5rem_1fr_1fr_1fr_1fr] md:gap-x-4 md:border-b md:border-surface-text/15 md:pb-2">
      {['Catalogue', 'Œuvres', 'Attributs', 'Signatures', 'Plafond'].map((label) => (
        <p
          key={label}
          className="font-mono text-[10px] uppercase tracking-[0.14em] text-[#6B7280] dark:text-[#767C8C]"
        >
          {label}
        </p>
      ))}
    </div>
    {rows.map((row) => (
      <div
        key={row.id}
        className="grid grid-cols-2 gap-x-4 gap-y-2 border-t border-surface-text/10 py-4 md:grid-cols-[5.5rem_1fr_1fr_1fr_1fr] md:items-baseline md:gap-y-0"
      >
        <p className="col-span-2 font-semibold md:col-span-1">{row.catalogue}</p>
        <Cell label="Œuvres">{row.items}</Cell>
        <Cell label="Attributs">{row.attributes}</Cell>
        <Cell label="Signatures distinctes">{row.signatures}</Cell>
        <Cell label="Plafond" emphasis>
          {row.ceiling}
          {row.measured && (
            <span className="ml-2 font-normal text-accent-ink">mesuré {row.measured}</span>
          )}
        </Cell>
      </div>
    ))}
  </div>
);
