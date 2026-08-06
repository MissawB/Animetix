import { describe, it, expect } from 'vitest';
import {
  countActiveFilters,
  describeActiveFilters,
  encodeFilters,
  findChildChange,
  findRootChange,
  setChildChange,
  setRootChange,
  sourceHasSort,
  type FilterChange,
  type FilterNode,
} from '../filterService';

describe('selection helpers', () => {
  it('adds, replaces and removes a root change', () => {
    let sel: FilterChange[] = [];
    sel = setRootChange(sel, 3, { checkBoxState: true });
    expect(sel).toEqual([{ position: 3, checkBoxState: true }]);

    sel = setRootChange(sel, 3, { checkBoxState: false });
    expect(sel).toEqual([{ position: 3, checkBoxState: false }]);

    // `null` retire l'entrée : une valeur revenue à son défaut ne doit pas
    // rester dans la liste, sinon le compteur ment.
    sel = setRootChange(sel, 3, null);
    expect(sel).toEqual([]);
  });

  it('keeps one entry per changed child of the same group', () => {
    // `groupChange` ne porte qu'UN changement : deux enfants cochés = deux
    // entrées de même position. Les traiter comme une clé unique en perdrait un.
    let sel: FilterChange[] = [];
    sel = setChildChange(sel, 9, 17, { triState: 'INCLUDE' });
    sel = setChildChange(sel, 9, 0, { triState: 'INCLUDE' });

    expect(sel).toHaveLength(2);
    expect(sel.every((c) => c.position === 9)).toBe(true);
    expect(findChildChange(sel, 9, 17)?.triState).toBe('INCLUDE');
    expect(findChildChange(sel, 9, 0)?.triState).toBe('INCLUDE');
  });

  it('replaces only the targeted child', () => {
    let sel = setChildChange(setChildChange([], 9, 17, { triState: 'INCLUDE' }), 9, 0, {
      triState: 'INCLUDE',
    });
    sel = setChildChange(sel, 9, 17, { triState: 'EXCLUDE' });

    expect(sel).toHaveLength(2);
    expect(findChildChange(sel, 9, 17)?.triState).toBe('EXCLUDE');
    expect(findChildChange(sel, 9, 0)?.triState).toBe('INCLUDE');
  });

  it('removes a single child without touching its siblings', () => {
    let sel = setChildChange(setChildChange([], 9, 17, { triState: 'INCLUDE' }), 9, 0, {
      triState: 'INCLUDE',
    });
    sel = setChildChange(sel, 9, 17, null);

    expect(sel).toHaveLength(1);
    expect(findChildChange(sel, 9, 0)?.triState).toBe('INCLUDE');
  });

  it('finds a root change without confusing it with a group entry', () => {
    const sel = setChildChange(setRootChange([], 2, { checkBoxState: true }), 9, 0, {
      triState: 'INCLUDE',
    });
    expect(findRootChange(sel, 2)?.checkBoxState).toBe(true);
    expect(findRootChange(sel, 9)).toBeUndefined();
  });

  it('counts leaves, not entries', () => {
    const sel = setChildChange(
      setChildChange(setRootChange([], 2, { checkBoxState: true }), 9, 0, { triState: 'INCLUDE' }),
      9,
      17,
      { triState: 'EXCLUDE' },
    );
    expect(countActiveFilters(sel)).toBe(3);
  });

  it('encodes nothing when the selection is empty', () => {
    expect(encodeFilters([])).toBe('');
    expect(encodeFilters([{ position: 1, checkBoxState: true }])).toBe(
      '[{"position":1,"checkBoxState":true}]',
    );
  });

  it('detects a sort filter by shape, never by name', () => {
    const withSort: FilterNode[] = [
      { type: 'group', position: 0, name: 'Genres', filters: [] },
      {
        type: 'sort',
        position: 1,
        name: 'Trier',
        values: ['A'],
        default: { index: 0, ascending: true },
      },
    ];
    const withoutSort: FilterNode[] = [{ type: 'group', position: 0, name: 'Sort', filters: [] }];
    expect(sourceHasSort(withSort)).toBe(true);
    // Un GROUPE nommé « Sort » n'est pas un tri : la décision est de forme.
    expect(sourceHasSort(withoutSort)).toBe(false);
  });

  it('detects a sort filter nested inside a group (fails on a flat predicate)', () => {
    // Le backend interroge `... on SortFilter` aux DEUX niveaux de l'arbre :
    // une source peut donc déclarer son tri À L'INTÉRIEUR d'un groupe. Un
    // prédicat qui ne regarde que la racine (`nodes.some(n => n.type ===
    // 'sort')`) rendrait `false` ici et laisserait la barre A→Z affichée sur
    // une source triée autrement qu'alphabétiquement.
    const sortNestedInGroup: FilterNode[] = [
      {
        type: 'group',
        position: 0,
        name: 'Genres',
        filters: [
          {
            type: 'sort',
            position: 0,
            name: 'Trier',
            values: ['A'],
            default: { index: 0, ascending: true },
          },
        ],
      },
    ];
    expect(sourceHasSort(sortNestedInGroup)).toBe(true);
  });

  // L'invariant central de la fonctionnalité : une entrée racine et des entrées
  // de groupe peuvent partager la MÊME position. Chaque fonction ne doit toucher
  // que les siennes — un prédicat simplifié à `c.position === position` détruirait
  // les voisines sans qu'aucun autre test ne bronche.
  it('never lets a root change and a group change at the same position destroy each other', () => {
    let sel: FilterChange[] = [];
    sel = setRootChange(sel, 9, { checkBoxState: true });
    sel = setChildChange(sel, 9, 0, { triState: 'INCLUDE' });
    sel = setChildChange(sel, 9, 17, { triState: 'EXCLUDE' });
    expect(sel).toHaveLength(3);

    // Remplacer la racine laisse les deux enfants intacts.
    sel = setRootChange(sel, 9, { checkBoxState: false });
    expect(sel).toHaveLength(3);
    expect(findRootChange(sel, 9)?.checkBoxState).toBe(false);
    expect(findChildChange(sel, 9, 0)?.triState).toBe('INCLUDE');
    expect(findChildChange(sel, 9, 17)?.triState).toBe('EXCLUDE');

    // Retirer un enfant laisse la racine ET l'autre enfant intacts.
    sel = setChildChange(sel, 9, 0, null);
    expect(sel).toHaveLength(2);
    expect(findRootChange(sel, 9)?.checkBoxState).toBe(false);
    expect(findChildChange(sel, 9, 17)?.triState).toBe('EXCLUDE');

    // Retirer la racine laisse l'enfant restant.
    sel = setRootChange(sel, 9, null);
    expect(sel).toHaveLength(1);
    expect(findRootChange(sel, 9)).toBeUndefined();
    expect(findChildChange(sel, 9, 17)?.triState).toBe('EXCLUDE');
  });
});

// La sélection ne porte que des index : c'est `describeActiveFilters` qui la
// rend lisible en la confrontant à l'arbre. Sans elle, savoir ce qu'on a coché
// demande de déplier les neuf groupes d'une source comme MangaDex.
describe('describeActiveFilters', () => {
  const TREE: FilterNode[] = [
    { type: 'checkbox', position: 0, name: 'Has chapters', default: false },
    {
      type: 'group',
      position: 9,
      name: 'Genre',
      filters: [
        { type: 'tristate', position: 0, name: 'Action', default: 'IGNORE' },
        { type: 'tristate', position: 17, name: 'Sci-Fi', default: 'IGNORE' },
      ],
    },
    {
      type: 'sort',
      position: 5,
      name: 'Sort',
      values: ['Alphabetic', 'Follows'],
      default: { index: 0, ascending: true },
    },
  ];

  it('names a group child by its own label and carries its group', () => {
    const chips = describeActiveFilters(TREE, [
      { position: 9, groupChange: { position: 17, triState: 'INCLUDE' } },
    ]);
    expect(chips).toEqual([
      { position: 9, childPosition: 17, label: 'Sci-Fi', group: 'Genre', tone: 'include' },
    ]);
  });

  it('distinguishes an exclusion from an inclusion', () => {
    const chips = describeActiveFilters(TREE, [
      { position: 9, groupChange: { position: 0, triState: 'EXCLUDE' } },
    ]);
    expect(chips[0].tone).toBe('exclude');
  });

  it('keeps one chip per changed child of the same group', () => {
    // Les doublons de `position` sont légitimes : les fondre en une seule
    // pastille rendrait un filtre impossible à retirer.
    const chips = describeActiveFilters(TREE, [
      { position: 9, groupChange: { position: 0, triState: 'INCLUDE' } },
      { position: 9, groupChange: { position: 17, triState: 'EXCLUDE' } },
    ]);
    expect(chips.map((c) => c.label)).toEqual(['Action', 'Sci-Fi']);
    expect(chips.map((c) => c.childPosition)).toEqual([0, 17]);
  });

  it('spells out the chosen value for a sort', () => {
    const chips = describeActiveFilters(TREE, [
      { position: 5, sortState: { index: 1, ascending: false } },
    ]);
    expect(chips[0]).toMatchObject({ label: 'Sort : Follows', tone: 'plain' });
  });

  it('names a root checkbox without a group', () => {
    const chips = describeActiveFilters(TREE, [{ position: 0, checkBoxState: true }]);
    expect(chips[0]).toMatchObject({ label: 'Has chapters', tone: 'plain' });
    expect(chips[0].group).toBeUndefined();
    expect(chips[0].childPosition).toBeUndefined();
  });

  it('ignores a change that matches no node in the tree', () => {
    // Une source peut changer d'arbre entre deux ouvertures : mieux vaut ne
    // rien dire qu'inventer un libellé pour une position qui n'existe plus.
    expect(describeActiveFilters(TREE, [{ position: 99, checkBoxState: true }])).toEqual([]);
    expect(
      describeActiveFilters(TREE, [
        { position: 9, groupChange: { position: 42, triState: 'INCLUDE' } },
      ]),
    ).toEqual([]);
  });
});
