import { describe, it, expect, vi, beforeEach } from 'vitest';
import { render, screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { ChapterDownloadButton } from './ChapterDownloadButton';
import * as library from '../offline/offlineLibrary';

const CHAPTER = { id: 1, number: 1, title: 'Ch1', pages: [{ number: 0, image_url: 'u0' }] };

// Mock du MODULE (pas du store) honorant le sélecteur, même motif que les
// autres suites qui traversent la file — voir TachideskExplorerPage.test.tsx.
const add = vi.fn();
let storeState: { items: unknown[]; activeProgress: number } = { items: [], activeProgress: 0 };
vi.mock('../offline/useDownloadQueue', () => ({
  useDownloadQueue: (selector: (s: unknown) => unknown) => selector({ ...storeState, add }),
}));

describe('ChapterDownloadButton', () => {
  beforeEach(() => {
    vi.restoreAllMocks();
    add.mockClear();
    storeState = { items: [], activeProgress: 0 };
  });

  it('is idle and queues the chapter on click when not downloaded and not queued', async () => {
    vi.spyOn(library, 'isChapterDownloaded').mockResolvedValue(false);
    render(<ChapterDownloadButton mediaId="m1" mediaTitle="T" chapter={CHAPTER} />);

    const btn = await screen.findByRole('button', { name: /mettre en file/i });
    await userEvent.click(btn);

    expect(add).toHaveBeenCalledWith([
      { mediaId: 'm1', mediaTitle: 'T', chapterNumber: 1, chapterTitle: 'Ch1' },
    ]);
  });

  it('shows queue progress while this chapter is the active download', async () => {
    vi.spyOn(library, 'isChapterDownloaded').mockResolvedValue(false);
    storeState = {
      items: [{ mediaId: 'm1', chapterNumber: 1, status: 'active' }],
      activeProgress: 0.42,
    };
    render(<ChapterDownloadButton mediaId="m1" mediaTitle="T" chapter={CHAPTER} />);
    expect(await screen.findByText('42%')).toBeInTheDocument();
  });

  it('shows a waiting indicator while this chapter is pending in the queue', async () => {
    vi.spyOn(library, 'isChapterDownloaded').mockResolvedValue(false);
    storeState = {
      items: [{ mediaId: 'm1', chapterNumber: 1, status: 'pending' }],
      activeProgress: 0,
    };
    render(<ChapterDownloadButton mediaId="m1" mediaTitle="T" chapter={CHAPTER} />);
    expect(await screen.findByLabelText(/en file d'attente/i)).toBeInTheDocument();
  });

  it('shows a failure indicator when this chapter failed in the queue', async () => {
    vi.spyOn(library, 'isChapterDownloaded').mockResolvedValue(false);
    storeState = {
      items: [{ mediaId: 'm1', chapterNumber: 1, status: 'failed', failedReason: 'réseau' }],
      activeProgress: 0,
    };
    render(<ChapterDownloadButton mediaId="m1" mediaTitle="T" chapter={CHAPTER} />);
    expect(await screen.findByLabelText(/échec du téléchargement/i)).toBeInTheDocument();
  });

  it('shows a remove action when already downloaded, and removes on click', async () => {
    vi.spyOn(library, 'isChapterDownloaded').mockResolvedValue(true);
    const deleteChapter = vi.spyOn(library, 'deleteChapter').mockResolvedValue(undefined);
    render(<ChapterDownloadButton mediaId="m1" mediaTitle="T" chapter={CHAPTER} />);

    const btn = await screen.findByRole('button', { name: /supprimer/i });
    await userEvent.click(btn);

    expect(deleteChapter).toHaveBeenCalledWith('m1', 1);
  });
});
