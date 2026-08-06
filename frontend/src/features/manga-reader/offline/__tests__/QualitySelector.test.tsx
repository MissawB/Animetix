import { describe, it, expect, beforeEach } from 'vitest';
import { render, screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { QualitySelector } from '../QualitySelector';
import { useDownloadQualityStore } from '../useDownloadQualityStore';

describe('QualitySelector', () => {
  beforeEach(() => {
    localStorage.clear();
    useDownloadQualityStore.setState({ quality: 'original' });
  });

  it('renders the three presets and marks the current one', () => {
    render(<QualitySelector />);

    expect(screen.getByRole('button', { name: 'Originale' })).toHaveAttribute(
      'aria-pressed',
      'true',
    );
    expect(screen.getByRole('button', { name: 'Équilibrée' })).toHaveAttribute(
      'aria-pressed',
      'false',
    );
    expect(screen.getByRole('button', { name: 'Compacte' })).toBeInTheDocument();
  });

  it('writes the chosen preset to the store', async () => {
    const user = userEvent.setup();
    render(<QualitySelector />);

    await user.click(screen.getByRole('button', { name: 'Compacte' }));

    expect(useDownloadQualityStore.getState().quality).toBe('compact');
  });

  // Sans cette ligne, un utilisateur qui vient de choisir « Compacte » peut
  // croire que sa bibliothèque va rétrécir toute seule.
  it('says the setting only affects future downloads', () => {
    render(<QualitySelector />);

    expect(screen.getByText(/prochains téléchargements/i)).toBeInTheDocument();
  });

  it('describes the consequence of the current preset', async () => {
    const user = userEvent.setup();
    render(<QualitySelector />);

    await user.click(screen.getByRole('button', { name: 'Compacte' }));

    expect(screen.getByText(/65 %/)).toBeInTheDocument();
  });
});
