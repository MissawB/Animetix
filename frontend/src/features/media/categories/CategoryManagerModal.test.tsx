import { describe, it, expect, vi, beforeEach } from 'vitest';
import { render, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import React from 'react';
import * as svc from './categoryService';
import { CategoryManagerModal } from './CategoryManagerModal';
import { categoriesKey, mangaCategoriesRootKey } from './useCategories';
import { mangaFavoritesKey } from '../../manga-reader/progress/useMangaProgress';

let client: QueryClient;

const wrap = (ui: React.ReactNode) => {
  client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(React.createElement(QueryClientProvider, { client }, ui));
};

beforeEach(() => vi.restoreAllMocks());

describe('CategoryManagerModal', () => {
  it('creates a category', async () => {
    vi.spyOn(svc, 'fetchCategories').mockResolvedValue([]);
    const create = vi.spyOn(svc, 'createCategory').mockResolvedValue({
      id: 1,
      name: 'Shonen',
      position: 0,
      manga_count: 0,
    });

    wrap(<CategoryManagerModal isOpen onClose={vi.fn()} />);

    await userEvent.type(await screen.findByLabelText(/nouvelle catégorie/i), 'Shonen');
    await userEvent.click(screen.getByRole('button', { name: /créer/i }));

    await waitFor(() => expect(create).toHaveBeenCalledWith('Shonen'));
  });

  it('surfaces the server message when the name is already taken', async () => {
    vi.spyOn(svc, 'fetchCategories').mockResolvedValue([]);
    vi.spyOn(svc, 'createCategory').mockRejectedValue(
      Object.assign(new Error('Une catégorie porte déjà ce nom.'), { status: 400 }),
    );

    wrap(<CategoryManagerModal isOpen onClose={vi.fn()} />);

    await userEvent.type(await screen.findByLabelText(/nouvelle catégorie/i), 'Shonen');
    await userEvent.click(screen.getByRole('button', { name: /créer/i }));

    expect(await screen.findByText(/porte déjà ce nom/i)).toBeInTheDocument();
  });

  it('moves a category down and sends the new order', async () => {
    vi.spyOn(svc, 'fetchCategories').mockResolvedValue([
      { id: 1, name: 'A', position: 0, manga_count: 0 },
      { id: 2, name: 'B', position: 1, manga_count: 0 },
    ]);
    const reorder = vi.spyOn(svc, 'reorderCategories').mockResolvedValue([]);

    wrap(<CategoryManagerModal isOpen onClose={vi.fn()} />);

    await userEvent.click(await screen.findByRole('button', { name: /descendre a/i }));

    await waitFor(() => expect(reorder).toHaveBeenCalledWith([2, 1]));
  });

  // Renommer ou supprimer une catégorie change ce qu'affiche la ligne
  // « Catégories » de CHAQUE fiche œuvre déjà visitée. Sans invalidation de la
  // famille `manga-categories`, ces fiches gardent l'ancien nom — ou une
  // catégorie disparue — et le cache est persisté 24 h en IndexedDB, donc
  // l'état périmé survit à la navigation comme au rechargement.
  it('invalidates the per-manga categories family, not just the global list', async () => {
    vi.spyOn(svc, 'fetchCategories').mockResolvedValue([
      { id: 1, name: 'A', position: 0, manga_count: 3 },
    ]);
    vi.spyOn(svc, 'renameCategory').mockResolvedValue({
      id: 1,
      name: 'B',
      position: 0,
      manga_count: 3,
    });

    wrap(<CategoryManagerModal isOpen onClose={vi.fn()} />);
    const invalidate = vi.spyOn(client, 'invalidateQueries');

    await userEvent.click(await screen.findByRole('button', { name: /^renommer a$/i }));
    await userEvent.click(screen.getByRole('button', { name: /confirmer le renommage/i }));

    await waitFor(() =>
      expect(invalidate).toHaveBeenCalledWith({ queryKey: mangaCategoriesRootKey }),
    );
    expect(invalidate).toHaveBeenCalledWith({ queryKey: categoriesKey });
    expect(invalidate).toHaveBeenCalledWith({ queryKey: mangaFavoritesKey });
  });

  it('asks for confirmation before deleting', async () => {
    vi.spyOn(svc, 'fetchCategories').mockResolvedValue([
      { id: 1, name: 'A', position: 0, manga_count: 3 },
    ]);
    const remove = vi.spyOn(svc, 'deleteCategory').mockResolvedValue({ success: true });

    wrap(<CategoryManagerModal isOpen onClose={vi.fn()} />);

    await userEvent.click(await screen.findByRole('button', { name: /supprimer a/i }));
    expect(remove).not.toHaveBeenCalled();

    await userEvent.click(screen.getByRole('button', { name: /confirmer/i }));
    await waitFor(() => expect(remove).toHaveBeenCalledWith(1));
  });
});
