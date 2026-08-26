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

// `useQueryClient` est mocké plutôt qu'enveloppé dans un `QueryClientProvider` :
// c'est la CLÉ invalidée qui est sous test, et un vrai client la rendrait
// indirecte (il faudrait inspecter son cache pour la lire).
const invalidateQueriesMock = vi.fn();
vi.mock('@tanstack/react-query', () => ({
  useQueryClient: () => ({ invalidateQueries: invalidateQueriesMock }),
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

  it('invalide la liste de chapitres après une activation', async () => {
    // Sans cela la liste dessous garde les 1196 chapitres de l'ancienne source :
    // `staleTime` 5 min ET persistance IndexedDB 24 h, donc même un
    // rechargement de page ne la rafraîchit pas.
    useAuthStore.setState({ isAuthenticated: true, user: { is_staff: false } as never });
    vi.mocked(sourceBindingsService.list).mockResolvedValue([
      binding({ id: 7, is_active: false }),
    ] as never);
    vi.mocked(sourceBindingsService.activate).mockResolvedValue({
      synced: 308,
      unavailable: 888,
    } as never);

    render(<SourceBindingsSection mediaId="one-piece" />);
    (await screen.findByRole('button', { name: /utiliser/i })).click();

    await waitFor(() => expect(invalidateQueriesMock).toHaveBeenCalled());
    expect(invalidateQueriesMock).toHaveBeenCalledWith({
      queryKey: ['media', 'Manga', 'one-piece', 'chapters'],
    });
    expect(vi.mocked(sourceBindingsService.activate)).toHaveBeenCalledWith(7);
  });

  it('affiche le message du 409 quand la source activée est muette', async () => {
    // Trois appels du service passent `skipToast: true` : sans ce `catch`,
    // l'utilisateur ne voit RIEN — pas même un spinner qui s'arrête.
    useAuthStore.setState({ isAuthenticated: true, user: { is_staff: false } as never });
    vi.mocked(sourceBindingsService.list).mockResolvedValue([
      binding({ id: 7, is_active: false }),
    ] as never);
    vi.mocked(sourceBindingsService.activate).mockRejectedValue(
      new Error("Mangakawaii (fr) n'a rendu aucun chapitre : bascule refusée."),
    );

    render(<SourceBindingsSection mediaId="one-piece" />);
    (await screen.findByRole('button', { name: /utiliser/i })).click();

    expect(await screen.findByRole('alert')).toHaveTextContent(/aucun chapitre/i);
    expect(invalidateQueriesMock).not.toHaveBeenCalled();
  });

  it('remonte l échec du dépliage au lieu de le taire', async () => {
    useAuthStore.setState({ isAuthenticated: true, user: { is_staff: false } as never });
    vi.mocked(sourceBindingsService.list).mockResolvedValue([
      binding({ extension_pkg: 'pkg.md', source_name: 'MangaDex' }),
    ] as never);
    vi.mocked(exploreService.getSuwayomiSources).mockRejectedValue(
      new Error('Suwayomi injoignable'),
    );

    render(<SourceBindingsSection mediaId="one-piece" />);
    (await screen.findByRole('button', { name: /autres langues/i })).click();

    expect(await screen.findByRole('alert')).toHaveTextContent(/injoignable/i);
  });

  it('dit combien de langues il a laissées de côté', async () => {
    // MangaDex a 61 déclinaisons : en sonder 40 sans le dire est exactement la
    // « troncature silencieuse » que la spec §8 interdit.
    useAuthStore.setState({ isAuthenticated: true, user: { is_staff: false } as never });
    vi.mocked(sourceBindingsService.list).mockResolvedValue([
      binding({ extension_pkg: 'pkg.md', source_name: 'MangaDex' }),
    ] as never);
    vi.mocked(exploreService.getSuwayomiSources).mockResolvedValue(
      Array.from({ length: 61 }, (_, i) => ({
        id: `md-${i}`,
        name: 'MangaDex',
        lang: `l${i}`,
        pkg: 'pkg.md',
      })) as never,
    );
    vi.mocked(sourceBindingsService.discover).mockResolvedValue({
      bindings: [],
      suggestions: [],
      unreachable: [],
    } as never);

    render(<SourceBindingsSection mediaId="one-piece" />);
    (await screen.findByRole('button', { name: /autres langues/i })).click();

    const avis = await screen.findByText(/40 langues sondées sur 61/i);
    expect(avis).toBeInTheDocument();
    const [, sondees] = vi.mocked(sourceBindingsService.discover).mock.calls[0];
    expect((sondees as unknown[]).length).toBe(40);
  });

  it('déplier une extension ne grise NI la découverte NI les autres extensions', async () => {
    useAuthStore.setState({ isAuthenticated: true, user: { is_staff: false } as never });
    vi.mocked(sourceBindingsService.list).mockResolvedValue([
      binding({ id: 1, source_name: 'MangaDex', extension_pkg: 'pkg.md' }),
      binding({ id: 2, source_name: 'Scan VF', extension_pkg: 'pkg.scanvf' }),
    ] as never);
    // Jamais résolue : le dépliage reste EN COURS pendant les assertions.
    vi.mocked(exploreService.getSuwayomiSources).mockReturnValue(new Promise(() => {}) as never);

    render(<SourceBindingsSection mediaId="one-piece" />);
    const deplier = await screen.findAllByRole('button', { name: /autres langues/i });
    deplier[0].click();

    await waitFor(() => expect(deplier[0]).toBeDisabled());
    expect(deplier[1]).not.toBeDisabled();
    expect(screen.getByRole('button', { name: /chercher où lire/i })).not.toBeDisabled();
  });
});
