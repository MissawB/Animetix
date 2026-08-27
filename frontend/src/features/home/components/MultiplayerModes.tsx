import React from 'react';
import { Link } from 'react-router-dom';
import { useGameModes } from '../data/useGameModes';

export const MultiplayerModes: React.FC = () => {
  const { modesMulti, isEn } = useGameModes();

  return (
    <section className="px-4 sm:px-6 md:px-10 py-16 bg-surface-card dark:bg-[#14161D] rounded-[3rem] border border-surface-text/5 dark:border-surface-text/10 text-left">
      <h2 className="text-3xl font-black mb-12 flex items-baseline text-surface-text uppercase italic manga-font">
        {isEn ? 'With Friends' : 'Entre Amis'}
        <span className="text-yellow-400 text-3xl leading-none ml-1">.</span>
      </h2>
      <div className="flex flex-wrap gap-8 md:gap-12 justify-center pb-4">
        {modesMulti.map((mode) => (
          <Link
            key={mode.titre}
            to={mode.url}
            // Hauteur LIBRE sous `md`. Un `h-[220px]` fixe rognait tout ce qui
            // dépassait : « Code Manga » sortait par le haut, les descriptions
            // par le bas. Le format téléphone impose deux fois plus de lignes
            // que le format large, la boîte doit suivre.
            className="collection-card rounded-3xl p-6 md:p-8 relative flex items-center justify-between w-full md:w-[500px] min-h-[200px] md:h-[220px] shadow-2xl transition-all duration-300 hover:scale-105 active:scale-95 no-underline group overflow-hidden border border-surface-text/10"
          >
            {/* Le texte et l'image se partageaient 110 % de la carte : la fin
                des phrases passait DERRIÈRE le personnage. Ils totalisent
                désormais 100 %, et l'image cède la place en premier. */}
            <div className="z-10 max-w-[58%] md:max-w-[60%]">
              <h3 className="text-black text-2xl sm:text-3xl md:text-4xl font-black italic tracking-tighter manga-font leading-none">
                {mode.titre}
              </h3>
              {/* `tracking-widest` sur un écran étroit coûte une lettre par
                  ligne : resserré tant qu'il n'y a pas la place. */}
              <p className="text-black/70 text-[11px] md:text-xs font-bold uppercase tracking-wide md:tracking-widest mt-3 md:mt-4 leading-relaxed">
                {mode.description}
              </p>
            </div>
            <img
              src={mode.icon_url}
              className="absolute right-0 md:right-2 bottom-0 h-[88%] md:h-[92%] w-auto max-w-[40%] md:max-w-[50%] object-contain object-bottom drop-shadow-lg transition-transform group-hover:scale-105"
              alt={mode.titre}
              loading="lazy"
              decoding="async"
            />
          </Link>
        ))}
      </div>
    </section>
  );
};
