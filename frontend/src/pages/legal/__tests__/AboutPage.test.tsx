import React from 'react';
import { describe, it, expect } from 'vitest';
import { render, screen } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import fs from 'node:fs';
import path from 'node:path';
import AboutPage from '../AboutPage';

const renderPage = () =>
  render(
    <MemoryRouter>
      <AboutPage />
    </MemoryRouter>,
  );

const hrefs = () => screen.getAllByRole('link').map((a) => a.getAttribute('href'));

describe('AboutPage', () => {
  it('reprend la carte réelle du site : les quatre verbes du tiroir, chacun lié à son hub', () => {
    renderPage();
    for (const verb of ['Jouer', 'Lire', 'Créer', 'Ensemble']) {
      expect(screen.getByRole('heading', { name: verb })).toBeInTheDocument();
    }
    expect(hrefs()).toEqual(
      expect.arrayContaining([
        '/games/hub/',
        '/media/manga/library/',
        '/lab/',
        '/social/dashboard/',
      ]),
    );
  });

  it('mène aux pages qui prouvent ce qu elle affirme : contact, open data, transparence, confidentialité', () => {
    renderPage();
    expect(hrefs()).toEqual(
      expect.arrayContaining([
        '/contact/',
        '/social/open-data/',
        '/social/transparency/',
        '/privacy/',
      ]),
    );
  });

  it('porte un colophon daté du premier commit (novembre 2025)', () => {
    renderPage();
    const colophon = screen.getByRole('region', { name: /fiche du site/i });
    expect(colophon.querySelector('dl')).not.toBeNull();
    expect(colophon).toHaveTextContent(/novembre 2025/);
  });

  it('ne cite plus Neo4j : la base de graphe n existe plus, la page ne doit pas la promettre', () => {
    const { container } = renderPage();
    expect(container.textContent).not.toMatch(/neo4j/i);
  });
});

/** Le garde `translationCompleteness` ne couvre pas `legal` ; ce test fait le
 *  même travail pour la seule page qu'il touche : chaque clé `legal.about.*`
 *  appelée par le composant existe, en FR et en EN, comme CHAÎNE. Sans lui, une
 *  clé oubliée rend le défaut français en anglais sans que rien ne le signale. */
describe('AboutPage translations', () => {
  const source = fs.readFileSync(path.resolve(__dirname, '../AboutPage.tsx'), 'utf-8');
  const used = [...source.matchAll(/'legal\.about\.([a-zA-Z_0-9.]+)'/g)].map((m) => m[1]);
  const locales = path.resolve(__dirname, '../../../../public/locales');

  const lookup = (lang: string, key: string): unknown =>
    key
      .split('.')
      .reduce<unknown>(
        (node, part) => (node == null ? undefined : (node as Record<string, unknown>)[part]),
        JSON.parse(fs.readFileSync(path.join(locales, lang, 'translation.json'), 'utf-8')).legal
          ?.about,
      );

  it('appelle au moins une clé (sinon le test ne mesure rien)', () => {
    expect(used.length).toBeGreaterThan(5);
  });

  it.each(['fr', 'en'])('%s : toutes les clés appelées sont traduites', (lang) => {
    const missing = used.filter((key) => typeof lookup(lang, key) !== 'string');
    expect(missing).toEqual([]);
  });
});
