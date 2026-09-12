import '@testing-library/jest-dom';
import React from 'react';
import { render, screen, fireEvent } from '@testing-library/react';
import { describe, it, expect, vi } from 'vitest';
import { SketchixLobbySetup } from '../SketchixLobbySetup';
import type { SketchixSettings } from '../sketchixTypes';

const settings: SketchixSettings = {
  difficulty: 'Normal',
  round_seconds: 60,
  rounds: 3,
  mode: 'ai',
  style: 'character',
  hardcore: false,
};

function show(over: Partial<React.ComponentProps<typeof SketchixLobbySetup>> = {}) {
  const onSettings = vi.fn();
  render(
    <SketchixLobbySetup
      isHost
      players={[]}
      settings={settings}
      isAuthenticated
      styles={['character', 'manga', 'poster']}
      aiStyles={['character']}
      onName={vi.fn()}
      onSettings={onSettings}
      onStart={vi.fn()}
      {...over}
    />,
  );
  return { onSettings };
}

describe('SketchixLobbySetup — réglages v2', () => {
  it("invité en mode IA : l'avertissement « pas noté » s'affiche", () => {
    show({ isAuthenticated: false, settings: { ...settings, mode: 'ai' } });
    expect(screen.getByText(/exposé mais pas noté/i)).toBeInTheDocument();
  });

  it("invité en mode gratuit : pas d'avertissement, tout le monde est classé par les votes", () => {
    show({ isAuthenticated: false, settings: { ...settings, mode: 'free' } });
    expect(screen.queryByText(/exposé mais pas noté/i)).toBeNull();
  });

  it('affiche les groupes mode, style et hardcore avec l’état courant', () => {
    show();
    expect(screen.getByRole('group', { name: 'Mode' })).toBeInTheDocument();
    expect(screen.getByRole('group', { name: 'Style' })).toBeInTheDocument();
    expect(screen.getByRole('group', { name: 'Hardcore' })).toBeInTheDocument();
    expect(screen.getByRole('button', { name: 'IA' })).toHaveAttribute('aria-pressed', 'true');
    expect(screen.getByRole('button', { name: 'Personnage' })).toHaveAttribute(
      'aria-pressed',
      'true',
    );
    expect(screen.getByRole('button', { name: 'Désactivé' })).toHaveAttribute(
      'aria-pressed',
      'true',
    );
  });

  it('l’hôte envoie un réglage partiel', () => {
    const { onSettings } = show({ aiStyles: ['character', 'manga', 'poster'] });
    fireEvent.click(screen.getByRole('button', { name: 'Gratuit' }));
    expect(onSettings).toHaveBeenCalledWith({ mode: 'free' });
    fireEvent.click(screen.getByRole('button', { name: 'Mangaka' }));
    expect(onSettings).toHaveBeenCalledWith({ style: 'manga' });
    fireEvent.click(screen.getByRole('button', { name: 'Activé' }));
    expect(onSettings).toHaveBeenCalledWith({ hardcore: true });
  });

  it('un style non calibré choisi en mode IA bascule aussi le mode en gratuit', () => {
    const { onSettings } = show();
    fireEvent.click(screen.getByRole('button', { name: 'Affiche' }));
    expect(onSettings).toHaveBeenCalledWith({ style: 'poster', mode: 'free' });
  });

  it('un style non calibré choisi en mode gratuit ne touche pas au mode', () => {
    const { onSettings } = show({ settings: { ...settings, mode: 'free' } });
    fireEvent.click(screen.getByRole('button', { name: 'Affiche' }));
    expect(onSettings).toHaveBeenCalledWith({ style: 'poster' });
  });

  it('un non-hôte voit les réglages désactivés', () => {
    show({ isHost: false });
    for (const name of ['IA', 'Gratuit', 'Mangaka', 'Activé']) {
      expect(screen.getByRole('button', { name })).toBeDisabled();
    }
  });

  it('« IA » est grisé quand le style courant n’est pas calibré', () => {
    show({ settings: { ...settings, style: 'poster', mode: 'free' } });
    expect(screen.getByRole('button', { name: 'IA' })).toBeDisabled();
    expect(screen.getByRole('button', { name: 'Gratuit' })).toBeEnabled();
  });

  it('« IA » reste disponible pour un style calibré côté serveur', () => {
    show({ settings: { ...settings, style: 'poster' }, aiStyles: ['character', 'poster'] });
    expect(screen.getByRole('button', { name: 'IA' })).toBeEnabled();
  });

  it('seuls les styles servis par la config sont proposés : sans case ingérée, pas de « Mangaka »', () => {
    show({ styles: ['character', 'poster'] });
    expect(screen.queryByRole('button', { name: 'Mangaka' })).toBeNull();
    expect(screen.getByRole('button', { name: 'Personnage' })).toBeInTheDocument();
    expect(screen.getByRole('button', { name: 'Affiche' })).toBeInTheDocument();
  });
});
