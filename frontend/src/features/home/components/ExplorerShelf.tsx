import React from 'react';
import { Link } from 'react-router-dom';
import { useTranslation } from 'react-i18next';
import { useQuery } from '@tanstack/react-query';
import { apiClient } from '../../../utils/apiClient';

interface Oeuvre {
  id: string;
  title: string;
  image?: string;
}

interface FeedExplore {
  rows: Array<{ items: Oeuvre[] }>;
}

/** Combien de volumes composent l'éventail. */
const TIRAGE = 5;

/** La pose de chaque volume, du fond vers l'avant : rotation au repos, décalage
 *  horizontal, et la même paire une fois l'éventail ouvert.
 *
 *  Le pas est LARGE — 118 px pour des jaquettes de 164 — pour que chacune se
 *  distingue. À 46 px, il n'en restait qu'un quart de visible et seule celle du
 *  dessus se lisait : l'éventail devenait une masse d'où émergeait une image.
 *
 *  Ces valeurs sont FIXES. Seul le CHOIX des œuvres est tiré au sort : une
 *  disposition elle aussi aléatoire donnerait un tas, pas un éventail — et
 *  changerait de forme à chaque rendu. */
const POSES = [
  { r: -10, x: 0, rh: -15, xh: -30 },
  { r: -5, x: 118, rh: -8, xh: 100 },
  { r: 0, x: 236, rh: 0, xh: 236 },
  { r: 5, x: 354, rh: 8, xh: 372 },
  { r: 10, x: 472, rh: 15, xh: 502 },
] as const;

/** Au-delà de ce rang, la jaquette est masquée sur petit écran : cinq volumes
 *  à ce pas débordent largement d'un téléphone, et les derniers n'y seraient
 *  qu'un liseré. Trois s'y voient vraiment. */
const VISIBLES_EN_PETIT = 3;

/** Tire `combien` œuvres distinctes, sans favoriser le début de la liste.
 *
 *  Fisher-Yates sur une copie : un `sort(() => Math.random() - 0.5)` n'est PAS
 *  un mélange uniforme — il penche vers l'ordre d'origine, et les mêmes titres
 *  reviendraient visite après visite. */
function tirer(oeuvres: Oeuvre[], combien: number): Oeuvre[] {
  const copie = [...oeuvres];
  for (let i = copie.length - 1; i > 0; i -= 1) {
    const j = Math.floor(Math.random() * (i + 1));
    [copie[i], copie[j]] = [copie[j], copie[i]];
  }
  return copie.slice(0, combien);
}

/**
 * L'accès au catalogue, posé entre les jeux et la création.
 *
 * La carte ENTIÈRE est le lien : il n'y a rien à viser, et l'éventail s'ouvre
 * au survol de n'importe quel point. Les voisines montrent un personnage
 * détouré sur un aplat, parce qu'on y cherche une partie ; ici on montre ce
 * qu'il y a dans le rayon — de vraies jaquettes, tirées au sort à chaque
 * visite, étalées comme une pile qu'on vient d'ouvrir sur une table.
 *
 * L'encre est le KON (紺) : le jaune appartient aux jeux, le shu à la création.
 * Le cadre reste sobre pour que les jaquettes portent la couleur.
 */
export const ExplorerShelf: React.FC = () => {
  const { t } = useTranslation();

  // MÊME clé et même requête que l'explorateur : une seule entrée de cache
  // pour les deux écrans, donc cette requête n'est pas perdue — la page
  // d'arrivée la trouve déjà chaude.
  const { data } = useQuery<FeedExplore>({
    queryKey: ['explore', 'Anime'],
    queryFn: () => apiClient('/api/v1/explore/?media_type=Anime', { skipToast: true }),
    staleTime: 5 * 60_000,
    retry: false,
  });

  const disponibles = React.useMemo(
    () => (data?.rows ?? []).flatMap((r) => r.items).filter((o) => Boolean(o.image)),
    [data],
  );

  // Tiré une fois à l'arrivée des données, et non à chaque rendu : sans ce
  // `useMemo`, les cartes se rebattraient sous l'œil de l'utilisateur au
  // moindre re-rendu du parent.
  const tirage = React.useMemo(() => tirer(disponibles, TIRAGE), [disponibles]);

  return (
    <section className="py-16 text-left">
      {/* Le titre de rubrique vit AU-DESSUS de la carte, comme celui de chaque
          section de cette page — même graisse, même italique, même point
          coloré. C'est ce qui range le catalogue au même rang que les jeux. */}
      <h2 className="manga-font mb-12 flex items-baseline text-3xl font-black uppercase italic text-surface-text">
        {t('home.explorer_section', 'Catalogue')}
        <span className="ml-1 text-4xl leading-none text-info-ink">.</span>
      </h2>

      <Link
        to="/explore/"
        aria-label={t('home.explorer_aria', "Parcourir le catalogue dans l'explorateur")}
        className="group relative block overflow-hidden rounded-[2rem] border border-info-ink/25 bg-surface-card no-underline transition-colors duration-500 hover:border-info-ink/60 focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-4 focus-visible:outline-info-ink"
      >
        {/* Trame d'impression, comme sur l'explorateur lui-même. */}
        <span
          className="explore-halftone pointer-events-none absolute inset-0 opacity-50"
          aria-hidden
        />

        <div className="relative flex flex-col gap-8 p-8 md:flex-row md:items-center md:gap-6 md:p-12">
          <div className="relative z-20 min-w-0 md:max-w-sm lg:max-w-md">
            {/* La carte parle une AUTRE langue que ses voisines.
                Elles crient toutes en Montserrat 900, italique, capitales — la
                voix du jeu, une accroche de couverture shonen. Le catalogue ne
                se joue pas, il se consulte : il prend donc l'Inter du corps de
                texte, en bas-de-casse et sans italique, comme un ouvrage de
                référence. C'est la seule carte de cette page qu'on lise au lieu
                de la frapper.

                `h3` et non `h2` : le titre de rubrique est au-dessus, celui-ci
                lui est subordonné — et il ne reprend pas le point coloré, qui
                est le motif de ce titre-là. */}
            <h3 className="text-[26px] font-extrabold leading-[1.15] tracking-[-0.02em] text-surface-text lg:text-[32px]">
              {t('home.explorer_title', 'Parcourir toutes les œuvres')}
            </h3>
            <p className="mt-4 text-[15px] leading-[1.65] text-surface-muted">
              {t(
                'home.explorer_body',
                'Filtre par type et par genre, suis une série, ouvre sa fiche pour savoir où la lire.',
              )}
            </p>
            {/* Pas de bouton : la carte entière EST le lien. La flèche dit où
                l'on va sans prétendre être une seconde cible. */}
            {/* Une étiquette, pas une accroche : demi-gras et lettres
                espacées plutôt que le noir 900 des boutons de jeu. */}
            <p className="mt-6 inline-flex items-center gap-2 text-[11px] font-semibold uppercase tracking-[0.18em] text-info-ink transition-transform duration-300 group-hover:translate-x-1 motion-reduce:transform-none">
              {t('home.explorer_hint', 'Entrer dans le catalogue')}
              <span aria-hidden>&rarr;</span>
            </p>
          </div>

          {/* L'éventail. Décoratif : ces jaquettes changent à chaque visite et
              ne sont pas la destination — c'est le lien qui est nommé.
              Rien à montrer (première charge, ou catalogue injoignable) : on ne
              réserve pas la place d'une image absente, la carte se referme sur
              son texte et reste cliquable. */}
          {tirage.length > 0 && (
            <div className="flex flex-1 justify-center">
              {/* La largeur est celle que l'éventail occupe vraiment (dernière
                  pose + une jaquette) : sans elle, un conteneur élastique le
                  laisse flotter à gauche avec un vide à droite. */}
              <div
                className="pointer-events-none relative h-[210px] w-[300px] shrink-0 md:h-[250px] md:w-[640px]"
                aria-hidden
              >
                {tirage.map((oeuvre, rang) => {
                  const pose = POSES[rang] ?? POSES[POSES.length - 1];
                  return (
                    <img
                      key={oeuvre.id}
                      src={oeuvre.image}
                      alt=""
                      loading="lazy"
                      decoding="async"
                      style={
                        {
                          zIndex: rang,
                          '--r': `${pose.r}deg`,
                          '--x': `${pose.x}px`,
                          '--rh': `${pose.rh}deg`,
                          '--xh': `${pose.xh}px`,
                        } as React.CSSProperties
                      }
                      className={`absolute bottom-0 left-0 h-[190px] w-[132px] rounded-[6px] border border-surface-text/15 object-cover shadow-[0_18px_36px_-12px_rgba(0,0,0,0.75)] transition-transform duration-500 ease-out [transform:translateX(var(--x))_rotate(var(--r))] group-hover:[transform:translateX(var(--xh))_rotate(var(--rh))] motion-reduce:transition-none motion-reduce:group-hover:[transform:translateX(var(--x))_rotate(var(--r))] md:h-[230px] md:w-[164px] ${
                        rang >= VISIBLES_EN_PETIT ? 'hidden md:block' : ''
                      }`}
                    />
                  );
                })}
              </div>
            </div>
          )}
        </div>
      </Link>
    </section>
  );
};
