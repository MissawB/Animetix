import { describe, it, expect, vi, beforeEach } from 'vitest';
import { render, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import React from 'react';
import * as svc from './categoryService';
import { CategoryPicker } from './CategoryPicker';
import { categoriesKey, mangaCategoriesKey } from './useCategories';
import { mangaFavoritesKey } from '../../manga-reader/progress/useMangaProgress';

let client: QueryClient;

const wrap = (ui: React.ReactNode) => {
  client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(React.createElement(QueryClientProvider, { client }, ui));
};

beforeEach(() => {
  vi.restoreAllMocks();
  vi.spyOn(svc, 'fetchCategories').mockResolvedValue([
    { id: 1, name: 'Shonen', position: 0, manga_count: 2 },
    { id: 2, name: 'À relire', position: 1, manga_count: 0 },
  ]);
});

describe('CategoryPicker', () => {
  it('sends the whole selected set, not a delta', async () => {
    const set = vi
      .spyOn(svc, 'setMangaCategories')
      .mockResolvedValue({ categories: [], added_to_library: false });

    wrap(<CategoryPicker mediaId="m1" isOpen onClose={vi.fn()} selected={[1]} isInLibrary />);

    await userEvent.click(await screen.findByRole('checkbox', { name: /à relire/i }));
    await userEvent.click(screen.getByRole('button', { name: /valider/i }));

    await waitFor(() => expect(set).toHaveBeenCalledWith('m1', [1, 2]));
  });

  it('warns that validating will add the work to the library', async () => {
    wrap(
      <CategoryPicker mediaId="m1" isOpen onClose={vi.fn()} selected={[]} isInLibrary={false} />,
    );

    expect(await screen.findByText(/ajoutera .* biblioth/i)).toBeInTheDocument();
  });

  it('does not warn when the work is already in the library', async () => {
    wrap(<CategoryPicker mediaId="m1" isOpen onClose={vi.fn()} selected={[]} isInLibrary />);

    await screen.findByRole('checkbox', { name: /shonen/i });
    expect(screen.queryByText(/ajoutera .* biblioth/i)).not.toBeInTheDocument();
  });

  // Une affectation touche quatre caches. `manga-favorite` est celui qu'on
  // oubliait : sans lui, le signet de la fiche œuvre reste « absente » alors
  // que le backend vient de créer le favori, et le clic suivant le supprime
  // (toggle), emportant l'affectation. Ce test verrouille les QUATRE.
  it('invalidates the four caches an assignment can change, the detail bookmark included', async () => {
    vi.spyOn(svc, 'setMangaCategories').mockResolvedValue({
      categories: [],
      added_to_library: true,
    });

    wrap(
      <CategoryPicker mediaId="m1" isOpen onClose={vi.fn()} selected={[]} isInLibrary={false} />,
    );
    const invalidate = vi.spyOn(client, 'invalidateQueries');

    await userEvent.click(await screen.findByRole('checkbox', { name: /shonen/i }));
    await userEvent.click(screen.getByRole('button', { name: /valider/i }));

    await waitFor(() =>
      expect(invalidate).toHaveBeenCalledWith({ queryKey: ['manga-favorite', 'm1'] }),
    );
    expect(invalidate).toHaveBeenCalledWith({ queryKey: categoriesKey });
    expect(invalidate).toHaveBeenCalledWith({ queryKey: mangaFavoritesKey });
    expect(invalidate).toHaveBeenCalledWith({ queryKey: mangaCategoriesKey('m1') });
  });

  it('creates a category on the fly and selects it', async () => {
    const create = vi
      .spyOn(svc, 'createCategory')
      .mockResolvedValue({ id: 3, name: 'Seinen', position: 2, manga_count: 0 });

    wrap(<CategoryPicker mediaId="m1" isOpen onClose={vi.fn()} selected={[]} isInLibrary />);

    await userEvent.type(await screen.findByLabelText(/nouvelle catégorie/i), 'Seinen');
    await userEvent.click(screen.getByRole('button', { name: /créer/i }));

    await waitFor(() => expect(create).toHaveBeenCalledWith('Seinen'));
    await waitFor(() => expect(screen.getByRole('checkbox', { name: /seinen/i })).toBeChecked());
  });

  // `createCategory` passe `skipToast: true` : sans try/catch, un nom déjà pris
  // ne produit qu'une rejection non gérée et aucun retour visuel. La modale de
  // gestion traite ce cas et le teste ; ce sélecteur, conçu pour être partagé,
  // liste les mêmes noms et doit donc le traiter aussi.
  it('surfaces the server message when the name is already taken', async () => {
    vi.spyOn(svc, 'createCategory').mockRejectedValue(
      Object.assign(new Error('Une catégorie porte déjà ce nom.'), { status: 400 }),
    );

    wrap(<CategoryPicker mediaId="m1" isOpen onClose={vi.fn()} selected={[]} isInLibrary />);

    await userEvent.type(await screen.findByLabelText(/nouvelle catégorie/i), 'Shonen');
    await userEvent.click(screen.getByRole('button', { name: /créer/i }));

    expect(await screen.findByText(/porte déjà ce nom/i)).toBeInTheDocument();
  });
});
