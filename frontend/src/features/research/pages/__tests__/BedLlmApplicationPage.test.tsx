import '@testing-library/jest-dom';
import React from 'react';
import { describe, it, expect } from 'vitest';
import { render, screen, within } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import BedLlmApplicationPage from '../BedLlmApplicationPage';
import {
  WORKED_TURN,
  bits,
  applicationMappings,
  candidateQuestions,
  openDecisions,
  questionAxes,
} from '../../data/bedLlmApplication';

/**
 * La page explique une application : ses chiffres sont le sujet, pas un
 * habillage. Les tests portent donc sur les vraies données — retoucher une
 * entropie doit se voir ici.
 */
const renderPage = () =>
  render(
    <MemoryRouter>
      <BedLlmApplicationPage />
    </MemoryRouter>,
  );

describe('BedLlmApplicationPage', () => {
  it('states the transformation the paper undergoes', () => {
    renderPage();
    expect(screen.getByRole('heading', { level: 1 })).toHaveTextContent(/on calcule/i);
    // « forme fermée » revient dans la these et dans la correspondance :
    // c'est le terme central de la page, il est normal qu'il se repete.
    expect(screen.getAllByText(/forme fermée/).length).toBeGreaterThan(0);
  });

  it('lets the reader check the arithmetic of the worked turn', () => {
    renderPage();
    // C'est l'argument de la page : l'ecart entre l'entropie avant et
    // l'esperance des deux issues EST le gain annonce.
    expect(WORKED_TURN.entropyBefore - WORKED_TURN.entropyExpected).toBeCloseTo(
      WORKED_TURN.gain,
      2,
    );
    // Chaque chiffre paraît deux fois — dans le relevé et dans la prose qui
    // le commente — et c'est voulu : le lecteur n'a pas à remonter la page.
    expect(screen.getAllByText(bits(WORKED_TURN.entropyBefore)).length).toBeGreaterThan(0);
    expect(screen.getAllByText(bits(WORKED_TURN.gain)).length).toBeGreaterThan(0);
  });

  it('marks the question the engine actually asked', () => {
    renderPage();
    const chosen = candidateQuestions.filter((q) => q.chosen);
    expect(chosen).toHaveLength(1);
    expect(screen.getByText('posée')).toBeInTheDocument();
    expect(screen.getByText(chosen[0].question)).toBeInTheDocument();
  });

  it('shows a weak candidate next to the strong ones', () => {
    renderPage();
    // Sans contre-exemple, « couverture 51 % » ne veut rien dire au lecteur.
    const weakest = Math.min(...candidateQuestions.map((q) => q.bits));
    const strongest = Math.max(...candidateQuestions.map((q) => q.bits));
    expect(strongest / weakest).toBeGreaterThan(50);
    expect(screen.getByText(bits(weakest, 4))).toBeInTheDocument();
  });

  it('maps every claim about the paper to what the engine does', () => {
    renderPage();
    applicationMappings.forEach((row) => {
      expect(screen.getByText(row.paper)).toBeInTheDocument();
      expect(screen.getByText(row.engine)).toBeInTheDocument();
    });
  });

  it('lists every question axis the engine can use', () => {
    renderPage();
    const axes = screen.getByRole('region', { name: /Sur quoi le moteur peut interroger/i });
    questionAxes.forEach((axis) => {
      expect(within(axes).getByText(axis.namespace)).toBeInTheDocument();
    });
  });

  it('says which decisions the paper left open', () => {
    renderPage();
    openDecisions.forEach((decision) => {
      expect(screen.getByText(decision.title)).toBeInTheDocument();
    });
  });

  it('writes every number the French way', () => {
    // Un « 8.966 » sur une page en français est une coquille, pas un détail.
    expect(bits(WORKED_TURN.entropyBefore)).toBe('8,966');
    renderPage();
    expect(screen.queryByText('8.966')).not.toBeInTheDocument();
  });

  it('renders no stray markdown in prose fields', () => {
    renderPage();
    // Ces chaines ne passent par aucun rendu Markdown : des asterisques y
    // seraient affichees telles quelles.
    [...applicationMappings.map((m) => m.why), ...openDecisions.map((d) => d.body)].forEach(
      (text) => {
        expect(text).not.toMatch(/\*\*/);
      },
    );
  });

  it('offers a way back to the register', () => {
    renderPage();
    expect(screen.getByRole('link', { name: /Registre des papiers/i })).toHaveAttribute(
      'href',
      '/research/papers/',
    );
  });
});
