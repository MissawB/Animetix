import { render, screen } from '@testing-library/react';
import { describe, it, expect, vi } from 'vitest';
import { ProfileStatsSection } from '../ProfileStatsSection';

vi.mock('react-i18next', () => ({
  useTranslation: () => ({
    t: (_k: string, d?: string) => d ?? _k,
    i18n: { language: 'fr' },
  }),
}));

describe('ProfileStatsSection', () => {
  it('peint les chiffres avec les tokens de thème, jamais un hex figé', () => {
    // Le jaune de nuit mesure 1.73:1 sur le papier de l'édition du matin :
    // un hex ici rend le chiffre illisible en clair. Les chiffres portent
    // l'encre de surface, par classe, sans style en ligne.
    render(<ProfileStatsSection totalWins={42} totalGames={60} currentStreak={3} maxStreak={9} />);

    const value = screen.getByText('42');
    expect(value.closest('[class*="text-surface-text"]')).not.toBeNull();
    expect(value.getAttribute('style')).toBeNull();
  });

  it('dérive le taux de réussite des victoires et des parties', () => {
    render(<ProfileStatsSection totalWins={42} totalGames={60} currentStreak={3} maxStreak={9} />);
    expect(screen.getByText('70 %')).toBeInTheDocument();
  });

  it('affiche un tiret plutôt que 0 % sans aucune partie', () => {
    render(<ProfileStatsSection totalWins={0} totalGames={0} />);
    expect(screen.getByText('—')).toBeInTheDocument();
  });
});
