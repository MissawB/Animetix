// Le SECOND point de montage de « Préparer sur le serveur ». Extrait de
// `ChapterList.test.tsx`, arrivé à exactement 500 lignes (le plafond ESLint,
// sans exemption possible) : il n'y avait plus la place d'y couvrir les cas
// manquants de ce montage-ci.
//
// Volontairement dans le MÊME répertoire que `ChapterList.test.tsx` malgré le
// composant testé : c'est ce qui permet aux deux fichiers de partager les mêmes
// chemins relatifs mockés, donc les mêmes fabriques de `serverDownloadsTestKit`.
import { render, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { describe, it, expect, vi, beforeEach } from 'vitest';
import { MangaDetailModal } from '../../../../pages/explore/tachidesk/components/MangaDetailModal';
import { fetchServerQueue, enqueueOnServer } from '../../offline/serverDownloads';
import { useToastStore } from '../../../../store/toastStore';
import { addToQueueMock, invalidateQueriesMock, mockState } from './serverDownloadsTestKit';

vi.mock('@tanstack/react-query', async () =>
  (await import('./serverDownloadsTestKit')).reactQueryMock(),
);
vi.mock('../../offline/serverDownloads', async () =>
  (await import('./serverDownloadsTestKit')).serverDownloadsMock(),
);
vi.mock('../../../../store/authStore', async () =>
  (await import('./serverDownloadsTestKit')).authStoreMock(),
);
vi.mock('../../offline/useDownloadQueue', async () =>
  (await import('./serverDownloadsTestKit')).downloadQueueMock(),
);

const CHAPTERS = [
  { id: 'c1', name: 'Romance Dawn', chapterNumber: 1 },
  { id: 'c2', name: 'Buggy the Clown', chapterNumber: 2 },
];

const renderModal = (
  overrides: {
    isOpen?: boolean;
    onToggleChapterRead?: (chapterNumber: number, next: boolean) => void;
  } = {},
) =>
  render(
    <MangaDetailModal
      isOpen={overrides.isOpen ?? true}
      selectedManga={{ id: '809', title: 'One Piece', thumbnailUrl: '' }}
      mangaDetails={null}
      chapters={CHAPTERS}
      loadingDetails={false}
      importStatus={null}
      importingChapter={null}
      onClose={vi.fn()}
      onReadChapter={vi.fn()}
      getProxiedImageUrl={(url) => url}
      // Composite calculé par useTachideskExplorer (source "1", id Suwayomi
      // brut "809") : c'est cette forme que le lecteur consulte en route.
      progressMediaId="suwayomi:1:809"
      // Requis pour l'import préalable au catalogue : sans cette prop,
      // `onConfirm` refuse de mettre quoi que ce soit en file.
      mangaSource="1"
      onToggleChapterRead={overrides.onToggleChapterRead}
    />,
  );

describe('MangaDetailModal — mise en file (id Suwayomi composite)', () => {
  beforeEach(() => {
    mockState.isAuthenticated = false;
    addToQueueMock.mockClear();
  });

  it('queues chapters under the composite suwayomi:<source>:<id> key, not the raw id', async () => {
    const user = userEvent.setup();
    renderModal();

    await user.click(await screen.findByRole('button', { name: /Sélectionner/ }));
    await user.click(screen.getByRole('checkbox', { name: /chapitre 1/i }));
    await user.click(screen.getByRole('button', { name: /Télécharger \(1\)/ }));

    // La popup importe l'œuvre au catalogue local avant de mettre en file : la
    // mise en file suit un aller-retour réseau.
    await waitFor(() => {
      expect(addToQueueMock).toHaveBeenCalledWith([
        expect.objectContaining({ mediaId: 'suwayomi:1:809', chapterNumber: 1 }),
      ]);
    });
  });
});

describe('MangaDetailModal — préparation sur le serveur', () => {
  beforeEach(() => {
    mockState.isAuthenticated = false;
    mockState.isOwner = true;
    vi.mocked(fetchServerQueue).mockClear();
    vi.mocked(fetchServerQueue).mockResolvedValue({ state: 'STOPPED', queue: [] });
    vi.mocked(enqueueOnServer).mockClear();
    invalidateQueriesMock.mockClear();
    useToastStore.setState({ toasts: [] });
  });

  // Pas de mock `useAuthStore` piloté ici : le signal anonyme de la popup est
  // l'absence de `onToggleChapterRead` (`progressTrackingEnabled`). C'était
  // l'écart le plus risqué de la Task 4, jamais couvert sur ce montage.
  it('explains that an account is needed when onToggleChapterRead is absent (anonymous proxy)', async () => {
    // Le store dit « connecté » : si la popup lisait CE signal, elle
    // n'afficherait pas le message anonyme. En le mettant à `true` ici, on
    // prouve que le seul signal qu'elle consulte est bien l'absence de
    // `onToggleChapterRead`, pas le store — sans ce contre-pied le
    // `beforeEach` (isAuthenticated: false) fait pointer les deux signaux
    // dans le même sens et le test ne distingue plus lequel est lu.
    mockState.isAuthenticated = true;
    const user = userEvent.setup();
    renderModal();

    await user.click(await screen.findByRole('button', { name: /Sélectionner/ }));
    await user.click(screen.getByRole('checkbox', { name: /chapitre 1/i }));

    const button = screen.getByRole('button', { name: /préparer sur le serveur/i });
    expect(button).toBeDisabled();
    expect(screen.getByRole('status')).toHaveTextContent(/connecte-toi/i);
    expect(button.getAttribute('title')).toMatch(/connecte-toi/i);
  });

  // La SECONDE cause, jusqu'ici prouvée sur un seul des deux montages alors que
  // « deux causes, deux messages » est une exigence de conception : elle aurait
  // pu régresser ici sans qu'aucun test ne rougisse.
  it('explains that Suwayomi is unreachable when the status query fails', async () => {
    vi.mocked(fetchServerQueue).mockRejectedValue(new Error('503'));
    // Le statut PROPRIÉTAIRE vient du store, lui, et pas de la prop : une
    // session réelle implique donc que les deux signaux concordent. Sans ce
    // positionnement, la cause « compte non propriétaire » masquerait celle que
    // ce test veut isoler.
    mockState.isAuthenticated = true;
    const user = userEvent.setup();
    // Session valide (`onToggleChapterRead` fourni) : la seule cause restante
    // est l'indisponibilité du serveur.
    renderModal({ onToggleChapterRead: vi.fn() });

    await user.click(await screen.findByRole('button', { name: /Sélectionner/ }));
    await user.click(screen.getByRole('checkbox', { name: /chapitre 1/i }));

    await waitFor(() => {
      const button = screen.getByRole('button', { name: /préparer sur le serveur/i });
      expect(button).toBeDisabled();
      expect(screen.getByRole('status')).toHaveTextContent(/injoignable/i);
      expect(button.getAttribute('title')).toMatch(/injoignable/i);
    });
  });

  // La branche `isOpen` du `enabled`, propre à ce montage : la popup reste
  // MONTÉE en permanence sur la page explorer (seul `Modal` conditionne le
  // rendu DOM, pas les Hooks au-dessus). Sans elle, ouvrir la page explorer
  // tirerait `/downloads/` alors qu'aucune popup n'est ouverte.
  it('queries no status while the popup is closed', async () => {
    renderModal({ isOpen: false, onToggleChapterRead: vi.fn() });

    await new Promise((resolve) => setTimeout(resolve, 20));
    expect(fetchServerQueue).not.toHaveBeenCalled();
  });

  it('queries the status once the popup is open', async () => {
    renderModal({ onToggleChapterRead: vi.fn() });

    await waitFor(() => expect(fetchServerQueue).toHaveBeenCalled());
  });

  it('confirms the success out loud and refreshes the tracking section', async () => {
    // Le statut PROPRIÉTAIRE vient du store, pas de la prop `onToggleChapterRead` :
    // une session réelle implique que les deux signaux concordent.
    mockState.isAuthenticated = true;
    const user = userEvent.setup();
    renderModal({ onToggleChapterRead: vi.fn() });

    await user.click(await screen.findByRole('button', { name: /Sélectionner/ }));
    await user.click(screen.getByRole('checkbox', { name: /chapitre 1/i }));
    const button = await screen.findByRole('button', { name: /préparer sur le serveur/i });
    await waitFor(() => expect(button).not.toBeDisabled());
    await user.click(button);

    expect(enqueueOnServer).toHaveBeenCalledWith('suwayomi:1:809', [1]);
    await waitFor(() => {
      expect(
        useToastStore
          .getState()
          .toasts.map((t) => t.message)
          .join(' '),
      ).toMatch(/confiés au serveur/i);
    });
    expect(invalidateQueriesMock).toHaveBeenCalledWith({
      queryKey: ['suwayomi', 'server-downloads'],
    });
  });
});
