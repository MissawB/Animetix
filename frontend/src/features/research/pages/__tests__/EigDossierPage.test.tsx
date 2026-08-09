import '@testing-library/jest-dom';
import React from 'react';
import { describe, it, expect } from 'vitest';
import { render, screen, within } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import EigDossierPage from '../EigDossierPage';
import {
  dossierClaims,
  dossierDiscordances,
  dossierLimits,
  dossierMethods,
} from '../../data/eigDossier';

/**
 * Cette page EST une publication : son contenu est le sujet, pas un habillage.
 * Les tests portent donc sur les vraies données du dossier, et pas sur une
 * fixture — retoucher un chiffre doit se voir ici.
 */
const renderPage = () =>
  render(
    <MemoryRouter>
      <EigDossierPage />
    </MemoryRouter>,
  );

describe('EigDossierPage', () => {
  it('states the thesis before any result', () => {
    renderPage();
    expect(screen.getByRole('heading', { level: 1 })).toHaveTextContent(/avant de mesurer/i);
    expect(screen.getByText(/toutes trois étaient/i)).toBeInTheDocument();
  });

  it('keeps every refuted claim on the page instead of removing it', () => {
    renderPage();
    const refuted = dossierClaims.filter((claim) => claim.verdict === 'refuted');
    expect(refuted.length).toBeGreaterThan(0);
    expect(screen.getAllByText('réfuté')).toHaveLength(refuted.length);
    refuted.forEach((claim) => {
      expect(screen.getByText(claim.claim)).toBeInTheDocument();
    });
  });

  it('marks a refuted claim by text, never by colour alone', () => {
    renderPage();
    // Le verdict est un mot, lisible sans percevoir la couleur ni la rature.
    const confirmed = dossierClaims.filter((claim) => claim.verdict === 'confirmed');
    expect(screen.getAllByText('confirmé')).toHaveLength(confirmed.length);
  });

  it('renders the empty discordance as the finding it is', () => {
    renderPage();
    const empty = dossierDiscordances.find((item) => item.onlyA === 0 && item.onlyB === 0);
    expect(empty).toBeDefined();
    // Sans cette mention, un axe nu se lirait comme un graphique casse.
    expect(screen.getByText('aucune paire discordante')).toBeInTheDocument();
  });

  it('describes each discordance for readers who cannot see the bars', () => {
    renderPage();
    const figures = screen.getAllByRole('img');
    expect(figures).toHaveLength(dossierDiscordances.length);
    // Chaque description doit nommer les DEUX bras et leurs effectifs : sans ça
    // la barre ne veut rien dire pour qui ne la voit pas.
    dossierDiscordances.forEach((item, index) => {
      const label = figures[index].getAttribute('aria-label') ?? '';
      expect(label).toContain(item.armA);
      expect(label).toContain(item.armB);
      expect(label).toContain(String(item.onlyA));
      expect(label).toContain(String(item.onlyB));
    });
  });

  it('publishes the method and the reservations, not only the results', () => {
    renderPage();
    dossierMethods.forEach((method) => {
      expect(screen.getByText(method.label)).toBeInTheDocument();
    });
    const limits = screen.getByRole('region', { name: /Ce que cette mesure ne dit pas/i });
    expect(within(limits).getAllByRole('listitem')).toHaveLength(dossierLimits.length);
  });

  it('offers a way back to the register', () => {
    renderPage();
    expect(screen.getByRole('link', { name: /Registre des papiers/i })).toHaveAttribute(
      'href',
      '/research/papers/',
    );
  });
});

describe('DiscordanceBars — échelle', () => {
  it('keeps every count inside its half of the axis', async () => {
    // Une barre plus large que sa moitie se fait rogner sans rien signaler :
    // l'echelle doit rester au-dessus du plus gros effectif publie.
    const { SCALE } = await import('../../components/DiscordanceBars');
    const largest = Math.max(...dossierDiscordances.flatMap((item) => [item.onlyA, item.onlyB]));
    expect(largest).toBeLessThanOrEqual(SCALE);
  });

  it('shows the axis working in both directions at least once', () => {
    // Un axe divergent dont aucune barre ne diverge ne demontre rien : la
    // gauche vide des autres lignes n'est remarquable que par contraste.
    expect(dossierDiscordances.some((item) => item.onlyA > 0 && item.onlyB > 0)).toBe(true);
  });
});
