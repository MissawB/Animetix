import React from 'react';
import { render, screen } from '@testing-library/react';
import { describe, it, expect } from 'vitest';
import { MemoryRouter, Routes, Route, useLocation } from 'react-router-dom';
import ExpertNexusPage from '../ExpertNexusPage';

/** L'ancienne route renvoie vers le mode « Par question » de la Recherche. */

const Landing: React.FC = () => {
  const loc = useLocation();
  return <div>arrivé : {loc.pathname + loc.search}</div>;
};

const renderAt = (entry: string) =>
  render(
    <MemoryRouter initialEntries={[entry]}>
      <Routes>
        <Route path="/search/expert-nexus/" element={<ExpertNexusPage />} />
        <Route path="/search/" element={<Landing />} />
      </Routes>
    </MemoryRouter>,
  );

describe('ExpertNexusPage', () => {
  it('renvoie vers /search/?mode=question en gardant la question', () => {
    renderAt('/search/expert-nexus/?q=pourquoi%20Guts');
    expect(
      screen.getByText('arrivé : /search/?mode=question&q=pourquoi%20Guts'),
    ).toBeInTheDocument();
  });

  it('sans question, renvoie vers le mode seul', () => {
    renderAt('/search/expert-nexus/');
    expect(screen.getByText('arrivé : /search/?mode=question')).toBeInTheDocument();
  });
});
