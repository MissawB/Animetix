import { render, screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { describe, it, expect, vi, beforeEach } from 'vitest';
import React from 'react';
import * as apiMod from '../../../../../utils/apiClient';
import { SourceFiltersModal } from '../SourceFiltersModal';
import { useFilterSelection } from '../useSourceFilters';

const TREE = [
  { type: 'checkbox', position: 0, name: 'Has chapters', default: false },
  {
    type: 'sort',
    position: 1,
    name: 'Sort',
    values: ['A', 'B'],
    default: { index: 0, ascending: true },
  },
];

const Harness: React.FC<{ onApplied?: () => void }> = ({ onApplied = vi.fn() }) => {
  const selection = useFilterSelection('42');
  return (
    <>
      <span data-testid="applied">{JSON.stringify(selection.applied)}</span>
      <SourceFiltersModal
        sourceId="42"
        isOpen
        onClose={vi.fn()}
        selection={selection}
        onApplied={onApplied}
      />
    </>
  );
};

const renderModal = (onApplied?: () => void) => {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(
    <QueryClientProvider client={client}>
      <Harness onApplied={onApplied} />
    </QueryClientProvider>,
  );
};

const ToggleHarness: React.FC = () => {
  const selection = useFilterSelection('42');
  const [isOpen, setIsOpen] = React.useState(false);
  return (
    <>
      <button onClick={() => setIsOpen(true)}>ouvrir</button>
      <span data-testid="applied">{JSON.stringify(selection.applied)}</span>
      <SourceFiltersModal
        sourceId="42"
        isOpen={isOpen}
        onClose={() => setIsOpen(false)}
        selection={selection}
        onApplied={vi.fn()}
      />
    </>
  );
};

beforeEach(() => {
  vi.restoreAllMocks();
  vi.spyOn(apiMod, 'apiClient').mockResolvedValue(TREE);
});

describe('SourceFiltersModal', () => {
  it('renders the tree the source declares', async () => {
    renderModal();
    expect(await screen.findByRole('checkbox', { name: 'Has chapters' })).toBeInTheDocument();
    expect(screen.getByRole('combobox', { name: 'Sort' })).toBeInTheDocument();
  });

  it('applies nothing until the button is pressed', async () => {
    renderModal();
    await userEvent.click(await screen.findByRole('checkbox', { name: 'Has chapters' }));

    expect(screen.getByTestId('applied')).toHaveTextContent('[]');

    await userEvent.click(screen.getByRole('button', { name: /Appliquer/ }));
    expect(screen.getByTestId('applied')).toHaveTextContent('checkBoxState');
  });

  it('calls onApplied so the caller can go back to page 1', async () => {
    const onApplied = vi.fn();
    renderModal(onApplied);
    await userEvent.click(await screen.findByRole('checkbox', { name: 'Has chapters' }));
    await userEvent.click(screen.getByRole('button', { name: /Appliquer/ }));

    expect(onApplied).toHaveBeenCalled();
  });

  it('announces unapplied edits', async () => {
    renderModal();
    await userEvent.click(await screen.findByRole('checkbox', { name: 'Has chapters' }));
    expect(screen.getByText(/non appliquées/i)).toBeInTheDocument();
  });

  it('reset empties the draft without touching a previously applied selection', async () => {
    renderModal();
    // On applique une première sélection non vide...
    await userEvent.click(await screen.findByRole('checkbox', { name: 'Has chapters' }));
    await userEvent.click(screen.getByRole('button', { name: /Appliquer/ }));
    expect(screen.getByTestId('applied')).toHaveTextContent('checkBoxState');

    // ...puis on compose autre chose dans le brouillon (le tri, pas la même
    // case) sans l'appliquer.
    await userEvent.click(screen.getByRole('button', { name: /Sens du tri/ }));

    await userEvent.click(screen.getByRole('button', { name: /Réinitialiser/ }));

    // Le brouillon est vidé (la case revient à son défaut)...
    expect(screen.getByRole('checkbox', { name: 'Has chapters' })).not.toBeChecked();
    // ...mais l'APPLIQUÉ précédent, lui, a survécu au reset.
    expect(screen.getByTestId('applied')).toHaveTextContent('checkBoxState');
  });

  it('counts the active filters on the apply button', async () => {
    renderModal();
    await userEvent.click(await screen.findByRole('checkbox', { name: 'Has chapters' }));
    expect(screen.getByRole('button', { name: /Appliquer \(1\)/ })).toBeInTheDocument();
  });

  // Le rail d'actifs : sans lui, savoir ce qu'on a coché demande de déplier
  // chaque groupe. Chaque pastille se retire elle-même, sur le BROUILLON —
  // rien ne part avant « Appliquer ».
  it('lists the draft selection as removable chips', async () => {
    renderModal();
    await userEvent.click(await screen.findByRole('checkbox', { name: 'Has chapters' }));

    const chip = screen.getByRole('button', { name: 'Retirer Has chapters' });
    expect(chip).toBeInTheDocument();
    expect(screen.getByTestId('applied')).toHaveTextContent('[]');

    await userEvent.click(chip);
    expect(screen.queryByRole('button', { name: 'Retirer Has chapters' })).toBeNull();
    expect(screen.getByRole('checkbox', { name: 'Has chapters' })).not.toBeChecked();
    expect(screen.getByRole('button', { name: /Appliquer$/ })).toBeInTheDocument();
  });

  it('shows no chip rail when the draft is empty', async () => {
    renderModal();
    await screen.findByRole('checkbox', { name: 'Has chapters' });
    expect(screen.queryByText(/^Sélection \(/)).toBeNull();
  });

  it('surfaces an unreachable source instead of an empty panel', async () => {
    vi.spyOn(apiMod, 'apiClient').mockRejectedValue(
      Object.assign(new Error('down'), { status: 503 }),
    );
    renderModal();
    expect(await screen.findByText(/injoignable/i)).toBeInTheDocument();
  });

  it('discards an abandoned draft when the modal is reopened', async () => {
    // Composer puis renoncer ne doit rien laisser derrière : à la réouverture,
    // le brouillon est re-semé depuis l'APPLIQUÉ (vide ici), pas repris là où
    // on l'avait laissé. Sans l'effet de semis, la case resterait cochée.
    const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
    render(
      <QueryClientProvider client={client}>
        <ToggleHarness />
      </QueryClientProvider>,
    );

    await userEvent.click(screen.getByRole('button', { name: 'ouvrir' }));
    await userEvent.click(await screen.findByRole('checkbox', { name: 'Has chapters' }));
    expect(screen.getByRole('checkbox', { name: 'Has chapters' })).toBeChecked();

    // On ferme SANS appliquer.
    await userEvent.keyboard('{Escape}');
    expect(screen.getByTestId('applied')).toHaveTextContent('[]');

    await userEvent.click(screen.getByRole('button', { name: 'ouvrir' }));
    expect(await screen.findByRole('checkbox', { name: 'Has chapters' })).not.toBeChecked();
  });
});
