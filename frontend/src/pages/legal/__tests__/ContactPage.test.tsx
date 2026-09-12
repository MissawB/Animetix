import React from 'react';
import { describe, it, expect } from 'vitest';
import { render, screen } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import fs from 'node:fs';
import path from 'node:path';
import ContactPage from '../ContactPage';

const renderPage = () =>
  render(
    <MemoryRouter>
      <ContactPage />
    </MemoryRouter>,
  );

describe('ContactPage', () => {
  it('fait de l adresse le héros : un seul lien mailto, dans un titre', () => {
    renderPage();
    const mailto = screen
      .getAllByRole('link')
      .filter((a) => a.getAttribute('href') === 'mailto:missaw.redfox@gmail.com');
    // Une seule fois : le bouton « Envoyer un e-mail » doublait l'adresse.
    expect(mailto).toHaveLength(1);
    expect(mailto[0].closest('h2, h1, p')?.tagName).toBe('H2');
  });

  it('aiguille vers le support (comptes) et la confidentialité', () => {
    renderPage();
    const hrefs = screen.getAllByRole('link').map((a) => a.getAttribute('href'));
    expect(hrefs).toEqual(expect.arrayContaining(['/support/', '/privacy/']));
  });

  it('ne promet pas de formulaire : il n y en a pas', () => {
    const { container } = renderPage();
    expect(container.textContent).not.toMatch(/formulaire/i);
    expect(container.querySelector('form')).toBeNull();
  });
});

describe('ContactPage translations', () => {
  const source = fs.readFileSync(path.resolve(__dirname, '../ContactPage.tsx'), 'utf-8');
  const used = [...source.matchAll(/'legal\.contact\.([a-zA-Z_0-9.]+)'/g)].map((m) => m[1]);
  const locales = path.resolve(__dirname, '../../../../public/locales');

  const lookup = (lang: string, key: string): unknown =>
    key
      .split('.')
      .reduce<unknown>(
        (node, part) => (node == null ? undefined : (node as Record<string, unknown>)[part]),
        JSON.parse(fs.readFileSync(path.join(locales, lang, 'translation.json'), 'utf-8')).legal
          ?.contact,
      );

  it('appelle au moins une clé (sinon le test ne mesure rien)', () => {
    expect(used.length).toBeGreaterThan(5);
  });

  it.each(['fr', 'en'])('%s : toutes les clés appelées sont traduites', (lang) => {
    const missing = used.filter((key) => typeof lookup(lang, key) !== 'string');
    expect(missing).toEqual([]);
  });
});
