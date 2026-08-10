import React from 'react';
import { Route } from 'react-router-dom';
import ResearchPapersPage from '../pages/ResearchPapersPage';
import BedLlmApplicationPage from '../pages/BedLlmApplicationPage';

export const ResearchRoutes = () => (
  <>
    <Route path="/research/papers/" element={<ResearchPapersPage />} />
    <Route path="/research/papers/bed-llm/" element={<BedLlmApplicationPage />} />
  </>
);
