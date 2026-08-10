import '@testing-library/jest-dom';
import React from 'react';
import { describe, it, expect } from 'vitest';
import { render, screen, fireEvent } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import ResearchPapersPage from '../ResearchPapersPage';
import type { ResearchPaper } from '../../data/papers';

interface MotionProps {
  children?: React.ReactNode;
  layout?: unknown;
  initial?: unknown;
  animate?: unknown;
  exit?: unknown;
  transition?: unknown;
  className?: string;
}

const strip = (props: MotionProps) => {
  const { children, layout, initial, animate, exit, transition, ...rest } = props;
  void layout;
  void initial;
  void animate;
  void exit;
  void transition;
  return { rest, children };
};

vi.mock('framer-motion', () => ({
  motion: {
    div: (props: MotionProps) => {
      const { rest, children } = strip(props);
      return <div {...rest}>{children}</div>;
    },
  },
  AnimatePresence: ({ children }: { children?: React.ReactNode }) => <>{children}</>,
}));

const papers: ResearchPaper[] = [
  {
    id: 'p1',
    title: 'Deep Reasoning Networks',
    source: 'arXiv:0001',
    url: 'https://example.com/1',
    keyConcept: 'Chain of thought reasoning',
    implementation: 'Used in our thinking engine.',
    category: 'reasoning',
  },
  {
    id: 'p2',
    title: 'Agentic Game Playing',
    source: 'arXiv:0002',
    url: 'https://example.com/2',
    keyConcept: 'Self-play agents',
    implementation: 'Powers the VS battle mode.',
    category: 'agents',
    application: {
      to: '/research/papers/agentic/',
      label: 'Comment ce papier est utilisé ici',
    },
    benchmark: {
      protocol: '100 simulated games, fixed seed',
      rows: [
        { label: 'Ancienne politique', value: '20 questions · 50 % devinées' },
        {
          label: 'Nouvelle politique (en production)',
          value: '15 questions · 80 % devinées',
          measured: true,
        },
      ],
    },
  },
];

vi.mock('../../data/papers', () => ({
  get researchPapers() {
    return papers;
  },
}));

const renderPage = () =>
  render(
    <MemoryRouter>
      <ResearchPapersPage />
    </MemoryRouter>,
  );

describe('ResearchPapersPage', () => {
  it('renders header and all papers initially', () => {
    renderPage();
    expect(screen.getByRole('heading', { level: 1 })).toHaveTextContent(/PAPIERS DE/i);
    expect(screen.getByText('Deep Reasoning Networks')).toBeInTheDocument();
    expect(screen.getByText('Agentic Game Playing')).toBeInTheDocument();
  });

  it('filters the list by search query (title match)', () => {
    renderPage();
    const input = screen.getByLabelText('Rechercher un concept ou un papier');
    fireEvent.change(input, { target: { value: 'Agentic' } });
    expect(screen.getByText('Agentic Game Playing')).toBeInTheDocument();
    expect(screen.queryByText('Deep Reasoning Networks')).not.toBeInTheDocument();
  });

  it('filters by key concept and shows empty state when nothing matches', () => {
    renderPage();
    const input = screen.getByLabelText('Rechercher un concept ou un papier');

    fireEvent.change(input, { target: { value: 'self-play' } });
    expect(screen.getByText('Agentic Game Playing')).toBeInTheDocument();

    fireEvent.change(input, { target: { value: 'zzzznomatch' } });
    expect(screen.getByText(/Aucun papier trouvé pour cette recherche/i)).toBeInTheDocument();
  });

  it('filters by category tab selection', () => {
    renderPage();
    fireEvent.click(screen.getByText('Agents & Jeux'));
    expect(screen.getByText('Agentic Game Playing')).toBeInTheDocument();
    expect(screen.queryByText('Deep Reasoning Networks')).not.toBeInTheDocument();
  });

  it('renders the benchmark block only for papers that carry one', () => {
    renderPage();
    expect(screen.getByText(/Mesuré/)).toBeInTheDocument();
    expect(screen.getByText(/100 simulated games, fixed seed/)).toBeInTheDocument();
    expect(screen.getByText('Ancienne politique')).toBeInTheDocument();
    expect(screen.getByText('15 questions · 80 % devinées')).toBeInTheDocument();
    // p1 n'a pas de mesure : un seul bloc « Mesuré » dans tout le registre.
    expect(screen.getAllByText(/Mesuré/)).toHaveLength(1);
  });

  it('links to the application page only for papers that carry one', () => {
    renderPage();
    const link = screen.getByRole('link', { name: /Comment ce papier est utilisé ici/ });
    expect(link).toHaveAttribute('href', '/research/papers/agentic/');
    // p1 n'en a pas : le renvoi ne doit pas se propager a tout le registre.
    expect(screen.getAllByRole('link', { name: /Comment ce papier/ })).toHaveLength(1);
  });
});
