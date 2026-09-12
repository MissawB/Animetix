import React from 'react';
import { describe, it, expect } from 'vitest';
import { render, screen, fireEvent } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import fs from 'node:fs';
import path from 'node:path';
import ArchetypeGuidePage from '../ArchetypeGuidePage';

/**
 * Le skyline de Tokyo : une tour par jeu, sa fiche dans le reflet. L'ancienne
 * page décrivait un système qui n'existe pas (« RL PPO », « Z3 Solver »,
 * « Stable Diffusion XL », « DeepSeek-R1 », « Neo4j ») ; ces tests tiennent la
 * version honnête et l'interaction : douze tours, une fiche par défaut, une
 * fiche qui change au clavier et au clic.
 */

const renderPage = () =>
  render(
    <MemoryRouter>
      <ArchetypeGuidePage />
    </MemoryRouter>,
  );

describe('ArchetypeGuidePage', () => {
  it('dessine douze tours, chacune un bouton nommé comme son jeu', () => {
    renderPage();
    const towers = screen.getAllByRole('button');
    expect(towers).toHaveLength(12);
    const names = towers.map((b) => b.getAttribute('aria-label'));
    expect(names).toEqual(
      expect.arrayContaining(['Akinetix', 'Le Paradoxe', 'La Forge', 'Vision Quest', 'Code Manga']),
    );
  });

  it('ouvre sur la fiche Akinetix, avec ce que le moteur fait vraiment', () => {
    renderPage();
    expect(screen.getByRole('heading', { level: 2, name: 'Akinetix' })).toBeInTheDocument();
    expect(document.body.textContent).toMatch(/gain d’information/i);
    expect(screen.getByRole('link', { name: /jouer/i })).toHaveAttribute('href', '/akinetix/');
  });

  it('change de fiche quand on sélectionne une autre tour, au clic comme au clavier', () => {
    renderPage();
    fireEvent.click(screen.getByRole('button', { name: 'La Forge' }));
    expect(screen.getByRole('heading', { level: 2, name: 'La Forge' })).toBeInTheDocument();
    expect(document.body.textContent).toMatch(/FLUX\.1-schnell/);
    expect(document.body.textContent).toMatch(/XTTS-v2/);
    expect(screen.getByRole('link', { name: /jouer/i })).toHaveAttribute('href', '/forge/');

    fireEvent.keyDown(screen.getByRole('button', { name: 'Le Paradoxe' }), { key: 'Enter' });
    expect(screen.getByRole('heading', { level: 2, name: 'Le Paradoxe' })).toBeInTheDocument();
    expect(screen.getByRole('button', { name: 'Le Paradoxe' })).toHaveAttribute(
      'aria-pressed',
      'true',
    );
  });

  it('ne reprend aucune des affirmations fausses de l’ancienne page', () => {
    renderPage();
    const text = document.body.textContent ?? '';
    for (const forbidden of [
      /nexus/i,
      /PPO/,
      /neuro-symbolique/i,
      /DeepSeek/i,
      /Neo4j/i,
      /Stable Diffusion/i,
      /DPO/,
    ]) {
      expect(text).not.toMatch(forbidden);
    }
  });

  it('dit ce qui n’est pas branché et mène au hub et à Transparence', () => {
    renderPage();
    const text = document.body.textContent ?? '';
    expect(text).toMatch(/relié à rien/i);
    expect(text).toMatch(/Z3/);
    const hrefs = screen.getAllByRole('link').map((a) => a.getAttribute('href'));
    expect(hrefs).toEqual(expect.arrayContaining(['/games/hub/', '/social/transparency/']));
  });
});

describe('ArchetypeGuidePage translations', () => {
  const files = [
    path.resolve(__dirname, '../ArchetypeGuidePage.tsx'),
    path.resolve(__dirname, '../guide/gameTowers.ts'),
  ];
  const source = files.map((f) => fs.readFileSync(f, 'utf-8')).join('\n');
  const used = [...source.matchAll(/'guide\.games\.([a-zA-Z_0-9.]+)'/g)].map((m) => m[1]);
  const locales = path.resolve(__dirname, '../../../../public/locales');

  const lookup = (lang: string, key: string): unknown =>
    key
      .split('.')
      .reduce<unknown>(
        (node, part) => (node == null ? undefined : (node as Record<string, unknown>)[part]),
        JSON.parse(fs.readFileSync(path.join(locales, lang, 'translation.json'), 'utf-8')).guide
          ?.games,
      );

  it('appelle au moins une clé (sinon le test ne mesure rien)', () => {
    expect(used.length).toBeGreaterThan(40);
  });

  it.each(['fr', 'en'])('%s : toutes les clés appelées sont traduites', (lang) => {
    const missing = used.filter((key) => typeof lookup(lang, key) !== 'string');
    expect(missing).toEqual([]);
  });
});
