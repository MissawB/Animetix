import React from 'react';
import { HeroSection } from './features/home/components/HeroSection';
import { SoloChallenges } from './features/home/components/SoloChallenges';
import { WorldBossBanner } from './features/home/components/WorldBossBanner';
import { MultiplayerModes } from './features/home/components/MultiplayerModes';
import { ExplorerShelf } from './features/home/components/ExplorerShelf';
import { CreativeForge } from './features/home/components/CreativeForge';
import './App.css';

const App: React.FC = () => {
  return (
    // Le home est toujours en « édition de nuit » (fond ink). Sans ce
    // data-bs-theme, les utilitaires `dark:` (ex. `text-surface-text`
    // dans SoloChallenges) ne s'activent pas → texte noir sur ink (contraste
    // 1.07, échec WCAG). Le wrapper active le mode sombre pour toute la page.
    <div
      data-bs-theme="dark"
      className="w-full bg-surface-bg bg-manga-overlay home-bg pb-24 text-surface-text"
    >
      <div className="hero-bg w-full">
        <HeroSection />
      </div>
      <div className="max-w-[1840px] mx-auto px-6 md:px-14 pb-24 mt-12 bg-surface-bg rounded-[3rem] shadow-2xl border border-surface-text/5">
        <SoloChallenges />
        <WorldBossBanner />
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
