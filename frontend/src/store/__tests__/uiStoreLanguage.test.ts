import { describe, expect, it, vi, beforeEach } from 'vitest';
import { languageHref, useUIStore } from '../uiStore';

describe('selecteur de langue', () => {
  beforeEach(() => {
    vi.restoreAllMocks();
  });

  it('construit l URL de l autre prefixe en gardant requete et ancre', () => {
    const href = languageHref(
      { pathname: '/fr/media/Anime/21/', search: '?tab=chapters', hash: '#top' },
      'en',
    );
    expect(href).toBe('/en/media/Anime/21/?tab=chapters#top');
  });

  it('recharge la page plutot que de naviguer cote client', () => {
    // AppRouter fige `basename` dans un useMemo a dependances vides : changer
    // de prefixe sans rechargement laisserait le routeur sur l'ancien basename.
    const assign = vi.fn();
    vi.stubGlobal('location', {
      pathname: '/fr/explore/',
      search: '',
      hash: '',
      assign,
    });

    useUIStore.getState().setCurrentLang('English');

    expect(assign).toHaveBeenCalledWith('/en/explore/');
  });

  it('reflete la langue choisie dans l etat avant de recharger', () => {
    vi.stubGlobal('location', { pathname: '/fr/', search: '', hash: '', assign: vi.fn() });
    useUIStore.getState().setCurrentLang('English');
    expect(useUIStore.getState().currentLang).toBe('English');
  });

  it('ne recharge pas quand la langue choisie est deja celle de l URL courante', () => {
    // Choisir "Francais" alors que l'URL est deja /fr/... ne doit couter ni
    // aller-retour reseau ni partie en cours perdue.
    const assign = vi.fn();
    vi.stubGlobal('location', {
      pathname: '/fr/explore/',
      search: '?tab=chapters',
      hash: '#top',
      assign,
    });

    useUIStore.getState().setCurrentLang('Français');

    expect(assign).not.toHaveBeenCalled();
    expect(useUIStore.getState().currentLang).toBe('Français');
  });
});
