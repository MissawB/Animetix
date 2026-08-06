import { render, screen } from '@testing-library/react';
import { describe, it, expect, vi, beforeEach } from 'vitest';
import { OrphanedSourcesBanner } from '../OrphanedSourcesBanner';
import { fetchOrphans } from '../libraryMigrationService';

vi.mock('../libraryMigrationService', () => ({ fetchOrphans: vi.fn() }));

describe('OrphanedSourcesBanner', () => {
  beforeEach(() => vi.clearAllMocks());

  it('names the works whose source is gone', async () => {
    vi.mocked(fetchOrphans).mockResolvedValue({
      status: 'ok',
      orphans: [{ external_id: 'suwayomi:999:70', title: 'Berserk', source_id: '999' }],
    });

    render(<OrphanedSourcesBanner />);

    expect(await screen.findByText(/Berserk/)).toBeInTheDocument();
  });

  it('stays silent when the state could not be verified', async () => {
    /* Suwayomi éteint : afficher une alarme répondrait à une question que
       l'utilisateur n'a pas posée, sur une page qui fonctionne très bien
       sans lui. Le silence est le comportement voulu, pas un oubli. */
    vi.mocked(fetchOrphans).mockResolvedValue({ status: 'unknown', orphans: [] });

    const { container } = render(<OrphanedSourcesBanner />);
    await vi.waitFor(() => expect(fetchOrphans).toHaveBeenCalled());

    expect(container).toBeEmptyDOMElement();
  });

  it('stays silent when nothing is orphaned', async () => {
    vi.mocked(fetchOrphans).mockResolvedValue({ status: 'ok', orphans: [] });

    const { container } = render(<OrphanedSourcesBanner />);
    await vi.waitFor(() => expect(fetchOrphans).toHaveBeenCalled());

    expect(container).toBeEmptyDOMElement();
  });
});
