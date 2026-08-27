import React from 'react';
import { Link } from 'react-router-dom';
import { useTranslation } from 'react-i18next';

/** Les quatre axes RÉELS du catalogue, tels que la barre d'outils de
 *  l'explorateur les propose. Chaque dos étiqueté y mène DÉJÀ FILTRÉ : le
 *  rayon n'annonce pas les rubriques, il y conduit. */
const RAYONS = [
  { key: 'Anime', jp: 'アニメ', fr: 'Animés' },
  { key: 'Manga', jp: 'マンガ', fr: 'Mangas' },
  { key: 'Game', jp: 'ゲーム', fr: 'Jeux' },
  { key: 'Movie', jp: '映画', fr: 'Films' },
] as const;

/** Hauteurs des dos, en pixels. Une étagère n'est pas un peigne : des volumes
 *  d'épaisseurs et de formats différents ne s'alignent jamais en haut.
 *
 *  La suite est FIGÉE et non tirée au hasard — un `Math.random()` redonnerait
 *  une étagère différente à chaque rendu, et l'objet cesserait d'être le même
 *  d'une visite à l'autre. */
const HAUTEURS = [96, 118, 104, 132, 110, 124, 92, 136, 114, 100, 128, 106] as const;

/** Un dos sur sept porte son titre, et lui seul est cliquable.
 *
 *  Étiqueter chaque dos répétait les quatre mêmes mots onze fois : le rayon
 *  cessait d'être une étagère pour devenir un papier peint. On ne déchiffre
 *  jamais tous les dos d'un rayon — quelques-uns accrochent l'œil, le reste
 *  fait la masse. */
const PAS_D_ETIQUETTE = 7;

const DOS = Array.from({ length: 44 }, (_, i) => ({
  rayon: i % PAS_D_ETIQUETTE === 0 ? RAYONS[(i / PAS_D_ETIQUETTE) % RAYONS.length] : null,
  hauteur: HAUTEURS[i % HAUTEURS.length],
  index: i,
}));

const DOS_COMMUN =
  'explore-vertical flex w-[26px] flex-none items-center justify-center overflow-hidden ' +
  'rounded-t-[2px] border border-b-0 py-2 font-manga text-[10px] font-black uppercase ' +
  'tracking-[0.18em] transition-transform duration-500 ease-out ' +
  'motion-reduce:transform-none motion-reduce:transition-none';

/**
 * L'accès au catalogue, posé entre les jeux et la création.
 *
 * Les cartes voisines sont toutes des personnages détourés sur un aplat : ce
 * qu'on y cherche, c'est une PARTIE. Ici on cherche une œuvre, et le geste
 * n'est pas le même — on longe une étagère. D'où les dos de volumes en
 * écriture verticale (`tategaki`), le seul objet de cette page qui se lise
 * comme un rayon de librairie plutôt que comme une vignette de jeu.
 *
 * L'encre est le KON (紺), le troisième bleu de l'édition de nuit : le jaune
 * appartient aux jeux, le shu à la création. Une section, une encre.
 */
export const ExplorerShelf: React.FC = () => {
  const { t } = useTranslation();

  return (
    <section className="py-16 text-left">
      {/* `bg-surface-card` seul. Les cartes voisines surchargent le panneau
          sombre par une couleur écrite en dur, que la garde `colorDebt` compte
          comme une dette ; le token rend déjà un panneau détaché du fond. */}
      <div className="relative overflow-hidden rounded-[2rem] border border-info-ink/25 bg-surface-card transition-colors duration-500 hover:border-info-ink/50">
        {/* Trame d'impression, comme sur l'explorateur lui-même. */}
        <span
          className="explore-halftone pointer-events-none absolute inset-0 opacity-50"
          aria-hidden
        />
        {/* Tranche d'encre au bord : l'équivalent kon du filet shu du colophon. */}
        <span className="pointer-events-none absolute inset-y-0 left-0 w-1.5 bg-kon" aria-hidden />
        {/* Sceau « mokuroku » (catalogue), en filigrane — le pendant du 奥付
            que le colophon porte déjà. Il occupe le haut à droite, que le bloc
            de texte laissait vide. */}
        <span
          className="font-manga pointer-events-none absolute -top-10 right-4 select-none text-[8rem] font-black italic leading-none text-info-ink/[0.035] md:text-[11rem]"
          aria-hidden
        >
          目録
        </span>

        <div className="relative p-8 pb-0 md:p-12 md:pb-0">
          <p className="font-manga text-[11px] font-black uppercase tracking-[0.3em] text-info-ink">
            {t('home.explorer_eyebrow', 'Catalogue')}
          </p>
          {/* Le point suit le DERNIER mot, il n'est pas un frère de flex : sur
              trois lignes, `flex items-baseline` le laissait flotter seul en
              haut à droite. Les sections voisines ont des titres courts qui ne
              passent jamais à la ligne — le défaut ne s'y voyait pas. */}
          <h2 className="font-manga mt-2 text-3xl font-black uppercase italic tracking-tight text-surface-text">
            {t('home.explorer_title', 'Parcourir toutes les œuvres')}
            <span className="text-4xl leading-none text-info-ink">.</span>
          </h2>
          <p className="mt-4 max-w-xl text-sm leading-relaxed text-surface-muted">
            {t(
              'home.explorer_body',
              'Filtre par type et par genre, suis une série, ouvre sa fiche pour savoir où la lire.',
            )}
          </p>
          <Link
            to="/explore/"
            className="mt-7 inline-flex items-center gap-2 rounded-full border border-info-ink/40 px-6 py-2.5 font-manga text-[11px] font-black uppercase tracking-[0.14em] text-info-ink no-underline transition-colors duration-300 hover:bg-info-ink hover:text-surface-card focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-info-ink"
          >
            {t('home.explorer_cta', "Ouvrir l'explorateur")}
            <span aria-hidden>&rarr;</span>
          </Link>
        </div>

        {/* Le rayon : des dos serrés les uns contre les autres, posés sur la
            tablette. Les étiquetés MÈNENT à leur rubrique, déjà filtrée — le
            reste fait la masse et n'est qu'un décor, donc `aria-hidden`. */}
        <div className="relative mt-10">
          {/* Le rayon SE POUSSE sur petit écran. Coupé net, il n'offrait que
              deux rubriques sur quatre — et pousser des volumes pour lire les
              suivants est le geste qu'on a devant une vraie étagère. Au-delà,
              la carte est assez large pour tout montrer d'un coup. */}
          <div className="flex items-end gap-[3px] overflow-x-auto px-8 md:overflow-x-hidden md:px-12">
            {DOS.map(({ rayon, hauteur, index }) =>
              rayon ? (
                <Link
                  key={index}
                  to={`/explore/?type=${rayon.key}`}
                  aria-label={t('home.explorer_shelf_link', 'Explorer les {{rubrique}}', {
                    rubrique: rayon.fr,
                  })}
                  style={{ height: `${hauteur + 22}px` }}
                  className={`${DOS_COMMUN} border-info-ink/50 bg-info-ink/[0.12] text-info-ink no-underline hover:-translate-y-2 hover:border-info-ink hover:bg-info-ink/25 focus-visible:-translate-y-2 focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-info-ink`}
                >
                  {rayon.jp}
                </Link>
              ) : (
                <span
                  key={index}
                  aria-hidden
                  style={{ height: `${hauteur}px` }}
                  className={`${DOS_COMMUN} border-info-ink/15 bg-info-ink/[0.04] text-transparent`}
                >
                  &nbsp;
                </span>
              ),
            )}
          </div>
          {/* La tablette : le trait sur lequel les volumes reposent. */}
          <div className="h-[3px] w-full bg-kon/50" />
        </div>
      </div>
    </section>
  );
};
