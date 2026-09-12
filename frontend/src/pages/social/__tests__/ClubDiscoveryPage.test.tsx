import '@testing-library/jest-dom';
import React from 'react';
import { describe, it, expect, vi, beforeEach } from 'vitest';
import { render, screen, fireEvent, waitFor } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import { QueryClientProvider, QueryClient } from '@tanstack/react-query';
import fs from 'node:fs';
import path from 'node:path';
import ClubDiscoveryPage from '../ClubDiscoveryPage';

/**
 * Le registre des clubs : ceux qui existent (compte de membres tel que l'API
 * le sert), la recherche, les thèmes réels, et le formulaire pour en fonder.
 */

const mockApi = vi.fn();
vi.mock('../../../utils/apiClient', () => ({
  apiClient: (...args: unknown[]) => mockApi(...args),
}));
const mockCreateClub = vi.fn();
vi.mock('../../../features/social/services/socialService', () => ({
  socialService: { createClub: (...args: unknown[]) => mockCreateClub(...args) },
}));
let mockUser: Record<string, unknown> | null = { username: 'Tester' };
vi.mock('../../../store/authStore', () => ({
  useAuthStore: (selector: (s: { user: Record<string, unknown> | null }) => unknown) =>
    selector({ user: mockUser }),
}));

const CLUBS = {
  count: 2,
  results: [
    {
      id: 1,
      name: 'Les Héritiers du Lore',
      description: 'Berserk, page à page.',
      theme: 'Seinen',
      members_count: 12,
      is_private: false,
    },
    {
      id: 2,
      name: 'Salon Shojo',
      description: 'Romances et dessins.',
      theme: 'Shojo',
      members_count: 3,
      is_private: true,
    },
  ],
};

const renderPage = () => {
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(
    <QueryClientProvider client={qc}>
      <MemoryRouter>
        <ClubDiscoveryPage />
      </MemoryRouter>
    </QueryClientProvider>,
  );
};

describe('ClubDiscoveryPage', () => {
  beforeEach(() => {
    vi.clearAllMocks();
    mockUser = { username: 'Tester' };
    mockApi.mockResolvedValue(CLUBS);
  });

  it('liste les clubs avec le compte de membres servi par l’API (members_count), thème et visibilité', async () => {
    renderPage();
    expect(await screen.findByRole('link', { name: 'Les Héritiers du Lore' })).toHaveAttribute(
      'href',
      '/clubs/1/',
    );
    expect(screen.getByText('Seinen, 12 membres')).toBeInTheDocument();
    expect(screen.getByText('Shojo, 3 membres, privé')).toBeInTheDocument();
    expect(document.body.textContent).not.toMatch(/Nexus|Secteur|undefined/);
  });

  it('filtre par mot et par thème réel', async () => {
    renderPage();
    await screen.findByRole('link', { name: 'Salon Shojo' });
    fireEvent.click(screen.getByRole('button', { name: 'Seinen' }));
    expect(screen.queryByRole('link', { name: 'Salon Shojo' })).toBeNull();
    fireEvent.click(screen.getByRole('button', { name: 'Tous' }));
    fireEvent.change(screen.getByLabelText('Chercher un club'), { target: { value: 'romances' } });
    expect(screen.getByRole('link', { name: 'Salon Shojo' })).toBeInTheDocument();
    expect(screen.queryByRole('link', { name: 'Les Héritiers du Lore' })).toBeNull();
  });

  it('sans club, le dit et renvoie au formulaire', async () => {
    mockApi.mockResolvedValue({ count: 0, results: [] });
    renderPage();
    expect(await screen.findByText(/Aucun club pour l’instant/)).toBeInTheDocument();
    expect(screen.queryByLabelText('Chercher un club')).toBeNull();
  });

  it('fonde un club et ouvre sa page', async () => {
    mockCreateClub.mockResolvedValue({ id: 9, name: 'Cercle Mecha' });
    renderPage();
    await screen.findByRole('link', { name: 'Salon Shojo' });
    fireEvent.change(screen.getByLabelText('Le nom'), { target: { value: 'Cercle Mecha' } });
    fireEvent.change(screen.getByLabelText('Le thème'), { target: { value: 'Mecha' } });
    fireEvent.change(screen.getByLabelText('De quoi il s’agit'), {
      target: { value: 'Des robots.' },
    });
    fireEvent.click(screen.getByLabelText('Ses membres seulement'));
    fireEvent.click(screen.getByRole('button', { name: 'Fonder le club' }));
    await waitFor(() =>
      expect(mockCreateClub).toHaveBeenCalledWith({
        name: 'Cercle Mecha',
        description: 'Des robots.',
        theme: 'Mecha',
        is_private: true,
      }),
    );
    expect(await screen.findByText(/Cercle Mecha est fondé/)).toBeInTheDocument();
    expect(screen.getByRole('link', { name: 'Ouvrir sa page' })).toHaveAttribute(
      'href',
      '/clubs/9/',
    );
  });

  it('sans compte, le formulaire demande de se connecter', async () => {
    mockUser = null;
    renderPage();
    await screen.findByRole('link', { name: 'Salon Shojo' });
    expect(screen.getByRole('link', { name: 'Connectez-vous' })).toHaveAttribute(
      'href',
      '/auth/login/',
    );
    expect(screen.queryByLabelText('Le nom')).toBeNull();
  });
});

describe('ClubDiscoveryPage translations', () => {
  const source = fs.readFileSync(path.resolve(__dirname, '../ClubDiscoveryPage.tsx'), 'utf-8');
  const used = [...source.matchAll(/'social\.discovery\.([a-zA-Z_0-9]+)'/g)].map((m) => m[1]);
  const locales = path.resolve(__dirname, '../../../../public/locales');

  it('appelle au moins une clé (sinon le test ne mesure rien)', () => {
    expect(used.length).toBeGreaterThan(20);
  });

  it.each(['fr', 'en'])('%s : toutes les clés appelées sont traduites', (lang) => {
    const block = JSON.parse(fs.readFileSync(path.join(locales, lang, 'translation.json'), 'utf-8'))
      .social.discovery;
    const missing = used.filter((key) => typeof block[key] !== 'string');
    expect(missing).toEqual([]);
  });
});
