import React from 'react';
import { render, screen, fireEvent, waitFor } from '@testing-library/react';
import { describe, it, expect, vi } from 'vitest';
import { MemoryRouter, Route, Routes } from 'react-router-dom';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import ClubDashboard from '../ClubDashboard';

const role = vi.hoisted(() => ({ current: null as string | null }));

vi.mock('../../../features/social/hooks/useClub', () => ({
  useClub: (id: number) => ({
    club:
      id === 1
        ? { id: 1, name: 'Otaku Club', description: 'Best club', my_role: role.current }
        : null,
    isLoadingClub: false,
    events: [],
  }),
}));

vi.mock('../../../features/social/services/socialService', () => ({
  socialService: { joinClub: vi.fn(), leaveClub: vi.fn(), createClubEvent: vi.fn() },
}));

import { socialService } from '../../../features/social/services/socialService';
import { useToastStore } from '../../../store/toastStore';

vi.mock('../../../features/social/components/ClubChat', () => ({
  default: () => <div>Mocked Club Chat</div>,
}));

const renderPage = (clubId = '1') => {
  const queryClient = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(
    <QueryClientProvider client={queryClient}>
      <MemoryRouter initialEntries={[`/clubs/${clubId}`]}>
        <Routes>
          <Route path="/clubs/:id" element={<ClubDashboard />} />
        </Routes>
      </MemoryRouter>
    </QueryClientProvider>,
  );
};

describe('ClubDashboard', () => {
  it('renders club title and chat tab when club exists', () => {
    renderPage('1');
    expect(screen.getByText('Otaku Club')).toBeInTheDocument();
    expect(screen.getByText('Mocked Club Chat')).toBeInTheDocument();
  });

  it('renders placeholder header when club data is missing', () => {
    renderPage('999');
    expect(screen.getByText(/Chargement.../i)).toBeInTheDocument();
  });

  it('lets a visitor join, and shows the weekly limit from the server', async () => {
    role.current = null;
    vi.mocked(socialService.joinClub).mockRejectedValueOnce({
      error: 'Vous avez déjà rejoint 3 clubs cette semaine. Réessayez dans quelques jours.',
    });
    renderPage('1');
    fireEvent.click(screen.getByRole('button', { name: 'Rejoindre le club' }));
    await waitFor(() => expect(socialService.joinClub).toHaveBeenCalledWith(1));
    await waitFor(() =>
      expect(
        useToastStore.getState().toasts.some((x) => x.message.includes('3 clubs cette semaine')),
      ).toBe(true),
    );
  });

  it('lets a member leave', async () => {
    role.current = 'Member';
    vi.mocked(socialService.leaveClub).mockResolvedValueOnce({ status: 'left' });
    renderPage('1');
    fireEvent.click(screen.getByRole('button', { name: 'Quitter le club' }));
    await waitFor(() => expect(socialService.leaveClub).toHaveBeenCalledWith(1));
  });

  it('offers neither to the founder', () => {
    role.current = 'Officer';
    renderPage('1');
    expect(screen.queryByRole('button', { name: 'Rejoindre le club' })).toBeNull();
    expect(screen.queryByRole('button', { name: 'Quitter le club' })).toBeNull();
  });
});
