import '@testing-library/jest-dom';
import React from 'react';
import { render, screen, fireEvent, waitFor, act } from '@testing-library/react';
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
    // La note Bêta et le sous-titre ne promettent plus une note IA qui n'est
    // ouverte pour aucun style depuis le 2026-09-18 : ils disent le vote, et
    // que la note IA arrive quand la calibration sera faite.
    expect(screen.getByText(/bêta/i)).toHaveTextContent(/vote/i);
    expect(screen.getByText(/bêta/i)).not.toHaveTextContent(/peut surprendre/i);
    expect(screen.queryByText(/l’IA note la ressemblance/i)).toBeNull();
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

  it('seuls les styles servis par la config sont proposés : sans case ingérée, pas de « Mangaka »', async () => {
    config.mockResolvedValue({ ...calibrated(['character']), styles: ['character', 'poster'] });
    show();
    await waitFor(() => expect(config).toHaveBeenCalledTimes(1));
    await waitFor(() => expect(screen.queryByRole('button', { name: /^Mangaka/i })).toBeNull());
    expect(screen.getByRole('button', { name: /^Personnage/i })).toBeInTheDocument();
    expect(poster()).toBeInTheDocument();
  });

  it('un style choisi avant la config puis non servi retombe sur « Personnage »', async () => {
    let resolve: (c: unknown) => void = () => {};
    config.mockReturnValue(
      new Promise((r) => {
        resolve = r;
      }),
    );
    show();
    fireEvent.click(screen.getByRole('button', { name: /^Mangaka/i }));
    expect(screen.getByRole('button', { name: /^Mangaka/i })).toHaveAttribute(
      'aria-pressed',
      'true',
    );
    await act(async () => {
      resolve({ ...calibrated(['character']), styles: ['character', 'poster'] });
    });
    expect(screen.queryByRole('button', { name: /^Mangaka/i })).toBeNull();
    expect(screen.getByRole('button', { name: /^Personnage/i })).toHaveAttribute(
      'aria-pressed',
      'true',
    );
    fireEvent.click(screen.getByRole('button', { name: /créer le salon/i }));
    // Le mode « Gratuit » posé par le clic sur Mangaka reste tel quel : le
    // salon créé porte bien le style de repli, jamais un style non servi.
    expect(navigate.mock.calls[0][1].state.settings).toEqual(
      expect.objectContaining({ style: 'character' }),
    );
  });

  it('la rubrique « Comment jouer » couvre les deux modes', async () => {
    show();
    await waitFor(() => expect(config).toHaveBeenCalledTimes(1));
    expect(screen.getByText('Le sujet')).toBeInTheDocument();
    expect(screen.getByText(/personnage, case de manga ou affiche/i)).toBeInTheDocument();
    expect(screen.getByText('Le crayon')).toBeInTheDocument();
    expect(screen.getByText('Le verdict')).toBeInTheDocument();
    expect(screen.getByText(/en mode gratuit, les joueurs votent/i)).toBeInTheDocument();
    expect(
      screen.getByText(/en mode ia, connecte-toi pour être noté ; en mode gratuit/i),
    ).toBeInTheDocument();
    expect(screen.queryByText('Le personnage')).toBeNull();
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
