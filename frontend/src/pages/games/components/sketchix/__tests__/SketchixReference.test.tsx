import '@testing-library/jest-dom';
import React from 'react';
import { render, screen } from '@testing-library/react';
import { describe, it, expect } from 'vitest';
import { SketchixReference } from '../SketchixReference';

const subject = { kind: 'manga' as const, title: 'Case', image: 'x.png', external_id: '1' };

describe('SketchixReference', () => {
  it('affiche l’indice sous le titre quand le sujet en a un', () => {
    render(
      <SketchixReference
        subject={{ ...subject, caption: 'Un samouraï sous la pluie' }}
        roundIndex={1}
        rounds={3}
      />,
    );
    expect(screen.getByText('Case')).toBeInTheDocument();
    const hint = screen.getByText(/un samouraï sous la pluie/i);
    expect(hint.tagName).toBe('P');
    expect(hint).toHaveTextContent(/indice/i);
  });

  it('sans caption, aucun indice', () => {
    render(<SketchixReference subject={subject} roundIndex={1} rounds={3} />);
    expect(screen.queryByText(/indice/i)).toBeNull();
  });
});
