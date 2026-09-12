import React from 'react';
import { render, screen, fireEvent, waitFor } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { vi, describe, it, expect, beforeEach } from 'vitest';
import NotificationsPage from '../NotificationsPage';
import { apiClient } from '../../../utils/apiClient';
import type { Notification } from '../../../types';

vi.mock('../../../utils/apiClient', () => ({ apiClient: vi.fn() }));

const hoursAgo = (h: number) => new Date(Date.now() - h * 3600 * 1000).toISOString();
const daysAgo = (d: number) => new Date(Date.now() - d * 24 * 3600 * 1000).toISOString();

const notif = (over: Partial<Notification>): Notification => ({
  id: Math.floor(Math.random() * 1e6),
  title: 'Titre',
  message: 'Message',
  notification_type: 'info',
  link: null,
  is_read: false,
  created_at: hoursAgo(1),
  ...over,
});

const renderPage = () => {
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(
    <QueryClientProvider client={qc}>
      <MemoryRouter>
        <NotificationsPage />
      </MemoryRouter>
    </QueryClientProvider>,
  );
};

describe('NotificationsPage', () => {
  beforeEach(() => {
    vi.mocked(apiClient).mockReset();
  });

  it('groups entries by day: today, yesterday, then the date', async () => {
    vi.mocked(apiClient).mockResolvedValue([
      notif({ title: 'Premier Sang', created_at: hoursAgo(2) }),
      notif({ title: 'Défi reçu', created_at: daysAgo(1) }),
      notif({ title: 'Ancienne', created_at: daysAgo(12) }),
    ]);

    renderPage();

    expect(await screen.findByText('Premier Sang')).toBeInTheDocument();
    const headings = screen.getAllByRole('heading', { level: 2 }).map((h) => h.textContent);
    expect(headings[0]).toMatch(/Aujourd/);
    expect(headings[1]).toMatch(/Hier/);
    expect(headings).toHaveLength(3);
  });

  it('makes an entry that carries a link navigable', async () => {
    vi.mocked(apiClient).mockResolvedValue([
      notif({ title: 'Défi reçu', link: '/games/hub/' }),
      notif({ title: 'Sans lien' }),
    ]);

    renderPage();

    expect(await screen.findByRole('link', { name: /Défi reçu/ })).toHaveAttribute(
      'href',
      '/games/hub/',
    );
    expect(screen.queryByRole('link', { name: /Sans lien/ })).toBeNull();
  });

  it('marks the kind of each entry with its glyph, read from notification_type', async () => {
    // La page lisait `n.type` : le champ API est `notification_type`, toutes
    // les entrees tombaient sur l'icone par defaut.
    vi.mocked(apiClient).mockResolvedValue([
      notif({ title: 'Succès', notification_type: 'achievement' }),
      notif({ title: 'Duel', notification_type: 'duel' }),
    ]);

    renderPage();

    await screen.findByText('Succès');
    expect(screen.getByText('功')).toBeInTheDocument();
    expect(screen.getByText('闘')).toBeInTheDocument();
  });

  it('offers to mark all as read only while something is unread, and posts it', async () => {
    vi.mocked(apiClient).mockImplementation(async (_url: string, opts?: { method?: string }) =>
      opts?.method === 'POST'
        ? { status: 'success' }
        : [notif({ title: 'Non lue', is_read: false }), notif({ title: 'Lue', is_read: true })],
    );

    renderPage();

    await screen.findByText('Non lue');
    expect(screen.getByText(/1 non lue/)).toBeInTheDocument();
    fireEvent.click(screen.getByRole('button', { name: /Tout marquer comme lu/ }));
    await waitFor(() => {
      expect(apiClient).toHaveBeenCalledWith('/api/v1/social/notifications/', {
        method: 'POST',
      });
    });
  });

  it('hides the mark-all button when everything is read', async () => {
    vi.mocked(apiClient).mockResolvedValue([notif({ title: 'Lue', is_read: true })]);

    renderPage();

    await screen.findByText('Lue');
    expect(screen.queryByRole('button', { name: /Tout marquer comme lu/ })).toBeNull();
  });

  it('turns emptiness into direction', async () => {
    vi.mocked(apiClient).mockResolvedValue([]);

    renderPage();

    expect(await screen.findByText(/Rien de nouveau/)).toBeInTheDocument();
  });
});
