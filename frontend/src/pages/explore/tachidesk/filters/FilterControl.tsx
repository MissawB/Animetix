import React, { useId, useMemo, useState } from 'react';
import {
  findChildChange,
  findRootChange,
  setChildChange,
  setRootChange,
  type ChangeBody,
  type FilterChange,
  type FilterNode,
  type TriState,
} from './filterService';

/** Au-delà de ce nombre d'enfants, un groupe reçoit un champ de recherche :
 *  c'est ce qui rend praticables les 109 genres d'AnimeSama. */
export const GROUP_SEARCH_THRESHOLD = 12;

const TRI_CYCLE: Record<TriState, TriState> = {
  IGNORE: 'INCLUDE',
  INCLUDE: 'EXCLUDE',
  EXCLUDE: 'IGNORE',
};
const TRI_GLYPH: Record<TriState, string> = { IGNORE: '○', INCLUDE: '⊕', EXCLUDE: '⊖' };
const TRI_LABEL: Record<TriState, string> = {
  IGNORE: 'ignoré',
  INCLUDE: 'inclus',
  EXCLUDE: 'exclu',
};

const ROW = 'flex items-center gap-2 py-1';
const INPUT =
  'rounded-xl border border-white/10 bg-black/20 px-3 py-2 text-sm text-white outline-none focus:border-[#FDB913]';

interface LeafProps {
  /** Jamais un groupe : `FilterControl` les traite lui-même. L'exclusion est
   *  dans le TYPE et pas seulement dans un garde d'exécution, pour que le
   *  compilateur signale tout appelant qui lui passerait un groupe. */
  node: Exclude<FilterNode, { type: 'group' }>;
  /** Valeur courante du nœud, ou `undefined` s'il est à son défaut. */
  current: FilterChange | undefined;
  onSet: (next: ChangeBody | null) => void;
}

/** Rend un nœud terminal. Ne sait rien de son adressage : l'appelant lui donne
 *  la valeur courante et reçoit la nouvelle — c'est ce qui permet au même
 *  composant de servir à la racine et dans un groupe. */
const Leaf: React.FC<LeafProps> = ({ node, current, onSet }) => {
  const id = useId();

  if (node.type === 'header') {
    return (
      <p className="pt-3 text-xs font-black uppercase tracking-widest text-white/50">{node.name}</p>
    );
  }
  if (node.type === 'separator') return <hr className="my-2 border-white/10" />;
  if (node.type === 'unsupported') {
    return (
      <p className={`${ROW} text-xs italic text-white/30`}>
        {node.name} — type de filtre non pris en charge
      </p>
    );
  }

  if (node.type === 'checkbox') {
    const checked = current?.checkBoxState ?? node.default;
    return (
      <label className={ROW} htmlFor={id}>
        <input
          id={id}
          type="checkbox"
          aria-label={node.name}
          checked={checked}
          onChange={(e) =>
            onSet(e.target.checked === node.default ? null : { checkBoxState: e.target.checked })
          }
          className="h-4 w-4 rounded border-white/20"
        />
        <span className="text-sm text-white">{node.name}</span>
      </label>
    );
  }

  if (node.type === 'tristate') {
    const state = current?.triState ?? node.default;
    const next = TRI_CYCLE[state];
    return (
      <button
        type="button"
        className={`${ROW} text-sm text-white`}
        aria-label={`${node.name} (${TRI_LABEL[state]})`}
        onClick={() => onSet(next === node.default ? null : { triState: next })}
      >
        <span aria-hidden="true" className="w-4 text-center">
          {TRI_GLYPH[state]}
        </span>
        {node.name}
      </button>
    );
  }

  if (node.type === 'text') {
    const value = current?.textState ?? node.default;
    return (
      <label className={ROW} htmlFor={id}>
        <span className="text-sm text-white">{node.name}</span>
        <input
          id={id}
          type="text"
          aria-label={node.name}
          value={value}
          onChange={(e) =>
            onSet(e.target.value === node.default ? null : { textState: e.target.value })
          }
          className={`${INPUT} flex-1`}
        />
      </label>
    );
  }

  if (node.type === 'select') {
    const value = current?.selectState ?? node.default;
    return (
      <label className={ROW} htmlFor={id}>
        <span className="text-sm text-white">{node.name}</span>
        <select
          id={id}
          aria-label={node.name}
          value={value}
          onChange={(e) => {
            const index = Number(e.target.value);
            onSet(index === node.default ? null : { selectState: index });
          }}
          className={INPUT}
        >
          {node.values.map((label, index) => (
            <option key={index} value={index}>
              {label}
            </option>
          ))}
        </select>
      </label>
    );
  }

  const sort = current?.sortState ?? node.default;
  const emit = (index: number, ascending: boolean) =>
    onSet(
      index === node.default.index && ascending === node.default.ascending
        ? null
        : { sortState: { index, ascending } },
    );
  return (
    <div className={ROW}>
      <label htmlFor={id} className="text-sm text-white">
        {node.name}
      </label>
      <select
        id={id}
        aria-label={node.name}
        value={sort.index}
        onChange={(e) => emit(Number(e.target.value), sort.ascending)}
        className={INPUT}
      >
        {node.values.map((label, index) => (
          <option key={index} value={index}>
            {label}
          </option>
        ))}
      </select>
      <button
        type="button"
        aria-label={`Sens du tri : ${sort.ascending ? 'ascendant' : 'descendant'}`}
        onClick={() => emit(sort.index, !sort.ascending)}
        className="rounded-lg border border-white/10 px-2 py-1 text-sm text-white/70"
      >
        {sort.ascending ? '↑' : '↓'}
      </button>
    </div>
  );
};

export interface FilterControlProps {
  node: FilterNode;
  changes: FilterChange[];
  onChange: (next: FilterChange[]) => void;
}

/** Rend UN nœud de filtre selon sa FORME (`node.type`), jamais selon son nom :
 *  un groupe et ses enfants ne sont distingués que par cette union discriminée.
 *  Les enfants d'un groupe sont rendus via `Leaf`, jamais en rappelant
 *  `FilterControl` : un groupe imbriqué dans un groupe n'est PAS déplié —
 *  voir le `.map` plus bas pour la raison (le format de sélection ne porte
 *  qu'un seul niveau de `groupChange`). */
export const FilterControl: React.FC<FilterControlProps> = ({ node, changes, onChange }) => {
  const [open, setOpen] = useState(false);
  const [search, setSearch] = useState('');
  const searchId = useId();

  const activeCount = useMemo(
    () =>
      node.type === 'group'
        ? changes.filter((c) => c.position === node.position && c.groupChange).length
        : 0,
    [changes, node],
  );

  const visibleChildren = useMemo(() => {
    if (node.type !== 'group') return [];
    const needle = search.trim().toLowerCase();
    return needle
      ? node.filters.filter((c) => c.name.toLowerCase().includes(needle))
      : node.filters;
  }, [node, search]);

  if (node.type !== 'group') {
    return (
      <Leaf
        node={node}
        current={findRootChange(changes, node.position)}
        onSet={(next) => onChange(setRootChange(changes, node.position, next))}
      />
    );
  }

  return (
    <section className="rounded-xl border border-white/5 bg-white/5 p-3">
      <button
        type="button"
        onClick={() => setOpen((wasOpen) => !wasOpen)}
        aria-expanded={open}
        className="flex w-full items-center justify-between gap-2 text-left"
      >
        <span className="text-sm font-bold text-white">{node.name}</span>
        <span className="flex items-center gap-2 text-xs text-white/50">
          {activeCount > 0 && (
            <span className="rounded-full bg-[#FDB913]/20 px-2 py-0.5 text-[#FDB913]">
              {activeCount} actifs
            </span>
          )}
          <span>{node.filters.length}</span>
          <span aria-hidden="true">{open ? '▾' : '▸'}</span>
        </span>
      </button>

      {open && (
        <div className="mt-2 space-y-1">
          {node.filters.length > GROUP_SEARCH_THRESHOLD && (
            <input
              id={searchId}
              type="text"
              aria-label={`Rechercher dans ${node.name}`}
              value={search}
              onChange={(e) => setSearch(e.target.value)}
              className={`${INPUT} w-full`}
            />
          )}
          {visibleChildren.map((child) =>
            child.type === 'group' ? (
              // Un groupe imbriqué dans un groupe : rendu inerte, jamais
              // récursif. Adresser un filtre doublement imbriqué demanderait
              // un `groupChange.groupChange`, que le format de sélection ne
              // porte pas — une récursion produirait donc des positions
              // FAUSSES, c'est-à-dire un filtre appliqué à l'insu de
              // l'utilisateur. Le backend n'en renvoie pas (il force
              // `filters: []`) : ce rendu est un filet, pas un chemin nominal.
              <p
                key={`${child.position}-${child.name}`}
                className="py-1 text-xs italic text-white/30"
              >
                {child.name} — groupe imbriqué non pris en charge
              </p>
            ) : (
              <Leaf
                key={`${child.position}-${child.name}`}
                node={child}
                current={findChildChange(changes, node.position, child.position)}
                onSet={(next) =>
                  onChange(setChildChange(changes, node.position, child.position, next))
                }
              />
            ),
          )}
        </div>
      )}
    </section>
  );
};
