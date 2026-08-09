import React from 'react';
import { Route } from 'react-router-dom';
import ResearchPapersPage from '../pages/ResearchPapersPage';
import EigDossierPage from '../pages/EigDossierPage';

export const ResearchRoutes = () => (
  <>
    <Route path="/research/papers/" element={<ResearchPapersPage />} />
    <Route path="/research/papers/eig/" element={<EigDossierPage />} />
  </>
);
