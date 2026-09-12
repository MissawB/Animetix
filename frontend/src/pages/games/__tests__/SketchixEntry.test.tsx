import '@testing-library/jest-dom';
import React from 'react';
import { render, screen, fireEvent, waitFor } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import { describe, it, expect, vi, beforeEach } from 'vitest';

const navigate = vi.fn();
vi.mock('react-router-dom', async (importOriginal) => ({
  ...(await importOriginal<typeof import('react-router-dom')>()),
  useNavigate: () => navigate,
}));
const config = vi.fn();
vi.mock('../../../features/games/services/sketchixService', () => ({
  sketchixService: { config: () => config() },
}));

import SketchixEntry from '../SketchixEntry';

const calibrated = (ai_styles: string[]) => ({
  styles: ['character', 'manga', 'poster'],
  ai_styles,
  modes: ['ai', 'free'],
});

function show() {
  render(
    <MemoryRouter>
      <SketchixEntry />
    </MemoryRouter>,
  );
}

const ai = () => screen.getByRole('button', { name: /^IA/i });
const free = () => screen.getByRole('button', { name: /^Gratuit/i });
const poster = () => screen.getByRole('button', { name: /^Affiche/i });

describe('SketchixEntry', () => {
  beforeEach(() => {
    navigate.mockReset();
    config.mockReset();
    config.mockResolvedValue(calibrated(['character']));
  });

  it('rend les trois groupes de choix, la note Bêta et le mode IA par défaut', async () => {
    show();
    expect(screen.getByRole('group', { name: 'Mode' })).toBeInTheDocument();
    expect(screen.getByRole('group', { name: 'Style' })).toBeInTheDocument();
    expect(screen.getByRole('group', { name: 'Hardcore' })).toBeInTheDocument();
    expect(screen.getByText(/bêta/i)).toBeInTheDocument();
    expect(ai()).toHaveAttribute('aria-pressed', 'true');
    expect(screen.getByRole('button', { name: /^Personnage/i })).toHaveAttribute(
      'aria-pressed',
      'true',
    );
    expect(screen.getByRole('button', { name: /^Désactivé/i })).toHaveAttribute(
      'aria-pressed',
      'true',
    );
    await waitFor(() => expect(config).toHaveBeenCalledTimes(1));
    expect(screen.queryByText(/pas encore calibrée/i)).toBeNull();
  });

  it('un style non calibré bascule sur Gratuit et grise IA', async () => {
    show();
    await waitFor(() => expect(config).toHaveBeenCalledTimes(1));
    fireEvent.click(poster());
    expect(poster()).toHaveAttribute('aria-pressed', 'true');
    expect(free()).toHaveAttribute('aria-pressed', 'true');
    expect(ai()).toBeDisabled();
    expect(ai()).toHaveAttribute('aria-pressed', 'false');
    expect(screen.getByText(/pas encore calibrée pour ce style/i)).toBeInTheDocument();
  });

  it('la config serveur fait foi : un style calibré garde IA disponible', async () => {
    config.mockResolvedValue(calibrated(['character', 'poster']));
    show();
    await waitFor(() => expect(config).toHaveBeenCalledTimes(1));
    fireEvent.click(poster());
    await waitFor(() => expect(ai()).toBeEnabled());
    expect(ai()).toHaveAttribute('aria-pressed', 'true');
    expect(screen.queryByText(/pas encore calibrée/i)).toBeNull();
  });

  it('« Créer le salon » navigue avec les réglages choisis', async () => {
    show();
    await waitFor(() => expect(config).toHaveBeenCalledTimes(1));
    fireEvent.click(poster());
    fireEvent.click(screen.getByRole('button', { name: /créer le salon/i }));
    expect(navigate).toHaveBeenCalledTimes(1);
    const [path, opts] = navigate.mock.calls[0];
    expect(path).toMatch(/^\/sketchix\/room\/[A-HJ-NP-Z2-9]{5}\/$/);
    expect(opts).toEqual({
      state: { settings: { mode: 'free', style: 'poster', hardcore: false } },
    });
  });

  it('« Créer le salon » transmet hardcore activé et le mode IA', async () => {
    show();
    await waitFor(() => expect(config).toHaveBeenCalledTimes(1));
    fireEvent.click(screen.getByRole('button', { name: /^Activé/i }));
    fireEvent.click(screen.getByRole('button', { name: /créer le salon/i }));
    expect(navigate.mock.calls[0][1]).toEqual({
      state: { settings: { mode: 'ai', style: 'character', hardcore: true } },
    });
  });

  it('« Rejoindre » navigue vers le code en majuscules, sans réglages', async () => {
    show();
    await waitFor(() => expect(config).toHaveBeenCalledTimes(1));
    fireEvent.change(screen.getByRole('textbox', { name: /code du salon/i }), {
      target: { value: 'abcde' },
    });
    fireEvent.click(screen.getByRole('button', { name: /^Rejoindre$/i }));
    expect(navigate).toHaveBeenCalledTimes(1);
    expect(navigate.mock.calls[0][0]).toBe('/sketchix/room/ABCDE/');
    expect(navigate.mock.calls[0][1]).toBeUndefined();
  });
});
