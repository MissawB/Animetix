import { describe, it, expect, vi } from 'vitest';
import { render, screen, fireEvent, within } from '@testing-library/react';
import { ClassicHintsPanel } from '../ClassicHintsPanel';
import type { ClassicHintKey, ClassicHints } from '../../../../types';

const hint = (over: Partial<ClassicHints[ClassicHintKey]> = {}) => ({
  label: 'Libellé serveur',
  unlocks_at: 5,
  can_reveal: false,
  revealed: false,
  value: null,
  ...over,
});

const renderPanel = (hints: ClassicHints, guessCount: number, onReveal = vi.fn()) => {
  render(
    <ClassicHintsPanel
      hintKeys={Object.keys(hints) as ClassicHintKey[]}
      hints={hints}
      guessCount={guessCount}
      onReveal={onReveal}
      revealing={false}
    />,
  );
  return onReveal;
};

describe('le panneau des indices', () => {
  it('dit combien d’essais il reste avant un indice verrouillé', () => {
    renderPanel({ studio: hint({ unlocks_at: 10 }) }, 7);
    expect(screen.getByText('Encore 3 essais')).toBeInTheDocument();
    expect(screen.getByText('Prochain indice dans 3 essais')).toBeInTheDocument();
  });

  it('un indice prêt a un bouton nommé, qui révèle cet indice', () => {
    const onReveal = renderPanel({ studio: hint({ can_reveal: true }) }, 5);
    expect(screen.getByText('Un indice est prêt')).toBeInTheDocument();
    fireEvent.click(screen.getByRole('button', { name: 'Révéler l’indice : Studio' }));
    expect(onReveal).toHaveBeenCalledWith('studio');
  });

  it('les libellés viennent de la clé, pas du serveur', () => {
    renderPanel({ year: hint({ label: 'Année de sortie', unlocks_at: 5 }) }, 0);
    // Le mock i18n rend le texte par défaut (français) de la clé.
    expect(screen.getByText('Année')).toBeInTheDocument();
    expect(screen.queryByText('Libellé serveur')).not.toBeInTheDocument();
  });

  it('les tags révélés deviennent des puces', () => {
    renderPanel(
      { tags: hint({ revealed: true, can_reveal: true, value: 'Ninja, Shounen, Action' }) },
      10,
    );
    const list = screen.getByRole('list', { name: 'Tags' });
    expect(
      within(list)
        .getAllByRole('listitem')
        .map((li) => li.textContent),
    ).toEqual(['Ninja', 'Shounen', 'Action']);
  });

  it('la première lettre s’affiche en grand, le nombre de mots se traduit', () => {
    renderPanel(
      {
        letter: hint({ revealed: true, can_reveal: true, value: 'S' }),
        words: hint({ revealed: true, can_reveal: true, value: '3 mots' }),
      },
      10,
    );
    expect(screen.getByText('S')).toHaveClass('text-4xl');
    expect(screen.getByText('3 mots dans le titre')).toBeInTheDocument();
  });

  it('dit quand tous les indices sont révélés', () => {
    renderPanel({ year: hint({ revealed: true, can_reveal: true, value: '2023' }) }, 5);
    expect(screen.getByText('Tous les indices sont révélés')).toBeInTheDocument();
    expect(screen.getByText('2023')).toBeInTheDocument();
  });
});
