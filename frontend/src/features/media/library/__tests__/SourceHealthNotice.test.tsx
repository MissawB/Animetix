import React from 'react';
import '@testing-library/jest-dom';
import { render, screen, fireEvent } from '@testing-library/react';
import { describe, it, expect, vi, beforeEach } from 'vitest';
import { SourceHealthNotice } from '../SourceHealthNotice';
import { probeSourceHealth } from '../libraryMigrationService';

vi.mock('../libraryMigrationService', () => ({ probeSourceHealth: vi.fn() }));
vi.mock('../MigrationDialog', () => ({
  MigrationDialog: ({ work }: { work: { external_id: string; source_id: string } }) => (
    <div data-testid="migration">
      {work.external_id}|{work.source_id}
    </div>
  ),
}));

const renderNotice = () =>
  render(<SourceHealthNotice externalId="suwayomi:42:7" title="Berserk" sourceId="42" />);

describe('SourceHealthNotice', () => {
  beforeEach(() => vi.clearAllMocks());

  it('probes the opened work once', async () => {
    vi.mocked(probeSourceHealth).mockResolvedValue({ state: 'alive' });
    renderNotice();
    await screen.findByText(/rouvrez la fiche/);
    expect(probeSourceHealth).toHaveBeenCalledTimes(1);
    expect(probeSourceHealth).toHaveBeenCalledWith('suwayomi:42:7');
  });

  it('offers to move the work when the source serves nothing', async () => {
    vi.mocked(probeSourceHealth).mockResolvedValue({ state: 'empty' });
    renderNotice();
    fireEvent.click(await screen.findByRole('button', { name: 'Chercher une autre source' }));
    expect(screen.getByTestId('migration')).toHaveTextContent('suwayomi:42:7|42');
  });

  it('never offers a migration when the source could not be checked', async () => {
    vi.mocked(probeSourceHealth).mockResolvedValue({ state: 'unknown' });
    renderNotice();
    await screen.findByText(/Impossible de vérifier/);
    expect(screen.queryByRole('button')).toBeNull();
  });

  it('treats a failed probe as unknown, not as an empty source', async () => {
    vi.mocked(probeSourceHealth).mockRejectedValue(new Error('404'));
    renderNotice();
    await screen.findByText(/Impossible de vérifier/);
    expect(screen.queryByRole('button')).toBeNull();
  });
});
