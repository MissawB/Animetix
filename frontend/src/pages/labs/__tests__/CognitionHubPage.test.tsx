import React from 'react';
import { describe, it, expect } from 'vitest';
import { render } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import CognitionHubPage from '../CognitionHubPage';

const renderPage = () =>
  render(
    <MemoryRouter>
      <CognitionHubPage />
    </MemoryRouter>,
  );

describe('CognitionHubPage', () => {
  // Trois entrées de META tiennent un token `rgb(var(--color-…))` (archetype,
  // memory, simulator) au lieu d'un hex littéral. `stroke` est un attribut de
  // présentation SVG : il ne fait AUCUNE substitution `var()`, contrairement à
  // `style.stroke` qui passe par le moteur CSS normal. Un test statique (grep)
  // ne distingue pas les deux formes : `stroke={ink.warningInk}` (encre déjà
  // résolue, valide) et `stroke={node.hex}` (token non résolu, invalide) sont
  // textuellement identiques dans le JSX. Seul un test de rendu, qui inspecte
  // les attributs réellement posés sur le DOM, peut voir la différence.
  it('ne pose aucun token rgb(var(...)) non résolu sur un attribut de présentation des <line> de la constellation', () => {
    const { container } = renderPage();

    const lines = container.querySelectorAll('svg line');
    // Six synapses dans labHubData.cognitionLabs → six traits (Neuro-Memory
    // est partie avec sa page, le 2026-09-12).
    expect(lines.length).toBe(6);

    lines.forEach((line) => {
      Array.from(line.attributes).forEach((attr) => {
        // `style` est l'exception légitime : le CSS inline résout `var()`
        // normalement. Les autres attributs (stroke, fill, …) ne le font pas.
        if (attr.name === 'style') return;
        expect(attr.value).not.toContain('var(');
      });
    });
  });
});
