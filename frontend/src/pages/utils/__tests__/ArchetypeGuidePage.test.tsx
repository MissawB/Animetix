import React from 'react';
import { describe, it, expect } from 'vitest';
import { render, screen } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import fs from 'node:fs';
import path from 'node:path';
import ArchetypeGuidePage from '../ArchetypeGuidePage';

/**
 * La page décrivait un système qui n'existe pas : « Akinetix (RL PPO) » (le
 * mode RL sert le moteur classique), « Z3 Solver » (z3 n'est dans aucune
 * dépendance), « Stable Diffusion XL » (FLUX.1-schnell), « CORE: DEEPSEEK-R1 »
 * (otaku-qwen3.8:27b), « Graphes Neo4j » (l'instance n'existe plus). Ces tests
 * tiennent la version honnête : trois fiches, les vrais noms, et ce qui n'est
 * pas branché dit en toutes lettres.
 */

const renderPage = () =>
  render(
    <MemoryRouter>
      <ArchetypeGuidePage />
    </MemoryRouter>,
  );

describe('ArchetypeGuidePage', () => {
  it('présente les trois jeux à IA en fiches, avec ce qu’ils font vraiment', () => {
    renderPage();
    expect(screen.getByRole('heading', { name: /akinetix/i })).toBeInTheDocument();
    expect(screen.getByRole('heading', { name: /paradoxe/i })).toBeInTheDocument();
    expect(screen.getByRole('heading', { name: /forge/i })).toBeInTheDocument();

    const text = document.body.textContent ?? '';
    expect(text).toMatch(/gain d’information/i);
    expect(text).toMatch(/FLUX\.1-schnell/);
    expect(text).toMatch(/XTTS-v2/);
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

  it('dit ce qui n’est pas branché : l’agent RL, Z3, l’index sémantique', () => {
    renderPage();
    const text = document.body.textContent ?? '';
    expect(text).toMatch(/relié à rien/i);
    expect(text).toMatch(/Z3/);
    expect(text).toMatch(/index/i);
  });

  it('mène aux trois jeux, au hub et à Transparence', () => {
    renderPage();
    const hrefs = screen.getAllByRole('link').map((a) => a.getAttribute('href'));
    expect(hrefs).toEqual(
      expect.arrayContaining([
        '/akinetix/',
        '/paradox/',
        '/forge/',
        '/games/hub/',
        '/social/transparency/',
      ]),
    );
  });
});

describe('ArchetypeGuidePage translations', () => {
  const source = fs.readFileSync(path.resolve(__dirname, '../ArchetypeGuidePage.tsx'), 'utf-8');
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
    expect(used.length).toBeGreaterThan(20);
  });

  it.each(['fr', 'en'])('%s : toutes les clés appelées sont traduites', (lang) => {
    const missing = used.filter((key) => typeof lookup(lang, key) !== 'string');
    expect(missing).toEqual([]);
  });
});
