import { describe, it, expect, vi, beforeEach } from 'vitest';
import { render, screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import React from 'react';
import { LibraryBackupPanel } from '../LibraryBackupPanel';
import { exportLibrary, importLibrary } from '../libraryBackupService';

vi.mock('../libraryBackupService', () => ({
  exportLibrary: vi.fn(),
  importLibrary: vi.fn(),
}));

const file = (content: unknown) =>
  new File([JSON.stringify(content)], 'bibliotheque.json', { type: 'application/json' });

// Le composant invalide des caches React Query après un import réussi (la
// bibliothèque doit refléter le nouvel état) : il lui faut donc un
// QueryClientProvider, comme CategoryManagerModal.test.tsx pour la même
// raison.
const renderPanel = () => {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(React.createElement(QueryClientProvider, { client }, <LibraryBackupPanel />));
};

describe('LibraryBackupPanel', () => {
  beforeEach(() => vi.clearAllMocks());

  it('warns that the exported file is not portable when Suwayomi was unreachable', async () => {
    vi.mocked(exportLibrary).mockResolvedValue({ portable: false, works: [] });
    const user = userEvent.setup();
    renderPanel();

    await user.click(screen.getByRole('button', { name: /exporter/i }));

    expect(await screen.findByText(/pas portable/i)).toBeInTheDocument();
  });

  it('says nothing about portability when the file is portable', async () => {
    vi.mocked(exportLibrary).mockResolvedValue({ portable: true, works: [] });
    const user = userEvent.setup();
    renderPanel();

    await user.click(screen.getByRole('button', { name: /exporter/i }));

    expect(screen.queryByText(/pas portable/i)).not.toBeInTheDocument();
  });

  // Le rapport est le SEUL endroit où l'utilisateur apprend qu'une œuvre n'a pas
  // été rattachée : sans lui, la perte est silencieuse.
  it('reports how much was applied and names what was skipped', async () => {
    vi.mocked(importLibrary).mockResolvedValue({
      applied: 3,
      skipped: [{ title: 'Introuvable', reason: 'unresolved' }],
    });
    const user = userEvent.setup();
    renderPanel();

    await user.upload(
      screen.getByLabelText(/importer/i),
      file({ format: 'animetix-manga-library', version: 1, works: [] }),
    );

    expect(await screen.findByText(/3/)).toBeInTheDocument();
    expect(await screen.findByText(/Introuvable/)).toBeInTheDocument();
  });

  it('shows nothing skipped when everything was restored', async () => {
    vi.mocked(importLibrary).mockResolvedValue({ applied: 2, skipped: [] });
    const user = userEvent.setup();
    renderPanel();

    await user.upload(
      screen.getByLabelText(/importer/i),
      file({ format: 'animetix-manga-library', version: 1, works: [] }),
    );

    expect(await screen.findByText(/2/)).toBeInTheDocument();
    expect(screen.queryByText(/ignor/i)).not.toBeInTheDocument();
  });
});
