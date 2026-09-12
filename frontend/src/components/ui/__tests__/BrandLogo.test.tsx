import { render, screen } from '@testing-library/react';
import { describe, it, expect } from 'vitest';
import { BrandLogo } from '../BrandLogo';

describe('BrandLogo', () => {
  // Le fichier historique `white_logo.png` etait en realite le logo NOIR :
  // charge tel quel dans la navbar, il disparaissait sur le fond de nuit.
  it('loads the ink logo and inverts it under the dark class by default', () => {
    render(<BrandLogo className="h-7" />);
    const img = screen.getByRole('presentation');
    expect(img).toHaveAttribute('src', '/static/img/logo/logo-ink.png');
    expect(img).toHaveClass('dark:invert');
    expect(img).not.toHaveClass('invert');
    expect(img).toHaveClass('h-7');
  });

  it('stays light on a background that is dark in both editions', () => {
    render(<BrandLogo tone="light" alt="Animetix" />);
    const img = screen.getByRole('img', { name: 'Animetix' });
    expect(img).toHaveClass('invert');
    expect(img).not.toHaveClass('dark:invert');
  });

  it('stays ink when asked to', () => {
    render(<BrandLogo tone="ink" alt="Animetix" />);
    const img = screen.getByRole('img', { name: 'Animetix' });
    expect(img).not.toHaveClass('invert');
    expect(img).not.toHaveClass('dark:invert');
  });
});
