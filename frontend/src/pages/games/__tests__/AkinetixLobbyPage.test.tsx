import '@testing-library/jest-dom';
import React from 'react';
import { render, screen, fireEvent } from '@testing-library/react';
import { describe, it, expect, vi, beforeEach } from 'vitest';
import { MemoryRouter } from 'react-router-dom';
import AkinetixLobbyPage from '../AkinetixLobbyPage';

/** Le lobby : trois choix dans l'ordre, puis la partie avec ces choix. */

const mockNavigate = vi.fn();
vi.mock('react-router-dom', async () => {
  const actual = await vi.importActual<typeof import('react-router-dom')>('react-router-dom');
  return { ...actual, useNavigate: () => mockNavigate };
});

const renderLobby = () =>
  render(
    <MemoryRouter>
      <AkinetixLobbyPage />
    </MemoryRouter>,
  );

describe('AkinetixLobbyPage', () => {
  beforeEach(() => vi.clearAllMocks());

  it('lance la partie classique avec l’univers et la difficulté choisis, et le dit en mots', () => {
    renderLobby();
    fireEvent.click(screen.getByRole('button', { name: 'Manga' }));
    fireEvent.click(screen.getByRole('button', { name: /Difficile/ }));
    expect(screen.getByText(/L’IA devine, manga, difficile\./)).toBeInTheDocument();
    fireEvent.click(screen.getByRole('button', { name: 'Lancer la partie' }));
    expect(mockNavigate).toHaveBeenCalledWith('/akinetix/play/', {
      state: { mediaType: 'Manga', difficulty: 'Hard' },
    });
  });

  it('les deux autres modes mènent au génie et au plateau', () => {
    renderLobby();
    fireEvent.click(screen.getByRole('button', { name: /Vous interrogez le génie/ }));
    fireEvent.click(screen.getByRole('button', { name: 'Lancer la partie' }));
    expect(mockNavigate).toHaveBeenLastCalledWith('/animinator/', expect.anything());
    fireEvent.click(screen.getByRole('button', { name: /Qui est-ce/ }));
    fireEvent.click(screen.getByRole('button', { name: 'Lancer la partie' }));
    expect(mockNavigate).toHaveBeenLastCalledWith('/quiz-who/', expect.anything());
  });

  it('la séquence est numérotée et sans kit de cartes', () => {
    renderLobby();
    const headings = screen.getAllByRole('heading', { level: 2 }).map((h) => h.textContent);
    expect(headings).toEqual(['1Le mode', '2L’univers', '3La difficulté']);
    expect(document.body.textContent).not.toMatch(/magie|Classique|Plateau à éliminer/);
  });
});
