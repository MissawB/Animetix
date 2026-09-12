import React from 'react';
import { Navigate, useSearchParams } from 'react-router-dom';

/**
 * `/search/expert-nexus/` n'est plus une page : le mode « Par question » de
 * la Recherche porte le même panneau (`ExpertNexusPanel`). L'ancienne route,
 * que rien ne liait, renvoie vers lui en gardant la question. Côté serveur,
 * le chemin est un alias de `/search/` (`seo/resolver.py`).
 */
const ExpertNexusPage: React.FC = () => {
  const [params] = useSearchParams();
  const q = params.get('q')?.trim();
  return (
    <Navigate to={`/search/?mode=question${q ? `&q=${encodeURIComponent(q)}` : ''}`} replace />
  );
};

export default ExpertNexusPage;
