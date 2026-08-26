import React from 'react';
import { render, screen, waitFor } from '@testing-library/react';
import { describe, it, expect, vi, beforeEach } from 'vitest';
import { SourceBindingsSection } from '../SourceBindingsSection';
import { sourceBindingsService } from '../sourceBindingsService';
import { exploreService } from '../../../explore/services/exploreService';
import { useAuthStore } from '../../../../store/authStore';

vi.mock('../sourceBindingsService', () => ({
  sourceBindingsService: { list: vi.fn(), discover: vi.fn(), activate: vi.fn() },
}));

vi.mock('../../../explore/services/exploreService', () => ({
  exploreService: { getSuwayomiSources: vi.fn() },
}));

const binding = (over: Record<string, unknown> = {}) => ({
  id: 1,
  source_id: '111',
  suwayomi_manga_id: '42',
  source_name: 'Mangakawaii',
  extension_pkg: 'pkg.mangakawaii',
  lang: 'fr',
  matched_title: 'One Piece',
  chapter_count: 308,
  is_active: true,
  ...over,
});

beforeEach(() => {
  vi.clearAllMocks();
  useAuthStore.setState({ isAuthenticated: false, user: null });
});

describe('SourceBindingsSection', () => {
  it('affiche extension, langue et nombre de chapitres', async () => {
    vi.mocked(sourceBindingsService.list).mockResolvedValue([binding()] as never);

    render(<SourceBindingsSection mediaId="one-piece" />);

    expect(await screen.findByText(/Mangakawaii/)).toBeInTheDocument();
    expect(screen.getByText(/fr/)).toBeInTheDocument();
    expect(screen.getByText(/308/)).toBeInTheDocument();
  });

  it('n appelle JAMAIS la découverte au montage', async () => {
    // Le cœur du modèle de coût : ouvrir une fiche ne doit pas réveiller la VM.
    vi.mocked(sourceBindingsService.list).mockResolvedValue([binding()] as never);

    render(<SourceBindingsSection mediaId="one-piece" />);
    await screen.findByText(/Mangakawaii/);

    expect(sourceBindingsService.discover).not.toHaveBeenCalled();
  });

  it('signale un titre qui diffère de celui de la fiche', async () => {
    vi.mocked(sourceBindingsService.list).mockResolvedValue([
      binding({ matched_title: 'One Piece Digital Colored Comics' }),
    ] as never);

    render(<SourceBindingsSection mediaId="one-piece" mangaTitle="One Piece" />);

    expect(await screen.findByText(/One Piece Digital Colored Comics/)).toBeInTheDocument();
  });

  it('cache le bouton de découverte à un visiteur anonyme', async () => {
    vi.mocked(sourceBindingsService.list).mockResolvedValue([] as never);

    render(<SourceBindingsSection mediaId="one-piece" />);

    await waitFor(() => expect(sourceBindingsService.list).toHaveBeenCalled());
    expect(screen.queryByRole('button', { name: /chercher où lire/i })).toBeNull();
  });

  it('montre le bouton à un compte connecté', async () => {
    useAuthStore.setState({ isAuthenticated: true, user: { is_staff: false } as never });
    vi.mocked(sourceBindingsService.list).mockResolvedValue([] as never);

    render(<SourceBindingsSection mediaId="one-piece" />);

    expect(await screen.findByRole('button', { name: /chercher où lire/i })).toBeInTheDocument();
  });

  it('distingue « jamais cherché » de « cherché, rien trouvé »', async () => {
    vi.mocked(sourceBindingsService.list).mockResolvedValue([] as never);

    render(<SourceBindingsSection mediaId="one-piece" />);

    // Sans découverte lancée, le message doit inviter à chercher — pas
    // annoncer une absence qu'on n'a jamais vérifiée.
    expect(await screen.findByText(/pas encore cherché/i)).toBeInTheDocument();
  });

  it('déplie une extension et ne sonde que ses langues', async () => {
    // Catalogue MULTI-extensions : si le filtre du hook disparaissait,
    // s'inversait ou se cassait, `sv-fr` (une AUTRE extension) se retrouverait
    // dans le lot envoyé au service — c'est ce que l'assertion finale détecte.
    useAuthStore.setState({ isAuthenticated: true, user: { is_staff: false } as never });
    vi.mocked(sourceBindingsService.list).mockResolvedValue([
      binding({ id: 1, source_name: 'MangaDex', extension_pkg: 'pkg.md', lang: 'en' }),
    ] as never);
    vi.mocked(exploreService.getSuwayomiSources).mockResolvedValue([
      { id: 'md-en', name: 'MangaDex', lang: 'en', pkg: 'pkg.md' },
      { id: 'md-fr', name: 'MangaDex', lang: 'fr', pkg: 'pkg.md' },
      { id: 'sv-fr', name: 'Scan VF', lang: 'fr', pkg: 'pkg.scanvf' },
    ] as never);
    vi.mocked(sourceBindingsService.discover).mockResolvedValue({
      bindings: [],
      suggestions: [],
      unreachable: [],
    } as never);

    render(<SourceBindingsSection mediaId="one-piece" />);
    const bouton = await screen.findByRole('button', { name: /autres langues/i });
    bouton.click();

    await waitFor(() => expect(sourceBindingsService.discover).toHaveBeenCalled());
    const [, sondees, pkg] = vi.mocked(sourceBindingsService.discover).mock.calls[0];
    expect(pkg).toBe('pkg.md');
    expect((sondees as { id: string }[]).map((s) => s.id).sort()).toEqual(['md-en', 'md-fr']);
  });
});
