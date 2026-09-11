import '@testing-library/jest-dom';
import React from 'react';
import { describe, it, expect } from 'vitest';
import { render, screen } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import DioramaGalleryPage from '../DioramaGalleryPage';

/**
 * Audit du 2026-09-10 : la galerie affichait trois « reconstructions » codees
 * en dur — vignettes Unsplash, dates inventees, boutons supprimer/partager
 * inertes — sous un lien « VOIR MA GALERIE 3D » qui la presentait comme celle
 * de l'utilisateur. Aucune persistance n'existe cote backend : rien ne peut
 * jamais la remplir. Decision du 2026-09-11 : la garder, en etat « bientot »
 * honnete (motif Visual Nexus), plutot que de la retirer.
 *
 * Le contrat : pas de faux contenu, pas de bouton qui ne fait rien, et un
 * message qui dit pourquoi c'est vide.
 */
const renderPage = () =>
  render(
    <MemoryRouter>
      <DioramaGalleryPage />
    </MemoryRouter>,
  );

describe('DioramaGalleryPage — galerie sans persistance, donc « bientot »', () => {
  it('dit que les reconstructions ne sont pas encore conservees, sans faux dioramas', () => {
    renderPage();

    expect(screen.getByText(/bient[oô]t/i)).toBeInTheDocument();
    expect(screen.queryByText(/forge de guts/i)).not.toBeInTheDocument();
    expect(screen.queryByText(/neo-tokyo/i)).not.toBeInTheDocument();
    expect(screen.queryByText(/totoro/i)).not.toBeInTheDocument();
  });

  it("n'offre aucun bouton inerte (supprimer, partager, SDK VR, recherche)", () => {
    renderPage();

    expect(screen.queryAllByRole('button')).toHaveLength(0);
    expect(screen.queryByRole('textbox')).not.toBeInTheDocument();
  });

  it('renvoie vers le Spatial Lab, seul endroit ou une reconstruction se fabrique', () => {
    renderPage();

    const liens = screen.getAllByRole('link').map((a) => a.getAttribute('href'));
    expect(liens).toContain('/lab/spatial/');
  });
});
