import { render, screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { describe, it, expect, vi } from 'vitest';
import { FilterControl, GROUP_SEARCH_THRESHOLD } from '../FilterControl';
import type { FilterChange, FilterNode } from '../filterService';

const renderNode = (node: FilterNode, changes: FilterChange[] = []) => {
  const onChange = vi.fn();
  render(<FilterControl node={node} changes={changes} onChange={onChange} />);
  return onChange;
};

describe('FilterControl', () => {
  it('renders a header as inert text', () => {
    renderNode({ type: 'header', position: 0, name: 'Avancé' });
    expect(screen.getByText('Avancé')).toBeInTheDocument();
    expect(screen.queryByRole('button')).toBeNull();
    expect(screen.queryByRole('checkbox')).toBeNull();
  });

  it('renders a separator with no control', () => {
    const { container } = render(
      <FilterControl
        node={{ type: 'separator', position: 0, name: '' }}
        changes={[]}
        onChange={vi.fn()}
      />,
    );
    expect(container.querySelector('hr')).toBeInTheDocument();
  });

  it('renders an unsupported node as a disabled placeholder', () => {
    renderNode({ type: 'unsupported', position: 0, name: 'Mystère' });
    expect(screen.getByText(/Mystère/)).toBeInTheDocument();
  });

  it('reports a checkbox tick', async () => {
    const onChange = renderNode({
      type: 'checkbox',
      position: 3,
      name: 'Has chapters',
      default: false,
    });
    await userEvent.click(screen.getByRole('checkbox', { name: 'Has chapters' }));
    expect(onChange).toHaveBeenCalledWith([{ position: 3, checkBoxState: true }]);
  });

  it('drops the entry when a checkbox returns to its default', async () => {
    const onChange = renderNode(
      { type: 'checkbox', position: 3, name: 'Has chapters', default: false },
      [{ position: 3, checkBoxState: true }],
    );
    await userEvent.click(screen.getByRole('checkbox', { name: 'Has chapters' }));
    expect(onChange).toHaveBeenCalledWith([]);
  });

  // `renderNode` ne recâble PAS `changes` sur ce que `onChange` renvoie : le
  // composant est contrôlé par son parent. Chaque étape du cycle se teste donc
  // sur son propre rendu, en fournissant l'état de départ explicitement.
  it.each([
    ['IGNORE', undefined, 'INCLUDE'],
    ['INCLUDE', 'INCLUDE', 'EXCLUDE'],
    ['EXCLUDE', 'EXCLUDE', undefined],
  ] as const)('cycles a tri-state from %s', async (_label, from, to) => {
    const node: FilterNode = { type: 'tristate', position: 4, name: 'Gore', default: 'IGNORE' };
    const changes: FilterChange[] = from ? [{ position: 4, triState: from }] : [];

    const onChange = renderNode(node, changes);
    await userEvent.click(screen.getByRole('button', { name: /Gore/ }));

    // Revenir au défaut (IGNORE) RETIRE l'entrée au lieu de l'écrire, sinon le
    // compteur de filtres actifs compterait un filtre qui ne filtre rien.
    expect(onChange).toHaveBeenCalledWith(to ? [{ position: 4, triState: to }] : []);
  });

  it('announces the tri-state in its accessible name', () => {
    const node: FilterNode = { type: 'tristate', position: 4, name: 'Gore', default: 'IGNORE' };
    renderNode(node, [{ position: 4, triState: 'EXCLUDE' }]);
    expect(screen.getByRole('button', { name: 'Gore (exclu)' })).toBeInTheDocument();
  });

  it('reports the sort criterion and its direction', async () => {
    const onChange = renderNode({
      type: 'sort',
      position: 5,
      name: 'Sort',
      values: ['Alphabetic', 'Follows'],
      default: { index: 0, ascending: true },
    });
    await userEvent.selectOptions(screen.getByRole('combobox', { name: 'Sort' }), 'Follows');
    expect(onChange).toHaveBeenCalledWith([
      { position: 5, sortState: { index: 1, ascending: true } },
    ]);
  });

  it('reports a change of sort direction', async () => {
    const onChange = renderNode({
      type: 'sort',
      position: 5,
      name: 'Sort',
      values: ['Alphabetic', 'Follows'],
      default: { index: 0, ascending: true },
    });
    await userEvent.click(screen.getByRole('button', { name: /Sens du tri/ }));
    expect(onChange).toHaveBeenCalledWith([
      { position: 5, sortState: { index: 0, ascending: false } },
    ]);
  });

  it('reports a select choice', async () => {
    const onChange = renderNode({
      type: 'select',
      position: 6,
      name: 'Mode',
      values: ['AND', 'OR'],
      default: 0,
    });
    await userEvent.selectOptions(screen.getByRole('combobox', { name: 'Mode' }), 'OR');
    expect(onChange).toHaveBeenCalledWith([{ position: 6, selectState: 1 }]);
  });

  it('reports text input', async () => {
    // UNE frappe : le champ est contrôlé par `changes`, que `renderNode` ne
    // recâble pas. Taper « Miura » enverrait cinq fois « M ».
    const onChange = renderNode({ type: 'text', position: 7, name: 'Author', default: '' });
    await userEvent.type(screen.getByRole('textbox', { name: 'Author' }), 'M');
    expect(onChange).toHaveBeenCalledWith([{ position: 7, textState: 'M' }]);
  });

  it('drops the entry when the text returns to its default', async () => {
    const onChange = renderNode({ type: 'text', position: 7, name: 'Author', default: '' }, [
      { position: 7, textState: 'M' },
    ]);
    await userEvent.clear(screen.getByRole('textbox', { name: 'Author' }));
    expect(onChange).toHaveBeenCalledWith([]);
  });

  const group = (count: number): FilterNode => ({
    type: 'group',
    position: 9,
    name: 'Genre',
    filters: Array.from({ length: count }, (_, i) => ({
      type: 'checkbox' as const,
      position: i,
      name: `Genre ${i}`,
      default: false,
    })),
  });

  it('starts collapsed and shows its child count', () => {
    renderNode(group(24));
    expect(screen.getByText('24')).toBeInTheDocument();
    expect(screen.queryByRole('checkbox', { name: 'Genre 0' })).toBeNull();
  });

  it('reveals its children when expanded', async () => {
    renderNode(group(3));
    await userEvent.click(screen.getByRole('button', { name: /Genre/ }));
    expect(screen.getByRole('checkbox', { name: 'Genre 0' })).toBeInTheDocument();
  });

  it('offers a search box past the threshold and filters the labels', async () => {
    renderNode(group(20));
    await userEvent.click(screen.getByRole('button', { name: /Genre/ }));

    const search = screen.getByRole('textbox', { name: /Rechercher dans Genre/i });
    await userEvent.type(search, '17');

    expect(screen.getByRole('checkbox', { name: 'Genre 17' })).toBeInTheDocument();
    expect(screen.queryByRole('checkbox', { name: 'Genre 1' })).toBeNull();
  });

  it('offers no search box below the threshold', async () => {
    renderNode(group(4));
    await userEvent.click(screen.getByRole('button', { name: /Genre/ }));
    expect(screen.queryByRole('textbox', { name: /Rechercher dans/i })).toBeNull();
  });

  it.each([
    [GROUP_SEARCH_THRESHOLD, false],
    [GROUP_SEARCH_THRESHOLD + 1, true],
  ])('offers a search box for %i children: %s', async (count, expected) => {
    renderNode(group(count));
    await userEvent.click(screen.getByRole('button', { name: /Genre/ }));
    const search = screen.queryByRole('textbox', { name: /Rechercher dans Genre/i });
    expect(Boolean(search)).toBe(expected);
  });

  it('keeps one entry per changed child of the same group', async () => {
    const onChange = renderNode(group(3), [
      { position: 9, groupChange: { position: 0, checkBoxState: true } },
    ]);
    await userEvent.click(screen.getByRole('button', { name: /Genre/ }));
    await userEvent.click(screen.getByRole('checkbox', { name: 'Genre 1' }));

    expect(onChange).toHaveBeenCalledWith([
      { position: 9, groupChange: { position: 0, checkBoxState: true } },
      { position: 9, groupChange: { position: 1, checkBoxState: true } },
    ]);
  });

  it('badges how many of its children are active', () => {
    renderNode(group(24), [
      { position: 9, groupChange: { position: 0, checkBoxState: true } },
      { position: 9, groupChange: { position: 5, checkBoxState: true } },
    ]);
    expect(screen.getByText(/2 actifs/)).toBeInTheDocument();
  });
});
