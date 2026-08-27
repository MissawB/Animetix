import React from 'react';
import { HeroSection } from './features/home/components/HeroSection';
import { SoloChallenges } from './features/home/components/SoloChallenges';
import { MultiplayerModes } from './features/home/components/MultiplayerModes';
import { ExplorerShelf } from './features/home/components/ExplorerShelf';
import { CreativeForge } from './features/home/components/CreativeForge';
import './App.css';

const App: React.FC = () => {
  return (
    // L'accueil SUIT le thème choisi. Il a longtemps forcé l'édition de
    // nuit par un `data-bs-theme="dark"` : le conteneur restait alors à
    // l'encre pendant que les tokens s'éclaircissaient, d'où un texte noir
    // sur fond noir. Le vrai remède n'était pas de figer la page, mais que
    // le fond et le texte bougent ENSEMBLE — ce que font les tokens dès
    // qu'on les laisse faire. Seul le titre de Creative Labs restait
    // illisible, parce qu'il repose sur un voile sombre permanent : il est
    // désormais clair en toutes circonstances.
    <div className="w-full bg-surface-bg bg-manga-overlay home-bg pb-24 text-surface-text">
      <div className="hero-bg w-full">
        <HeroSection />
      </div>
      <div className="max-w-[1840px] mx-auto px-6 md:px-14 pb-24 mt-12 bg-surface-bg rounded-[3rem] shadow-2xl border border-surface-text/5">
        <SoloChallenges />
        <MultiplayerModes />
        {/* Après les jeux, avant la création : on cesse de jouer, on part
            chercher une œuvre. */}
        <ExplorerShelf />
        <CreativeForge />
      </div>
    </div>
  );
};

export default App;
