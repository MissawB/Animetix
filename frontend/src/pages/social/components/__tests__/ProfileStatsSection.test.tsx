import { render, screen } from '@testing-library/react';
import { describe, it, expect, vi } from 'vitest';
import { ProfileStatsSection } from '../ProfileStatsSection';

vi.mock('react-i18next', () => ({
  useTranslation: () => ({ t: (_k: string, d?: string) => d ?? _k }),
}));

describe('ProfileStatsSection', () => {
  it('peint les chiffres avec un token de thème, jamais un hex figé', () => {
    // Le jaune de nuit mesure 1.73:1 sur le papier de l'édition du matin :
    // un hex ici rend le chiffre principal illisible en clair.
    render(<ProfileStatsSection xp={42} achievementsCount={7} collectionCount={3} />);

    const value = screen.getByText('42');
    expect(value.getAttribute('style')).toContain('var(--color-warning-ink)');
    expect(value.getAttribute('style')).not.toMatch(/#[0-9a-f]{6}/i);
  });
});
