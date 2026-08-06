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
const TRI_LABEL: Record<TriState, string> = {
  IGNORE: 'ignoré',
  INCLUDE: 'inclus',
  EXCLUDE: 'exclu',
};

/** Trois états, trois traitements qui ne dépendent pas QUE de la couleur :
 *  l'inclus se remplit, l'exclu se **barre**. Rayer un genre de la liste dit
 *  littéralement ce que fait le filtre, et reste lisible sans distinguer les
 *  teintes — trois glyphes monochromes, eux, ne se distinguaient pas. */
const TRI_PILL: Record<TriState, string> = {
  IGNORE:
    'border-surface-text/15 text-surface-muted hover:border-surface-text/40 hover:text-surface-text',
  INCLUDE: 'border-warning-ink/60 bg-[#FDB913]/15 text-warning-ink',
  EXCLUDE:
    'border-surface-text/15 bg-surface-text/[0.03] text-surface-muted line-through decoration-accent-ink decoration-2',
};
const TRI_SIGN: Record<TriState, string> = { IGNORE: '', INCLUDE: '+ ', EXCLUDE: '− ' };

const ROW = 'flex items-center gap-2 py-1';
const PILL =
  'inline-flex items-center rounded-full border px-3 py-1 text-xs font-semibold transition-colors focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-warning-ink';
const LABEL = 'text-[10px] font-black uppercase tracking-[0.2em] text-surface-muted';
const INPUT =
  'rounded-xl border border-surface-text/15 bg-surface-bg px-3 py-2 text-sm text-surface-text outline-none transition-colors placeholder:text-surface-muted/60 focus:border-warning-ink';

interface LeafProps {
  /** Jamais un groupe : `FilterControl` les traite lui-même. L'exclusion est
   *  dans le TYPE et pas seulement dans un garde d'exécution, pour que le
   *  compilateur signale tout appelant qui lui passerait un groupe. */
  node: Exclude<FilterNode, { type: 'group' }>;
  /** Valeur courante du nœud, ou `undefined` s'il est à son défaut. */
  current: FilterChange | undefined;
  onSet: (next: ChangeBody | null) => void;
  /** Vrai pour un enfant de groupe : le nœud se rend en pastille, de sorte
   *  qu'un groupe de 24 genres s'enroule au lieu d'empiler 24 lignes. */
  dense?: boolean;
}

/** Rend un nœud terminal. Ne sait rien de son adressage : l'appelant lui donne
 *  la valeur courante et reçoit la nouvelle — c'est ce qui permet au même
 *  composant de servir à la racine et dans un groupe. */
const Leaf: React.FC<LeafProps> = ({ node, current, onSet, dense = false }) => {
  const id = useId();

  if (node.type === 'header') {
    return <p className={`${LABEL} pt-3`}>{node.name}</p>;
  }
  if (node.type === 'separator') return <hr className="my-2 border-surface-text/10" />;
  if (node.type === 'unsupported') {
    return (
      <p className={`${ROW} text-xs italic text-surface-muted/60`}>
        {node.name} — type de filtre non pris en charge
      </p>
    );
  }

  if (node.type === 'checkbox') {
    const checked = current?.checkBoxState ?? node.default;
    const onChange = (next: boolean) =>
      onSet(next === node.default ? null : { checkBoxState: next });

    // Dans un groupe, la case devient une pastille : l'input reste un vrai
    // `checkbox` (donc lisible par un lecteur d'écran et pilotable au clavier),
    // seul son rendu change.
    if (dense) {
      return (
        <label
          className={`${PILL} cursor-pointer ${
            checked
              ? 'border-warning-ink/60 bg-[#FDB913]/15 text-warning-ink'
              : 'border-surface-text/15 text-surface-muted hover:border-surface-text/40 hover:text-surface-text'
          }`}
        >
          <input
            type="checkbox"
            aria-label={node.name}
            checked={checked}
            onChange={(e) => onChange(e.target.checked)}
            className="peer sr-only"
          />
          <span className="peer-focus-visible:underline">{node.name}</span>
        </label>
      );
    }

    return (
      <label className={ROW} htmlFor={id}>
        <input
          id={id}
          type="checkbox"
          aria-label={node.name}
          checked={checked}
          onChange={(e) => onChange(e.target.checked)}
          className="h-4 w-4 rounded border-surface-text/25 accent-[#FDB913]"
        />
        <span className="text-sm text-surface-text">{node.name}</span>
      </label>
    );
  }

  if (node.type === 'tristate') {
    const state = current?.triState ?? node.default;
    const next = TRI_CYCLE[state];
    return (
      <button
        type="button"
        className={`${PILL} ${TRI_PILL[state]}`}
        aria-label={`${node.name} (${TRI_LABEL[state]})`}
        onClick={() => onSet(next === node.default ? null : { triState: next })}
      >
        <span aria-hidden="true" className="no-underline">
          {TRI_SIGN[state]}
        </span>
        {node.name}
      </button>
    );
  }

  if (node.type === 'text') {
    const value = current?.textState ?? node.default;
    return (
      <label className="flex flex-col gap-1.5" htmlFor={id}>
        <span className={LABEL}>{node.name}</span>
        <input
          id={id}
          type="text"
          aria-label={node.name}
          value={value}
          onChange={(e) =>
            onSet(e.target.value === node.default ? null : { textState: e.target.value })
          }
          className={INPUT}
        />
      </label>
    );
  }

  if (node.type === 'select') {
    const value = current?.selectState ?? node.default;
    return (
      <label className="flex flex-col gap-1.5" htmlFor={id}>
        <span className={LABEL}>{node.name}</span>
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

  // Le tri est le seul contrôle qui commande TOUT le catalogue, pas une facette :
  // il reçoit sa propre carte, à part des groupes, plutôt que de flotter entre eux.
  const sort = current?.sortState ?? node.default;
  const emit = (index: number, ascending: boolean) =>
    onSet(
      index === node.default.index && ascending === node.default.ascending
        ? null
        : { sortState: { index, ascending } },
    );
  return (
    <div className="rounded-xl border border-surface-text/10 bg-surface-bg/60 p-3">
      <label htmlFor={id} className={LABEL}>
        {node.name}
      </label>
      <div className="mt-1.5 flex items-center gap-2">
        <select
          id={id}
          aria-label={node.name}
          value={sort.index}
          onChange={(e) => emit(Number(e.target.value), sort.ascending)}
          className={`${INPUT} flex-1`}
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
          className="inline-flex items-center gap-1.5 rounded-xl border border-surface-text/15 px-3 py-2 text-xs font-black uppercase tracking-wider text-surface-muted transition-colors hover:border-warning-ink hover:text-surface-text focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-warning-ink"
        >
          <span aria-hidden="true">{sort.ascending ? '↑' : '↓'}</span>
          {sort.ascending ? 'Croissant' : 'Décroissant'}
        </button>
      </div>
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
    <section
      className={`rounded-xl border transition-colors ${
        activeCount > 0
          ? 'border-warning-ink/30 bg-[#FDB913]/[0.04]'
          : 'border-surface-text/10 bg-surface-text/[0.02]'
      }`}
    >
      <button
        type="button"
        onClick={() => setOpen((wasOpen) => !wasOpen)}
        aria-expanded={open}
        className="flex w-full items-center justify-between gap-3 rounded-xl p-3 text-left focus-visible:outline focus-visible:outline-2 focus-visible:-outline-offset-2 focus-visible:outline-warning-ink"
      >
        <span className="flex min-w-0 items-center gap-2">
          <span
            aria-hidden="true"
            className={`text-surface-muted transition-transform ${open ? 'rotate-90' : ''}`}
          >
            ▸
          </span>
          <span className="truncate text-sm font-bold text-surface-text">{node.name}</span>
        </span>
        <span className="flex shrink-0 items-center gap-2 text-xs">
          {activeCount > 0 && (
            <span className="rounded-full bg-[#FDB913]/20 px-2 py-0.5 font-semibold text-warning-ink">
              {activeCount} actifs
            </span>
          )}
          <span className="tabular-nums text-surface-muted">{node.filters.length}</span>
        </span>
      </button>

      {open && (
        <div className="space-y-3 px-3 pb-3">
          {node.filters.length > GROUP_SEARCH_THRESHOLD && (
            <input
              id={searchId}
              type="text"
              aria-label={`Rechercher dans ${node.name}`}
              value={search}
              placeholder={`Filtrer les ${node.filters.length} entrées…`}
              onChange={(e) => setSearch(e.target.value)}
              className={`${INPUT} w-full`}
            />
          )}
          <div className="flex flex-wrap gap-2">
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
                  className="w-full py-1 text-xs italic text-surface-muted/60"
                >
                  {child.name} — groupe imbriqué non pris en charge
                </p>
              ) : (
                <Leaf
                  key={`${child.position}-${child.name}`}
                  node={child}
                  dense
                  current={findChildChange(changes, node.position, child.position)}
                  onSet={(next) =>
                    onChange(setChildChange(changes, node.position, child.position, next))
                  }
                />
              ),
            )}
          </div>
          {visibleChildren.length === 0 && (
            <p className="text-xs italic text-surface-muted/60">Aucune entrée ne correspond.</p>
          )}
        </div>
      )}
    </section>
  );
};
