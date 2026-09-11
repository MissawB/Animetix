import React from 'react';
import { describe, it, expect } from 'vitest';
import { render, screen } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import fs from 'node:fs';
import path from 'node:path';
import PrivacyPolicyPage from '../PrivacyPolicyPage';

const renderPage = () =>
  render(
    <MemoryRouter>
      <PrivacyPolicyPage />
    </MemoryRouter>,
  );

describe('PrivacyPolicyPage', () => {
  it('ouvre sur un registre : un tableau avec une ligne par donnée gardée', () => {
    renderPage();
    const table = screen.getByRole('table');
    expect(table).toHaveTextContent(/Rapports de plantage/);
    expect(table).toHaveTextContent(/Cookies publicitaires/);
    expect(table).toHaveTextContent(/Adresse IP/);
  });

  it('déclare Sentry : le code envoie des rapports de plantage, la page doit le dire', () => {
    const { container } = renderPage();
    expect(container.textContent).toMatch(/Sentry/);
  });

  it('ne promet plus de « mesure d’audience » ni de « fournisseurs d’inférence » : rien dans le code ne les fait', () => {
    const { container } = renderPage();
    expect(container.textContent).not.toMatch(/mesure d.audience/i);
    expect(container.textContent).not.toMatch(/fournisseurs d.inf/i);
  });

  it('mène aux moyens d agir : consentement Google, contact, adresse e-mail', () => {
    renderPage();
    const hrefs = screen.getAllByRole('link').map((a) => a.getAttribute('href'));
    expect(hrefs).toEqual(
      expect.arrayContaining([
        'https://adssettings.google.com/',
        '/contact/',
        'mailto:missaw.redfox@gmail.com',
      ]),
    );
  });
});

/** Même garde que pour AboutPage : `translationCompleteness` ne couvre pas
 *  `legal`, donc chaque clé `legal.privacy.*` appelée doit exister, FR et EN. */
describe('PrivacyPolicyPage translations', () => {
  const source = fs.readFileSync(path.resolve(__dirname, '../PrivacyPolicyPage.tsx'), 'utf-8');
  const used = [...source.matchAll(/'legal\.privacy\.([a-zA-Z_0-9.]+)'/g)].map((m) => m[1]);
  const locales = path.resolve(__dirname, '../../../../public/locales');

  const lookup = (lang: string, key: string): unknown =>
    key
      .split('.')
      .reduce<unknown>(
        (node, part) => (node == null ? undefined : (node as Record<string, unknown>)[part]),
        JSON.parse(fs.readFileSync(path.join(locales, lang, 'translation.json'), 'utf-8')).legal
          ?.privacy,
      );

  it('appelle au moins une clé (sinon le test ne mesure rien)', () => {
    expect(used.length).toBeGreaterThan(10);
  });

  it.each(['fr', 'en'])('%s : toutes les clés appelées sont traduites', (lang) => {
    const missing = used.filter((key) => typeof lookup(lang, key) !== 'string');
    expect(missing).toEqual([]);
  });
});
