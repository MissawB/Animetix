import React from 'react';
import { render, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { MemoryRouter } from 'react-router-dom';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { vi, describe, it, expect, beforeEach } from 'vitest';
import TachideskExplorerPage from '../TachideskExplorerPage';
import { useAuthStore } from '../../../store/authStore';

// Identité de la source d'une œuvre ouverte depuis l'éventail multi-source.
// Fichier séparé des autres suites de la page pour rester sous le plafond de
// lignes du repo.

const queryClient = new QueryClient({ defaultOptions: { queries: { retry: false } } });

const mockNavigate = vi.fn();
vi.mock('react-router-dom', async (importOriginal) => {
  const actual = await importOriginal<typeof import('react-router-dom')>();
  return { ...actual, useNavigate: () => mockNavigate };
});

vi.mock('../../../features/manga-reader/offline/useDownloadQueue', () => ({
  useDownloadQueue: (selector?: (s: unknown) => unknown) => {
    const store = { add: vi.fn(), items: [], state: 'idle', activeProgress: 0 };
    return selector ? selector(store) : store;
  },
  useDownloadQueueRunner: () => {},
}));

// Le sélecteur se fixe sur la PREMIÈRE source ('1'), mais seule la source '2'
// rend un résultat : la carte cliquée vient donc d'une section dont la source
// n'est pas celle du sélecteur — la configuration exacte du bug.
const mockSources = [
  { id: '1', name: 'MangaDex', lang: 'en' },
  { id: '2', name: 'AnimeSama', lang: 'fr' },
];

const mockFetch = () =>
  vi.fn(async (url: RequestInfo | URL) => {
    const u = typeof url === 'string' ? url : url.toString();
    const json = async () => {
      // L'arbre de filtres est un tableau : le rendre en objet fait planter
      // `filterService` au premier rendu.
      if (u.includes('/filters/')) return [];
      if (u.includes('/sources/')) return mockSources;
      if (u.includes('/search/')) {
        return { mangas: u.includes('source_id=2&') ? [{ id: '1861', title: 'Naruto' }] : [] };
      }
      if (u.includes('/manga-chapters/'))
        return [{ id: 'c1', name: 'Chapitre 1', chapterNumber: 1 }];
      if (u.includes('/favorite/')) return { is_favorite: false, status: null };
      return {};
    };
    return { ok: true, json } as Response;
  });

/** URLs (et corps) de toutes les requêtes, pour y chercher un composite. */
const requestedUrls = () =>
  vi
    .mocked(global.fetch)
    .mock.calls.map(([url]) => (typeof url === 'string' ? url : (url as URL).toString()));

const requestBodies = () =>
  vi.mocked(global.fetch).mock.calls.map(([, init]) => String(init?.body ?? ''));

/** Sources envoyées par un POST d'import, décodées depuis le corps.
 *
 *  On décode au lieu de chercher une sous-chaîne : la version précédente
 *  cherchait `"sourceId":"2"`, le nom que le service émettait le jour où ce
 *  test a été écrit. `f3be1cac` a ensuite corrigé un vrai bug — la route
 *  rendait 400 — en passant le corps à `source_id`, le champ que la vue lit ;
 *  l'assertion, elle, est restée sur l'ancien nom et ne pouvait plus être
 *  vraie. Elle n'affirmait donc plus rien sur la source, seulement sur une
 *  orthographe disparue. Lire le champ que le backend lit vraiment fait
 *  échouer ce test si la source est fausse, et non si elle est renommée. */
const importedSourceIds = () =>
  requestBodies()
    .map((b) => {
      try {
        return (JSON.parse(b) as { source_id?: string }).source_id;
      } catch {
        return undefined;
      }
    })
    .filter((s): s is string => typeof s === 'string');

const renderExplorer = () =>
  render(
    <QueryClientProvider client={queryClient}>
      <MemoryRouter>
        <TachideskExplorerPage />
      </MemoryRouter>
    </QueryClientProvider>,
  );

/** Amène l'utilisateur jusqu'à la fiche de l'œuvre trouvée dans la section
 *  « AnimeSama » (source '2'), le sélecteur restant sur '1'. */
const openTheWorkFromTheOtherSection = async () => {
  const user = userEvent.setup();
  renderExplorer();

  await waitFor(() => expect(screen.getByLabelText(/Source Suwayomi/i)).toHaveValue('1'));
  await user.type(screen.getByPlaceholderText(/rechercher un manga/i), 'naruto');
  await user.click(screen.getByRole('checkbox', { name: /toutes les sources/i }));
  await user.click(screen.getByRole('button', { name: /scanner/i }));

  await user.click(await screen.findByRole('button', { name: /naruto/i }));
  return user;
};

describe('TachideskExplorerPage — identité de la source en multi-source', () => {
  beforeEach(() => {
    queryClient.clear();
    vi.restoreAllMocks();
    mockNavigate.mockClear();
    vi.stubGlobal('fetch', mockFetch());
    useAuthStore.setState({ isAuthenticated: false });
  });

  it('uses the section source, not the selector source, for the favourite key', async () => {
    await openTheWorkFromTheOtherSection();

    // `suwayomi:1:1861` enregistrerait une œuvre AnimeSama comme venant de
    // MangaDex — sans erreur visible, jusqu'à ce que la même œuvre rouverte
    // en mono-source depuis AnimeSama crée une SECONDE entrée.
    await waitFor(() =>
      expect(requestedUrls().some((u) => u.includes('suwayomi:2:1861/favorite/'))).toBe(true),
    );
    expect(requestedUrls().some((u) => u.includes('suwayomi:1:1861'))).toBe(false);
  });

  it('imports and navigates under the section source when reading a chapter', async () => {
    const user = await openTheWorkFromTheOtherSection();

    await user.click(await screen.findByRole('button', { name: /^lire$/i }));

    // L'import écrit `external_id = suwayomi:<source>:<id>` côté backend : la
    // source envoyée EST l'identité que l'œuvre gardera en bibliothèque.
    await waitFor(() => expect(importedSourceIds()).toContain('2'));
    expect(importedSourceIds()).not.toContain('1');
    await waitFor(() =>
      expect(mockNavigate).toHaveBeenCalledWith('/media/manga/suwayomi:2:1861/1/'),
    );
  });

  it('still uses the selected source in mono-source mode', async () => {
    // Le mode mono-source ne doit pas bouger d'un iota : la source de l'œuvre
    // y vaut celle du sélecteur, faute de section pour en fournir une autre.
    vi.stubGlobal(
      'fetch',
      vi.fn(async (url: RequestInfo | URL) => {
        const u = typeof url === 'string' ? url : url.toString();
        const json = async () => {
          // L'arbre de filtres est un tableau : le rendre en objet fait planter
          // `filterService` au premier rendu.
          if (u.includes('/filters/')) return [];
          if (u.includes('/sources/')) return mockSources;
          if (u.includes('/search/')) return { mangas: [{ id: '1861', title: 'Naruto' }] };
          if (u.includes('/favorite/')) return { is_favorite: false, status: null };
          return {};
        };
        return { ok: true, json } as Response;
      }),
    );
    const user = userEvent.setup();
    renderExplorer();

    await waitFor(() => expect(screen.getByLabelText(/Source Suwayomi/i)).toHaveValue('1'));
    await user.click(await screen.findByRole('button', { name: /naruto/i }));

    await waitFor(() =>
      expect(requestedUrls().some((u) => u.includes('suwayomi:1:1861/favorite/'))).toBe(true),
    );
  });
});
