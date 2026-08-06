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

// Le panneau lit désormais `useAuthStore` lui-même (N1, revue) : mock
// contrôlable identique à celui de MangaLibraryPage.test.tsx, réinitialisé
// par défaut à « authentifié, résolu » pour ne pas affecter les tests
// existants — seuls les deux tests de garde à la fin le font varier.
let mockIsAuthenticated = true;
let mockIsAuthLoading = false;
vi.mock('../../../../store/authStore', () => {
  const state = () => ({
    isAuthenticated: mockIsAuthenticated,
    isLoading: mockIsAuthLoading,
  });
  const useAuthStore = Object.assign(
    (selector: (s: { isAuthenticated: boolean; isLoading: boolean }) => unknown) =>
      selector(state()),
    { getState: state },
  );
  return { useAuthStore };
});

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
  mockIsAuthenticated = true;
  mockIsAuthLoading = false;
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

    expect(await screen.findByText(/identité portable/i)).toBeInTheDocument();
  });

  it('says nothing about portability when the file is portable', async () => {
    vi.mocked(exportLibrary).mockResolvedValue({ portable: true, works: [] });
    const user = userEvent.setup();
    renderPanel();

    await user.click(screen.getByRole('button', { name: /exporter/i }));

    expect(screen.queryByText(/identité portable/i)).not.toBeInTheDocument();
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

    // N2 (revue) : `expect.any(Blob)` ne prouve que le TYPE, pas le contenu —
    // `new Blob([])` l'aurait aussi satisfait. Le fichier téléchargé EST le
    // livrable de cette fonctionnalité (le dépôt a déjà eu un bug de
    // recompression produisant du vide, 252c73de) : on vérifie ici qu'il
    // porte réellement la donnée servie par le mock.
    const blob = vi.mocked(URL.createObjectURL).mock.calls[0][0] as Blob;
    await expect(blob.text()).resolves.toContain('Naruto');

    // N2 (revue) : sans `download`, un clic sur un `href="blob:"` NAVIGUE au
    // lieu de télécharger — l'utilisateur verrait son JSON affiché dans
    // l'onglet plutôt qu'un fichier récupéré. Le spy sur le prototype capture
    // le `this` de l'appel via `mock.contexts`, pas besoin d'intercepter
    // `document.createElement`.
    const anchor = vi.mocked(HTMLAnchorElement.prototype.click).mock
      .contexts[0] as HTMLAnchorElement;
    expect(anchor.download).toBe('bibliotheque-animetix.json');
    expect(anchor.href).toBe('blob:fake');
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
    expect(await screen.findByText(/identité portable/i)).toBeInTheDocument();

    await user.click(exportButton);
    await waitFor(() => expect(screen.queryByText(/identité portable/i)).not.toBeInTheDocument());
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

  // C1 (revue finale de branche) : une œuvre pouvait être restaurée, toute sa
  // progression par chapitre jetée faute de lignes locales, et l'écran
  // annoncer « restaurée » sans un mot. `partial` est le canal qui le dit —
  // distinct de `skipped`, qui signifierait à tort que RIEN n'a été restauré.
  it('names the works whose chapter progress could only be partly applied', async () => {
    vi.mocked(importLibrary).mockResolvedValue({
      applied: 1,
      skipped: [],
      partial: [{ title: 'Naruto', missing_chapters: 3 }],
    });
    const user = userEvent.setup();
    renderPanel();

    await user.upload(
      screen.getByLabelText(/importer/i),
      file({ format: 'animetix-manga-library', version: 1, works: [] }),
    );

    expect(await screen.findByText(/Naruto\s*—\s*3 chapitre/)).toBeInTheDocument();
    // Le message doit dire QUOI FAIRE : la cause est réparable (les chapitres
    // n'existent en base qu'une fois la liste de l'œuvre ouverte) et l'import
    // est rejouable. Un simple constat laisserait l'utilisateur sans issue.
    expect(screen.getByText(/relance l'import/i)).toBeInTheDocument();
    // Ce n'est PAS une perte : rien ne doit partir dans le bloc des ignorées.
    expect(screen.queryByText(/ignor/i)).not.toBeInTheDocument();
  });

  // Un backend antérieur à `partial` n'envoie pas le champ : l'absence ne doit
  // ni planter ni afficher un bloc vide.
  it('shows nothing partial when the field is absent', async () => {
    vi.mocked(importLibrary).mockResolvedValue({ applied: 2, skipped: [] });
    const user = userEvent.setup();
    renderPanel();

    await user.upload(
      screen.getByLabelText(/importer/i),
      file({ format: 'animetix-manga-library', version: 1, works: [] }),
    );

    expect(await screen.findByText(/2/)).toBeInTheDocument();
    expect(screen.queryByText(/relance l'import/i)).not.toBeInTheDocument();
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

  // N1 (revue) : la garde vit désormais DANS le panneau plutôt que sur la
  // page mère, précisément pour distinguer « anonyme confirmé » de « pas
  // encore su » — copier le motif `isAuthenticated` seul aurait fait
  // apparaître le panneau APRÈS Firebase, sur une page déjà affichée.
  it('renders nothing for a confirmed anonymous visitor', () => {
    mockIsAuthenticated = false;
    mockIsAuthLoading = false;
    renderPanel();

    expect(screen.queryByRole('button', { name: /exporter/i })).not.toBeInTheDocument();
  });

  it('renders but keeps both controls disabled while auth is still resolving', () => {
    mockIsAuthenticated = false;
    mockIsAuthLoading = true;
    renderPanel();

    expect(screen.getByRole('button', { name: /exporter/i })).toBeDisabled();
    expect(screen.getByLabelText(/importer/i)).toBeDisabled();
  });
});
