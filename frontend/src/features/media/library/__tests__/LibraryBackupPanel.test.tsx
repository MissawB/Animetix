import { describe, it, expect, vi, beforeEach } from 'vitest';
import { render, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import React from 'react';
import { LibraryBackupPanel } from '../LibraryBackupPanel';
import { exportLibrary, importLibrary } from '../libraryBackupService';
import { mangaFavoritesKey } from '../../../manga-reader/progress/useMangaProgress';
import { categoriesKey, mangaCategoriesRootKey } from '../../categories/useCategories';

vi.mock('../libraryBackupService', () => ({
  exportLibrary: vi.fn(),
  importLibrary: vi.fn(),
}));

const file = (content: unknown) =>
  new File([JSON.stringify(content)], 'bibliotheque.json', { type: 'application/json' });

// Le composant invalide des caches React Query après un import réussi (la
// bibliothèque doit refléter le nouvel état) : il lui faut donc un
// QueryClientProvider, comme CategoryManagerModal.test.tsx pour la même
// raison. `client` est exposé au module pour espionner `invalidateQueries`.
let client: QueryClient;

const renderPanel = () => {
  client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(React.createElement(QueryClientProvider, { client }, <LibraryBackupPanel />));
};

beforeEach(() => {
  vi.clearAllMocks();
  // jsdom n'implémente ni `URL.createObjectURL` ni `.revokeObjectURL` (à la
  // différence de `useChapterPages.test.ts`, qui les stubbe pour la même
  // raison) : sans ce stub, le chemin de téléchargement de `handleExport`
  // lève un `TypeError` immédiatement avalé par son propre `catch`, et les
  // deux tests de portabilité passaient pour une raison sans rapport avec
  // leur nom — aucun fichier n'était jamais réellement produit.
  vi.stubGlobal('URL', {
    ...URL,
    createObjectURL: vi.fn(() => 'blob:fake'),
    revokeObjectURL: vi.fn(),
  });
  // `link.click()` sur une ancre `href="blob:fake"` déclenche une navigation
  // que jsdom n'implémente pas ("Not implemented: navigation...") : neutralisé
  // pour observer l'appel sans le bruit.
  vi.spyOn(HTMLAnchorElement.prototype, 'click').mockImplementation(() => {});
});

describe('LibraryBackupPanel', () => {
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

  // I2 (revue) : le chemin Blob/ancre/révocation n'était exécuté par AUCUN
  // test avant ce round — les deux tests ci-dessus prouvent seulement l'état
  // React, jamais qu'un fichier parte réellement.
  it('builds a downloadable blob and revokes its object URL after export', async () => {
    vi.mocked(exportLibrary).mockResolvedValue({ portable: true, works: [{ title: 'Naruto' }] });
    const user = userEvent.setup();
    renderPanel();

    await user.click(screen.getByRole('button', { name: /exporter/i }));

    await waitFor(() => expect(URL.revokeObjectURL).toHaveBeenCalledWith('blob:fake'));
    expect(URL.createObjectURL).toHaveBeenCalledWith(expect.any(Blob));
    expect(HTMLAnchorElement.prototype.click).toHaveBeenCalledTimes(1);
  });

  // I4 (revue) : `notPortable` n'était jamais remis à `false`, donc la
  // bannière d'un export réussi précédent survivait à un export suivant qui
  // échoue au réseau — lue à tort comme le résultat du second.
  it('clears a previous non-portable banner once a new export fails', async () => {
    vi.mocked(exportLibrary)
      .mockResolvedValueOnce({ portable: false, works: [] })
      .mockRejectedValueOnce(new Error('down'));
    const user = userEvent.setup();
    renderPanel();
    const exportButton = screen.getByRole('button', { name: /exporter/i });

    await user.click(exportButton);
    expect(await screen.findByText(/pas portable/i)).toBeInTheDocument();

    await user.click(exportButton);
    await waitFor(() => expect(screen.queryByText(/pas portable/i)).not.toBeInTheDocument());
  });

  // Le rapport est le SEUL endroit où l'utilisateur apprend qu'une œuvre n'a pas
  // été rattachée : sans lui, la perte est silencieuse.
  it('reports how much was applied and names what was skipped, with its reason', async () => {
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
    // M1 (revue) : `/Introuvable/` seul ne prouve pas que le MOTIF est rendu
    // à côté du titre — `reasonLabel()` n'était couvert par rien.
    expect(
      await screen.findByText(/Introuvable\s*—\s*introuvable dans le catalogue local/),
    ).toBeInTheDocument();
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

  // I3 (revue) : les trois invalidations étaient correctes sur le fond
  // (mêmes clés que useCategories.ts) mais rien ne les asserait.
  it('invalidates the favorites, categories and per-work categories caches after a successful import', async () => {
    vi.mocked(importLibrary).mockResolvedValue({ applied: 1, skipped: [] });
    const user = userEvent.setup();
    renderPanel();
    const invalidateSpy = vi.spyOn(client, 'invalidateQueries');

    await user.upload(
      screen.getByLabelText(/importer/i),
      file({ format: 'animetix-manga-library', version: 1, works: [] }),
    );

    await screen.findByText(/1/);
    expect(invalidateSpy).toHaveBeenCalledWith({ queryKey: mangaFavoritesKey });
    expect(invalidateSpy).toHaveBeenCalledWith({ queryKey: categoriesKey });
    expect(invalidateSpy).toHaveBeenCalledWith({ queryKey: mangaCategoriesRootKey });
  });

  // I4 (revue) : `report` n'était jamais remis à `null`, donc le rapport
  // d'un import réussi précédent restait affiché après un import suivant qui
  // échoue — lu à tort comme le résultat du second.
  it('clears a previous success report once a new import fails', async () => {
    vi.mocked(importLibrary)
      .mockResolvedValueOnce({ applied: 3, skipped: [] })
      .mockRejectedValueOnce(new Error('rejected by server'));
    const user = userEvent.setup();
    renderPanel();
    const input = screen.getByLabelText(/importer/i);
    const validFile = file({ format: 'animetix-manga-library', version: 1, works: [] });

    await user.upload(input, validFile);
    expect(await screen.findByText(/3/)).toBeInTheDocument();

    await user.upload(input, validFile);
    await waitFor(() => expect(screen.queryByText(/3/)).not.toBeInTheDocument());
  });
});
