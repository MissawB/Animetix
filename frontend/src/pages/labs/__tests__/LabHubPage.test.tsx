import React from 'react';
import { describe, it, expect, vi, beforeEach } from 'vitest';
import { render, screen } from '@testing-library/react';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { MemoryRouter } from 'react-router-dom';
import fs from 'node:fs';
import path from 'node:path';
import LabHubPage from '../LabHubPage';
import { allLabs, labs, creativeLabs, cognitionLabs } from '../labHubData';
import { apiClient } from '../../../utils/apiClient';

/** La page « Les labs » : trois registres, une ligne par lab, l'état vrai. */

vi.mock('../../../utils/apiClient', () => ({ apiClient: vi.fn() }));
const mockedApiClient = vi.mocked(apiClient);

const renderPage = () => {
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(
    <QueryClientProvider client={qc}>
      <MemoryRouter>
        <LabHubPage />
      </MemoryRouter>
    </QueryClientProvider>,
  );
};

describe('LabHubPage', () => {
  beforeEach(() => {
    vi.clearAllMocks();
    mockedApiClient.mockResolvedValue({});
  });

  it('s’appelle « Les labs. » et ouvre trois registres', () => {
    renderPage();
    expect(screen.getByRole('heading', { level: 1 })).toHaveTextContent('Les labs.');
    expect(screen.getByRole('heading', { level: 2, name: 'Recherche' })).toBeInTheDocument();
    expect(screen.getByRole('heading', { level: 2, name: 'Création' })).toBeInTheDocument();
    expect(screen.getByRole('heading', { level: 2, name: 'Cognition' })).toBeInTheDocument();
    expect(screen.getByRole('heading', { level: 3, name: 'L’image' })).toBeInTheDocument();
    expect(screen.getByRole('heading', { level: 3, name: 'Le son' })).toBeInTheDocument();
  });

  it('lie chacun des 27 labs à sa page, et le multivers à son catalogue', () => {
    const { container } = renderPage();
    expect(allLabs).toHaveLength(27);
    for (const lab of allLabs) {
      // la fiche entière est le lien : son nom accessible porte aussi la phrase
      const link = container.querySelector(`a[href="${lab.url}"]`);
      expect(link).not.toBeNull();
      expect(link).toHaveTextContent(lab.title);
      expect(link).toHaveTextContent(lab.desc);
    }
    expect(container.querySelector('a[href="/multiverse/catalog/"]')).toHaveTextContent(
      'Le catalogue des univers',
    );
  });

  it('ne porte ni badge anglais, ni état inventé, ni lien vers les anciens hubs', () => {
    const { container } = renderPage();
    expect(document.body.textContent).not.toMatch(
      /Operational|Neo4j Sync|JIT SOTA|Theoretical AI|Protocole|Research Labs|Insight|Creative Labs/,
    );
    expect(container.querySelector('a[href="/lab/forge-hub/"]')).toBeNull();
    expect(container.querySelector('a[href="/lab/cognition-hub/"]')).toBeNull();
  });

  it('dit « bientôt » pour les deux labs sans index vidéo, et rien d’autre avant l’API', () => {
    renderPage();
    expect(screen.getAllByText('bientôt')).toHaveLength(2);
    expect(screen.queryByText('Indisponible')).toBeNull();
    expect(allLabs.filter((lab) => lab.soon).map((lab) => lab.id)).toEqual([
      'visual-nexus',
      'video-rag',
    ]);
  });

  it('marque Indisponible le seul lab que l’API de disponibilité dit faux', async () => {
    mockedApiClient.mockResolvedValue({
      'voice-lab': { available: false, reason: 'aucun moteur' },
      manga: { available: true, reason: null },
    });
    renderPage();
    const word = await screen.findByText('Indisponible');
    const row = word.closest('li');
    expect(row).not.toBeNull();
    expect(row!.querySelector('a')).toHaveAttribute('href', '/lab/voice/');
    expect(document.querySelector('a[href="/lab/manga/"]')?.textContent).not.toMatch(
      /Indisponible/,
    );
  });

  it('les registres se lisent dans l’ordre : image, son, recherche, cognition', () => {
    renderPage();
    const names = screen
      .getAllByRole('link')
      .map((a) => allLabs.find((lab) => lab.url === a.getAttribute('href'))?.title)
      .filter(Boolean);
    const expected = [
      ...creativeLabs.filter((l) => l.shelf === 'image'),
      ...creativeLabs.filter((l) => l.shelf === 'sound'),
      ...labs,
      ...cognitionLabs,
    ].map((l) => l.title);
    expect(names).toEqual(expected);
  });
});

describe('Les labs — traductions', () => {
  const source = fs.readFileSync(path.resolve(__dirname, '../LabHubPage.tsx'), 'utf-8');
  const used = [...source.matchAll(/'(lab_hub\.[a-zA-Z_.]+)'/g)].map((m) => m[1]);
  const locales = path.resolve(__dirname, '../../../../public/locales');
  const lookup = (table: Record<string, unknown>, key: string): unknown =>
    key
      .split('.')
      .reduce<unknown>(
        (node, part) => (node == null ? undefined : (node as Record<string, unknown>)[part]),
        table,
      );

  it.each(['fr', 'en'])('%s : chaque clé de la page et de chaque lab est traduite', (lang) => {
    const table = JSON.parse(
      fs.readFileSync(path.join(locales, lang, 'translation.json'), 'utf-8'),
    );
    const all = [
      ...used,
      ...allLabs.flatMap((lab) => [`lab_hub.labs.${lab.id}.title`, `lab_hub.labs.${lab.id}.desc`]),
    ];
    expect(used.length).toBeGreaterThan(10);
    expect(all.filter((key) => typeof lookup(table, key) !== 'string')).toEqual([]);
    // plus rien des trois anciens hubs
    expect(table.forge_hub).toBeUndefined();
    expect(table.labs?.cognition).toBeUndefined();
    expect(table.lab_hub.labs.memory).toBeUndefined();
  });
});
