// Point de montage de la sonde de santé d'une source (`SourceHealthNotice`) :
// seulement pour une œuvre SUIVIE dont la fiche ne montre aucun chapitre — la
// sonde force un vrai aller-retour vers la source, et l'API la refuse hors
// bibliothèque. Même répertoire que `MangaDetailModal.server.test.tsx` pour
// partager les mocks de `serverDownloadsTestKit`.
import { render, screen } from '@testing-library/react';
import { describe, it, expect, vi } from 'vitest';
import { MangaDetailModal } from '../../../../pages/explore/tachidesk/components/MangaDetailModal';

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
vi.mock('../../../media/library/SourceHealthNotice', () => ({
  SourceHealthNotice: ({ externalId, sourceId }: { externalId: string; sourceId: string }) => (
    <div data-testid="source-health">
      {externalId}|{sourceId}
    </div>
  ),
}));

const renderModal = (opts: {
  isFavorited: boolean;
  chapters: { id: string; name: string; chapterNumber: number }[];
}) =>
  render(
    <MangaDetailModal
      isOpen
      selectedManga={{ id: '809', title: 'Berserk', thumbnailUrl: '' }}
      mangaDetails={null}
      chapters={opts.chapters}
      loadingDetails={false}
      importStatus={null}
      importingChapter={null}
      onClose={vi.fn()}
      onReadChapter={vi.fn()}
      getProxiedImageUrl={(url) => url}
      isFavorited={opts.isFavorited}
      progressMediaId="suwayomi:1:809"
      mangaSource="1"
    />,
  );

describe('MangaDetailModal — sonde de santé de la source', () => {
  it('probes a followed work that shows no chapter', () => {
    renderModal({ isFavorited: true, chapters: [] });
    expect(screen.getByTestId('source-health')).toHaveTextContent('suwayomi:1:809|1');
  });

  it('does not probe a work outside the library', () => {
    renderModal({ isFavorited: false, chapters: [] });
    expect(screen.queryByTestId('source-health')).toBeNull();
  });

  it('does not probe a work that has chapters', () => {
    renderModal({
      isFavorited: true,
      chapters: [{ id: 'c1', name: 'Le Chevalier noir', chapterNumber: 1 }],
    });
    expect(screen.queryByTestId('source-health')).toBeNull();
  });
});
