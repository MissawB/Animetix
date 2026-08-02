// frontend/src/features/manga-reader/offline/__tests__/QueueBadge.test.tsx
import { render, screen } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import { describe, it, expect, beforeEach } from 'vitest';
import { QueueBadge } from '../QueueBadge';
import { useDownloadQueue } from '../useDownloadQueue';

const item = (n: number, status: 'pending' | 'active' | 'failed') => ({
  mediaId: 'm1',
  mediaTitle: 'One Piece',
  chapterNumber: n,
  chapterTitle: `Chapitre ${n}`,
  status,
  attempts: 0,
  queuedAt: 0,
});

const renderBadge = () =>
  render(
    <MemoryRouter>
      <QueueBadge />
    </MemoryRouter>,
  );

beforeEach(() => useDownloadQueue.setState({ items: [], state: 'idle', activeProgress: 0 }));

describe('QueueBadge', () => {
  it('renders nothing when the queue is empty', () => {
    const { container } = renderBadge();
    expect(container).toBeEmptyDOMElement();
  });

  it('counts what is left while the queue runs', () => {
    useDownloadQueue.setState({
      items: [item(1, 'active'), item(2, 'pending'), item(3, 'pending')],
      state: 'running',
    });
    renderBadge();
    expect(screen.getByRole('link', { name: /3 chapitres en attente/i })).toBeInTheDocument();
  });

  it('says the queue is stuck when the quota paused it', () => {
    // Sans ce signal, une file bloquée resterait invisible : on empile, on
    // ferme l'onglet, et rien ne dit que plus rien ne progresse.
    useDownloadQueue.setState({ items: [item(1, 'pending')], state: 'paused-quota' });
    renderBadge();
    expect(screen.getByRole('link', { name: /stockage plein/i })).toBeInTheDocument();
  });

  it('renders nothing when only failures remain', () => {
    // Un échec ne « progresse » pas : il se règle sur la page hors-ligne, il
    // n'a rien à faire dans un indicateur d'avancement.
    useDownloadQueue.setState({ items: [item(1, 'failed')], state: 'idle' });
    const { container } = renderBadge();
    expect(container).toBeEmptyDOMElement();
  });
});
