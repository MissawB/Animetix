import React from 'react';
import { render, screen, fireEvent, waitFor } from '@testing-library/react';
import { MemoryRouter, Route, Routes, useLocation } from 'react-router-dom';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { vi, describe, it, expect, beforeEach } from 'vitest';
import ProfilePage from '../ProfilePage';
import { useAuthStore } from '../../../store/authStore';
import { useProfile } from '../../../features/social/hooks/useProfile';
import { socialService } from '../../../features/social/services/socialService';

vi.mock('../../../store/authStore');
vi.mock('../../../features/social/hooks/useProfile');
vi.mock('../../../features/social/services/socialService', () => ({
  socialService: {
    getTrackerConnections: vi.fn(),
    linkTracker: vi.fn(),
    unlinkTracker: vi.fn(),
    updateAccountSettings: vi.fn(),
    getGameplayHistory: vi.fn(),
  },
}));

const LocationProbe = () => <div data-testid="location">{useLocation().pathname}</div>;

const mockProfileData = {
  id: 'USER-1',
  username: 'KiritoMaster',
  rank: 'Épiste Noir',
  ranked_points: 1240,
  level: 42,
  level_title: 'Maître Otaku',
  level_xp_progress: 20,
  xp: 15400,
  total_wins: 128,
  total_games: 201,
  current_streak: 5,
  max_streak: 17,
  achievements_count: 8,
  collection_count: 24,
  unlocked_badges: ['Sponsor Or'],
  recent_achievements: [
    {
      name: 'Premier Sang',
      description: 'Gagner votre premier duel.',
    },
  ],
  top_fusions: [
    {
      title_a: 'SAO',
      title_b: 'Solo Leveling',
      image_url: 'https://example.com/fusion.jpg',
    },
  ],
};

const renderPage = (username = 'KiritoMaster') => {
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(
    <QueryClientProvider client={qc}>
      <MemoryRouter initialEntries={[`/profile/${username}`]}>
        <Routes>
          <Route path="/profile/:username" element={<ProfilePage />} />
        </Routes>
        <LocationProbe />
      </MemoryRouter>
    </QueryClientProvider>,
  );
};

describe('ProfilePage', () => {
  beforeEach(() => {
    vi.clearAllMocks();

    vi.mocked(useProfile).mockReturnValue({
      data: mockProfileData,
      isLoading: false,
      isError: false,
    } as unknown as ReturnType<typeof useProfile>);

    vi.mocked(socialService.getTrackerConnections).mockResolvedValue([
      { id: 1, tracker: 'myanimelist', username: 'KiritoMAL', created_at: '2026-01-01T00:00:00Z' },
    ]);
  });

  it('renders user profile header, rank, level, and stats', () => {
    vi.mocked(useAuthStore).mockReturnValue({
      user: null,
    } as unknown as ReturnType<typeof useAuthStore>);

    renderPage('KiritoMaster');

    expect(screen.getByText('KiritoMaster')).toBeInTheDocument();
    expect(screen.getByText(/15.400 XP/)).toBeInTheDocument();
    expect(screen.getByText('Premier Sang')).toBeInTheDocument();
    expect(screen.getByText(/SAO x Solo Leveling/i)).toBeInTheDocument();
    expect(screen.getByText(/sponsor or/i)).toBeInTheDocument();
  });

  it('renders tracker synchronization panel for own profile', async () => {
    vi.mocked(useAuthStore).mockReturnValue({
      user: { username: 'KiritoMaster' },
    } as unknown as ReturnType<typeof useAuthStore>);

    renderPage('KiritoMaster');

    await waitFor(() => {
      expect(screen.getByText(/Synchronisation des Trackers/i)).toBeInTheDocument();
      expect(screen.getByText('KiritoMAL')).toBeInTheDocument();
      expect(screen.getByText('Associer AniList')).toBeInTheDocument();
    });
  });

  it('opens tracker linking modal and submits connection form', async () => {
    vi.mocked(useAuthStore).mockReturnValue({
      user: { username: 'KiritoMaster' },
    } as unknown as ReturnType<typeof useAuthStore>);

    renderPage('KiritoMaster');

    await waitFor(() => {
      expect(screen.getByText('Associer AniList')).toBeInTheDocument();
    });

    fireEvent.click(screen.getByText('Associer AniList'));

    expect(screen.getByRole('heading', { name: /Associer AniList/i })).toBeInTheDocument();

    const usernameInput = screen.getByLabelText(/Nom d'utilisateur/i);
    const tokenInput = screen.getByLabelText(/Jeton d'accès/i);

    fireEvent.change(usernameInput, { target: { value: 'AniKirito' } });
    fireEvent.change(tokenInput, { target: { value: 'token12345' } });

    vi.mocked(socialService.linkTracker).mockResolvedValue({ success: true });

    const submitBtn = screen.getByRole('button', { name: /Enregistrer la connexion/i });
    fireEvent.click(submitBtn);

    await waitFor(() => {
      expect(socialService.linkTracker).toHaveBeenCalledWith('anilist', 'AniKirito', 'token12345');
    });
  });

  it('does not offer to edit the username on someone else profile', () => {
    vi.mocked(useAuthStore).mockReturnValue({
      user: { username: 'Visitor' },
    } as unknown as ReturnType<typeof useAuthStore>);

    renderPage('KiritoMaster');

    expect(screen.queryByRole('button', { name: /Modifier le pseudo/i })).not.toBeInTheDocument();
  });

  it('renames the username and navigates to the new profile URL', async () => {
    const refetchUser = vi.fn().mockResolvedValue(undefined);
    vi.mocked(useAuthStore).mockReturnValue({
      user: { username: 'KiritoMaster' },
      refetchUser,
    } as unknown as ReturnType<typeof useAuthStore>);
    vi.mocked(socialService.updateAccountSettings).mockResolvedValue({
      status: 'updated',
      username: 'Asuna',
      tier: 'free',
    });

    renderPage('KiritoMaster');

    fireEvent.click(screen.getByRole('button', { name: /Modifier le pseudo/i }));
    const input = screen.getByRole('textbox', { name: /Nouveau pseudo/i });
    fireEvent.change(input, { target: { value: 'Asuna' } });
    fireEvent.keyDown(input, { key: 'Enter' });

    await waitFor(() => {
      expect(screen.getByTestId('location')).toHaveTextContent('/profile/Asuna/');
    });
    expect(socialService.updateAccountSettings).toHaveBeenCalledWith({ username: 'Asuna' });
    expect(refetchUser).toHaveBeenCalled();
  });

  it('keeps the editor open with the typed value when the server refuses', async () => {
    vi.mocked(useAuthStore).mockReturnValue({
      user: { username: 'KiritoMaster' },
      refetchUser: vi.fn(),
    } as unknown as ReturnType<typeof useAuthStore>);
    vi.mocked(socialService.updateAccountSettings).mockRejectedValue(
      Object.assign(new Error('Ce pseudo est deja pris.'), { status: 409 }),
    );

    renderPage('KiritoMaster');

    fireEvent.click(screen.getByRole('button', { name: /Modifier le pseudo/i }));
    const input = screen.getByRole('textbox', { name: /Nouveau pseudo/i });
    fireEvent.change(input, { target: { value: 'Asuna' } });
    fireEvent.keyDown(input, { key: 'Enter' });

    await waitFor(() => {
      expect(socialService.updateAccountSettings).toHaveBeenCalledWith({ username: 'Asuna' });
    });
    expect(screen.getByRole('textbox', { name: /Nouveau pseudo/i })).toHaveValue('Asuna');
    expect(screen.getByTestId('location')).toHaveTextContent('/profile/KiritoMaster');
  });

  it('shows the level title and the progress towards the next level', () => {
    vi.mocked(useAuthStore).mockReturnValue({
      user: null,
    } as unknown as ReturnType<typeof useAuthStore>);

    renderPage('KiritoMaster');

    expect(screen.getByText(/Maître Otaku/)).toBeInTheDocument();
    const bar = screen.getByRole('progressbar');
    expect(bar).toHaveAttribute('aria-valuenow', '20');
    // 15400 XP = 30 x 500 + 400 : il reste 100 XP avant le niveau 43.
    expect(screen.getByText(/100 XP/)).toBeInTheDocument();
  });

  it('shows the game record: wins, games and streaks', () => {
    vi.mocked(useAuthStore).mockReturnValue({
      user: null,
    } as unknown as ReturnType<typeof useAuthStore>);

    renderPage('KiritoMaster');

    expect(screen.getByText('128')).toBeInTheDocument();
    expect(screen.getByText('201')).toBeInTheDocument();
    expect(screen.getByText('17')).toBeInTheDocument();
  });

  it('hides the game history on someone else profile: the API only knows the viewer', () => {
    vi.mocked(useAuthStore).mockReturnValue({
      user: { username: 'Visitor' },
    } as unknown as ReturnType<typeof useAuthStore>);

    renderPage('KiritoMaster');

    expect(screen.queryByText(/Historique de jeu/i)).not.toBeInTheDocument();
    expect(socialService.getGameplayHistory).not.toHaveBeenCalled();
  });

  it('shows the game history on own profile', async () => {
    vi.mocked(useAuthStore).mockReturnValue({
      user: { username: 'KiritoMaster' },
    } as unknown as ReturnType<typeof useAuthStore>);
    vi.mocked(socialService.getGameplayHistory).mockResolvedValue([
      {
        id: 1,
        game_mode: 'akinetix',
        media_type: 'anime',
        target_item: 'Naruto',
        was_won: true,
        history: [{}, {}, {}],
        created_at: '2026-09-11T10:00:00Z',
      },
    ]);

    renderPage('KiritoMaster');

    expect(await screen.findByText('Naruto')).toBeInTheDocument();
    expect(screen.getByText(/Historique de jeu/i)).toBeInTheDocument();
  });
});
