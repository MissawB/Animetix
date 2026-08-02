import { apiClient } from '../../../../utils/apiClient';

export type TriState = 'IGNORE' | 'INCLUDE' | 'EXCLUDE';
export interface SortSelection {
  index: number;
  ascending: boolean;
}

/** L'arbre déclaré par une source. `position` est l'INDEX du nœud dans la liste
 *  de son parent : c'est l'adresse qu'attend Suwayomi. */
export type FilterNode =
  | { type: 'header'; position: number; name: string }
  | { type: 'separator'; position: number; name: string }
  | { type: 'unsupported'; position: number; name: string }
  | { type: 'text'; position: number; name: string; default: string }
  | { type: 'checkbox'; position: number; name: string; default: boolean }
  | { type: 'tristate'; position: number; name: string; default: TriState }
  | { type: 'select'; position: number; name: string; values: string[]; default: number }
  | { type: 'sort'; position: number; name: string; values: string[]; default: SortSelection }
  | { type: 'group'; position: number; name: string; filters: FilterNode[] };

/** Un changement, au format attendu par Suwayomi. `groupChange` ne porte QU'UN
 *  changement : modifier deux enfants d'un même groupe produit deux entrées de
 *  même `position`. La liste n'est donc pas indexée par position. */
export interface FilterChange {
  position: number;
  checkBoxState?: boolean;
  triState?: TriState;
  selectState?: number;
  textState?: string;
  sortState?: SortSelection;
  groupChange?: FilterChange;
}

export type ChangeBody = Omit<FilterChange, 'position'>;

export const fetchSourceFilters = (sourceId: string): Promise<FilterNode[]> =>
  apiClient(`/api/v1/explore/suwayomi/filters/?source_id=${encodeURIComponent(sourceId)}`, {
    skipToast: true,
  });

/** Chaîne vide quand rien n'est sélectionné, pour que la requête reste celle
 *  d'aujourd'hui — y compris sa clé de cache côté serveur. */
export const encodeFilters = (changes: FilterChange[]): string =>
  changes.length ? JSON.stringify(changes) : '';

/** Une entrée racine est celle qui ne porte pas de `groupChange`. */
export const findRootChange = (changes: FilterChange[], position: number) =>
  changes.find((c) => c.position === position && !c.groupChange);

export const findChildChange = (
  changes: FilterChange[],
  groupPosition: number,
  childPosition: number,
) =>
  changes.find((c) => c.position === groupPosition && c.groupChange?.position === childPosition)
    ?.groupChange;

const sorted = (changes: FilterChange[]) =>
  [...changes].sort(
    (a, b) =>
      a.position - b.position || (a.groupChange?.position ?? -1) - (b.groupChange?.position ?? -1),
  );

/** `null` retire l'entrée : une valeur revenue à son défaut sort de la liste,
 *  sinon le compteur de filtres actifs annonce plus qu'il n'y en a. */
export const setRootChange = (
  changes: FilterChange[],
  position: number,
  next: ChangeBody | null,
): FilterChange[] => {
  const rest = changes.filter((c) => !(c.position === position && !c.groupChange));
  return next ? sorted([...rest, { position, ...next }]) : rest;
};

export const setChildChange = (
  changes: FilterChange[],
  groupPosition: number,
  childPosition: number,
  next: ChangeBody | null,
): FilterChange[] => {
  const rest = changes.filter(
    (c) => !(c.position === groupPosition && c.groupChange?.position === childPosition),
  );
  return next
    ? sorted([
        ...rest,
        { position: groupPosition, groupChange: { position: childPosition, ...next } },
      ])
    : rest;
};

/** Le nombre de FEUILLES actives : une entrée de groupe compte pour son enfant,
 *  pas pour le groupe. C'est ce qu'affiche le bouton « Filtres (n) ». */
export const countActiveFilters = (changes: FilterChange[]): number =>
  changes.reduce(
    (total, c) => total + (c.groupChange ? countActiveFilters([c.groupChange]) : 1),
    0,
  );

/** Décidé sur la FORME, jamais sur le nom : un groupe intitulé « Sort » n'est
 *  pas un tri. Recurse dans les groupes — le backend interroge `... on
 *  SortFilter` aux DEUX niveaux, donc une source peut parfaitement déclarer
 *  son tri à l'intérieur d'un groupe. */
export const sourceHasSort = (nodes: FilterNode[]): boolean =>
  nodes.some(
    (node) => node.type === 'sort' || (node.type === 'group' && sourceHasSort(node.filters)),
  );

/** Une sélection active, telle qu'on la montre à l'utilisateur : le libellé du
 *  nœud, le groupe qui le contient s'il y en a un, et de quoi la retirer. */
export interface ActiveFilterChip {
  /** Position racine — celle du groupe quand `childPosition` est défini. */
  position: number;
  childPosition?: number;
  label: string;
  group?: string;
  tone: 'include' | 'exclude' | 'plain';
}

const leafChip = (
  node: Exclude<FilterNode, { type: 'group' }>,
  change: FilterChange,
): Omit<ActiveFilterChip, 'position'> | null => {
  switch (node.type) {
    case 'checkbox':
      return { label: node.name, tone: 'plain' };
    case 'tristate':
      return { label: node.name, tone: change.triState === 'EXCLUDE' ? 'exclude' : 'include' };
    case 'text':
      return { label: `${node.name} : ${change.textState}`, tone: 'plain' };
    case 'select':
      return {
        label: `${node.name} : ${node.values[change.selectState ?? 0] ?? ''}`,
        tone: 'plain',
      };
    case 'sort':
      return {
        label: `${node.name} : ${node.values[change.sortState?.index ?? 0] ?? ''}`,
        tone: 'plain',
      };
    default:
      // `header`, `separator`, `unsupported` ne portent aucun état : s'ils
      // apparaissent ici, la sélection désigne un nœud qui ne se règle pas.
      return null;
  }
};

/** Traduit une sélection en pastilles lisibles, en la confrontant à l'arbre.
 *
 *  C'est le seul endroit qui sait relier une `position` à un libellé : la
 *  sélection ne porte que des index, et un utilisateur ne peut pas savoir ce
 *  qu'il a coché sans déplier chaque groupe. Un changement qui ne correspond à
 *  aucun nœud est ignoré plutôt que rendu — il n'y a rien de vrai à en dire. */
export const describeActiveFilters = (
  nodes: FilterNode[],
  changes: FilterChange[],
): ActiveFilterChip[] =>
  changes.flatMap((change) => {
    const root = nodes.find((n) => n.position === change.position);
    if (!root) return [];

    if (change.groupChange) {
      if (root.type !== 'group') return [];
      const child = root.filters.find((c) => c.position === change.groupChange?.position);
      if (!child || child.type === 'group') return [];
      const described = leafChip(child, change.groupChange);
      return described
        ? [
            {
              ...described,
              position: change.position,
              childPosition: change.groupChange.position,
              group: root.name,
            },
          ]
        : [];
    }

    if (root.type === 'group') return [];
    const described = leafChip(root, change);
    return described ? [{ ...described, position: change.position }] : [];
  });
