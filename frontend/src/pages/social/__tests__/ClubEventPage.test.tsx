import React from 'react';
import '@testing-library/jest-dom';
import { render, screen, fireEvent, waitFor } from '@testing-library/react';
import { MemoryRouter, Route, Routes } from 'react-router-dom';
import { describe, it, expect, vi, beforeEach } from 'vitest';
import ClubEventPage from '../ClubEventPage';
import { socialService } from '../../../features/social/services/socialService';

vi.mock('../../../features/social/services/socialService', () => ({
  socialService: {
    getClubEventDetails: vi.fn(),
    getClubDetails: vi.fn(),
    toggleEventParticipation: vi.fn(),
    triggerClubEvent: vi.fn(),
  },
}));

const renderPage = () =>
  render(
    <MemoryRouter initialEntries={['/clubs/3/events/7']}>
      <Routes>
        <Route path="/clubs/:id/events/:eventId" element={<ClubEventPage />} />
      </Routes>
    </MemoryRouter>,
  );

const withRole = (my_role: string | null, inPast = false) => {
  vi.mocked(socialService.getClubEventDetails).mockResolvedValue({
    id: 7,
    title: 'Quiz du vendredi',
    description: 'd',
    event_date: new Date(Date.now() + (inPast ? -1 : 1) * 3_600_000).toISOString(),
    participants_count: 2,
    is_participant: false,
  } as never);
  vi.mocked(socialService.getClubDetails).mockResolvedValue({
    id: 3,
    name: 'Otaku Lounge',
    my_role,
  } as never);
};

describe('ClubEventPage — lancement par un officier', () => {
  beforeEach(() => vi.clearAllMocks());

  it('offers the start button to an officer and announces the event', async () => {
    withRole('Officer');
    vi.mocked(socialService.triggerClubEvent).mockResolvedValue({
      status: 'event triggered',
      event_id: 7,
    });
    renderPage();
    fireEvent.click(await screen.findByRole('button', { name: "Lancer l'événement" }));
    await waitFor(() => expect(socialService.triggerClubEvent).toHaveBeenCalledWith(3, 7));
  });

  it('keeps the button once the start time has passed', async () => {
    withRole('Officer', true);
    renderPage();
    expect(await screen.findByRole('button', { name: "Lancer l'événement" })).toBeInTheDocument();
  });

  it('hides it from a plain member', async () => {
    withRole('Member');
    renderPage();
    await screen.findByText('Otaku Lounge', { exact: false });
    expect(screen.queryByRole('button', { name: "Lancer l'événement" })).toBeNull();
  });
});
