import React from 'react';
import { render, screen, fireEvent, waitFor } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { vi, describe, it, expect, beforeEach } from 'vitest';
import fs from 'node:fs';
import path from 'node:path';
import SocialDashboard from '../SocialDashboard';

/**
 * Ensemble : une seule page pour les gens (recherche d'un pseudo, liens) et
 * les endroits du groupe. Elle a remplacé /social/hub/ et /social/friends/,
 * qui affichaient les mêmes listes.
 */

const mockGetDashboard = vi.fn();
const mockToggleFollow = vi.fn();
const mockSearchUsers = vi.fn();
vi.mock('../../../features/social/services/socialService', () => ({
  socialService: {
    getDashboard: () => mockGetDashboard(),
    toggleFollow: (...args: unknown[]) => mockToggleFollow(...args),
    searchUsers: (...args: unknown[]) => mockSearchUsers(...args),
  },
}));

let mockUser: Record<string, unknown> | null = { username: 'Tester' };
vi.mock('../../../store/authStore', () => ({
  useAuthStore: (selector: (s: { user: Record<string, unknown> | null }) => unknown) =>
    selector({ user: mockUser }),
}));

const DASHBOARD = {
  following: [{ id: 1, to_user: 10, username: 'Guts', level: 12, created_at: '2026-09-01' }],
  followers: [
    { id: 2, to_user: 10, username: 'Guts', level: 12, created_at: '2026-09-01' },
    { id: 3, to_user: 11, username: 'Casca', level: 4, created_at: '2026-09-02' },
  ],
};

const renderPage = () => {
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(
    <QueryClientProvider client={qc}>
      <MemoryRouter>
        <SocialDashboard />
      </MemoryRouter>
    </QueryClientProvider>,
  );
};

describe('SocialDashboard', () => {
  beforeEach(() => {
    vi.clearAllMocks();
    mockUser = { username: 'Tester' };
    mockGetDashboard.mockResolvedValue(DASHBOARD);
    mockToggleFollow.mockResolvedValue(undefined);
  });

  it('liste vos liens avec leur niveau, et ne propose « suivre en retour » qu’à ceux qu’on ne suit pas', async () => {
    renderPage();
    expect(await screen.findByText('Vous suivez (1)')).toBeInTheDocument();
    expect(screen.getByText('Vous suivent (2)')).toBeInTheDocument();
    expect(screen.getAllByRole('link', { name: 'Guts' })[0]).toHaveAttribute(
      'href',
      '/profile/Guts/',
    );
    expect(document.body.textContent).toMatch(/niveau 12/);
    // Guts est déjà suivi : un seul « Suivre en retour », pour Casca.
    expect(screen.getAllByRole('button', { name: /suivre en retour/i })).toHaveLength(1);
    fireEvent.click(screen.getByRole('button', { name: /suivre en retour/i }));
    await waitFor(() => expect(mockToggleFollow).toHaveBeenCalledWith(11, expect.anything()));
  });

  it('cherche un pseudo et permet de suivre depuis les résultats', async () => {
    mockSearchUsers.mockResolvedValue([
      { id: 20, username: 'Griffith', level: 30, is_following: false },
    ]);
    renderPage();
    await screen.findByText('Vous suivez (1)');
    fireEvent.change(screen.getByLabelText('Pseudo'), { target: { value: 'grif' } });
    fireEvent.click(screen.getByRole('button', { name: 'Chercher' }));
    await waitFor(() => expect(mockSearchUsers).toHaveBeenCalledWith('grif'));
    expect(await screen.findByRole('link', { name: 'Griffith' })).toBeInTheDocument();
    fireEvent.click(screen.getByRole('button', { name: 'Suivre' }));
    await waitFor(() => expect(mockToggleFollow).toHaveBeenCalledWith(20, expect.anything()));
    // Guts (déjà suivi) plus Griffith, à l'instant.
    await waitFor(() =>
      expect(screen.getAllByRole('button', { name: 'Ne plus suivre' })).toHaveLength(2),
    );
  });

  it('mène aux vraies destinations du groupe, sans « suite cognitive »', async () => {
    renderPage();
    await screen.findByText('Vous suivez (1)');
    const hrefs = screen.getAllByRole('link').map((a) => a.getAttribute('href'));
    expect(hrefs).toEqual(
      expect.arrayContaining([
        '/leaderboard/',
        '/clubs/',
        '/social/feed/',
        '/achievements/',
        '/social/collection/',
        '/notifications/',
      ]),
    );
    expect(hrefs).not.toContain('/social/archetype-nexus/');
    expect(hrefs).not.toContain('/social/neuro-memory/');
    expect(document.body.textContent).not.toMatch(/Nexus/);
  });

  it('sans compte : les endroits restent lisibles, les liens et la recherche demandent de se connecter, sans appeler l’API', () => {
    mockUser = null;
    renderPage();
    expect(screen.getByRole('link', { name: 'Le classement' })).toBeInTheDocument();
    expect(screen.getAllByRole('link', { name: 'Connectez-vous' })).toHaveLength(2);
    expect(mockGetDashboard).not.toHaveBeenCalled();
  });
});

describe('SocialDashboard translations', () => {
  const source = fs.readFileSync(path.resolve(__dirname, '../SocialDashboard.tsx'), 'utf-8');
  const used = [...source.matchAll(/'social\.together\.([a-zA-Z_0-9.]+)'/g)].map((m) => m[1]);
  const locales = path.resolve(__dirname, '../../../../public/locales');

  const lookup = (lang: string, key: string): unknown =>
    key
      .split('.')
      .reduce<unknown>(
        (node, part) => (node == null ? undefined : (node as Record<string, unknown>)[part]),
        JSON.parse(fs.readFileSync(path.join(locales, lang, 'translation.json'), 'utf-8')).social
          ?.together,
      );

  it('appelle au moins une clé (sinon le test ne mesure rien)', () => {
    expect(used.length).toBeGreaterThan(25);
  });

  it.each(['fr', 'en'])('%s : toutes les clés appelées sont traduites', (lang) => {
    const missing = used.filter((key) => typeof lookup(lang, key) !== 'string');
    expect(missing).toEqual([]);
  });
});
