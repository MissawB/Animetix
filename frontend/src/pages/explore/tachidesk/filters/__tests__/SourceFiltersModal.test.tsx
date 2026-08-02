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

  it('reset empties the draft without applying', async () => {
    renderModal();
    await userEvent.click(await screen.findByRole('checkbox', { name: 'Has chapters' }));
    await userEvent.click(screen.getByRole('button', { name: /Réinitialiser/ }));

    expect(screen.getByRole('checkbox', { name: 'Has chapters' })).not.toBeChecked();
    expect(screen.getByTestId('applied')).toHaveTextContent('[]');
  });

  it('counts the active filters on the apply button', async () => {
    renderModal();
    await userEvent.click(await screen.findByRole('checkbox', { name: 'Has chapters' }));
    expect(screen.getByRole('button', { name: /Appliquer \(1\)/ })).toBeInTheDocument();
  });

  it('surfaces an unreachable source instead of an empty panel', async () => {
    vi.spyOn(apiMod, 'apiClient').mockRejectedValue(
      Object.assign(new Error('down'), { status: 503 }),
    );
    renderModal();
    expect(await screen.findByText(/injoignable/i)).toBeInTheDocument();
  });
});
